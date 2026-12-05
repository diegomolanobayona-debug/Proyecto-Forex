"""Bitacora del bot: todo lo que ve, decide y le pasa queda en un archivo SQLite.

Es la memoria del bot. De aqui salen el resumen diario y la revision de errores.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (
    ts TEXT NOT NULL, pair TEXT NOT NULL, strategy TEXT NOT NULL, side INTEGER,
    decision TEXT NOT NULL, reason TEXT, entry REAL, sl REAL, tp REAL, risk_pips REAL,
    spread_pips REAL, meta TEXT, shadow_r REAL, PRIMARY KEY (strategy, pair, ts));
CREATE TABLE IF NOT EXISTS trades (
    ticket INTEGER PRIMARY KEY, pair TEXT, strategy TEXT, side INTEGER, volume REAL,
    t_in TEXT, entry REAL, sl REAL, tp REAL, risk REAL, plan_day INTEGER, plan_s_exit INTEGER,
    t_out TEXT, exit REAL, reason TEXT, pnl_money REAL, r REAL, meta TEXT, post TEXT);
CREATE TABLE IF NOT EXISTS events (ts TEXT, kind TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS equity (ts TEXT, equity REAL);
CREATE TABLE IF NOT EXISTS pausas (contexto TEXT PRIMARY KEY, desde TEXT, motivo TEXT);
"""


def contexts(strategy: str, pair: str, meta: dict) -> list[str]:
    """Contextos de una senal. Son las 'casillas' donde el bot lleva la cuenta de como le va."""
    out = [f"{strategy} | par {pair.replace('_', '/')}"]
    if meta.get("level") not in (None, "", "banda"):
        out.append(f"{strategy} | nivel {meta['level']}")
    if "s_entry" in meta:
        out.append(f"{strategy} | hora {(17 + int(meta['s_entry']) // 60) % 24:02d} NY")
    return out


def iso(ts) -> str:
    return str(pd.Timestamp(ts).tz_localize(None) if pd.Timestamp(ts).tzinfo is None
               else pd.Timestamp(ts).tz_convert("UTC").tz_localize(None))


class Journal:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()
        self._plans: dict = {}

    # ---- senales
    def seen(self, strategy: str, pair: str, ts) -> bool:
        cur = self.db.execute("SELECT 1 FROM signals WHERE strategy=? AND pair=? AND ts=?",
                              (strategy, pair, iso(ts)))
        return cur.fetchone() is not None

    def add_signal(self, ts, pair, strategy, side, decision, reason="", entry=None, sl=None, tp=None,
                   risk_pips=None, spread_pips=None, meta=None) -> None:
        self.db.execute("INSERT OR IGNORE INTO signals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                        (iso(ts), pair, strategy, int(side), decision, reason, entry, sl, tp, risk_pips,
                         spread_pips, json.dumps(meta or {}, default=str)))
        self.db.commit()

    def set_shadow(self, strategy: str, pair: str, ts, r: float) -> None:
        self.db.execute("UPDATE signals SET shadow_r=? WHERE strategy=? AND pair=? AND ts=?",
                        (float(r), strategy, pair, iso(ts)))
        self.db.commit()

    # ---- contextos en pausa
    def paused(self) -> dict[str, str]:
        return {r["contexto"]: r["desde"] for r in self.db.execute("SELECT contexto, desde FROM pausas")}

    def pause(self, contexto: str, ts, motivo: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO pausas VALUES (?,?,?)", (contexto, iso(ts), motivo))
        self.db.commit()

    def unpause(self, contexto: str) -> None:
        self.db.execute("DELETE FROM pausas WHERE contexto=?", (contexto,))
        self.db.commit()

    def open_tickets(self) -> list[int]:
        return [r["ticket"] for r in self.db.execute("SELECT ticket FROM trades WHERE t_out IS NULL")]

    # ---- operaciones
    def open_trade(self, pos, strategy: str, risk: float, plan_day: int, plan_s_exit: int, meta=None) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO trades (ticket,pair,strategy,side,volume,t_in,entry,sl,tp,risk,plan_day,"
            "plan_s_exit,meta) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pos.ticket, pos.pair, strategy, pos.side, pos.volume, iso(pos.t_in), pos.entry, pos.sl, pos.tp,
             risk, int(plan_day), int(plan_s_exit), json.dumps(meta or {}, default=str)))
        self.db.commit()

    def close_trade(self, tr) -> None:
        row = self.db.execute("SELECT entry, risk, side FROM trades WHERE ticket=?", (tr.ticket,)).fetchone()
        r = None
        if row and row["risk"]:
            r = row["side"] * (tr.exit - row["entry"]) / row["risk"]
        self.db.execute("UPDATE trades SET t_out=?, exit=?, reason=?, pnl_money=?, r=? WHERE ticket=?",
                        (iso(tr.t_out), tr.exit, tr.reason, tr.pnl_money, r, tr.ticket))
        self.db.commit()

    def set_post(self, ticket: int, post: dict) -> None:
        self.db.execute("UPDATE trades SET post=? WHERE ticket=?", (json.dumps(post, default=float), ticket))
        self.db.commit()

    def plan(self, ticket: int):
        if ticket not in self._plans:
            self._plans[ticket] = self.db.execute(
                "SELECT plan_day, plan_s_exit, strategy FROM trades WHERE ticket=?", (ticket,)).fetchone()
        return self._plans[ticket]

    def trades(self, where: str = "", args: tuple = ()) -> pd.DataFrame:
        df = pd.read_sql_query(f"SELECT * FROM trades {where} ORDER BY t_in", self.db, params=args)
        for c in ("t_in", "t_out"):
            df[c] = pd.to_datetime(df[c])
        return df

    def signals(self, where: str = "", args: tuple = ()) -> pd.DataFrame:
        df = pd.read_sql_query(f"SELECT * FROM signals {where} ORDER BY ts", self.db, params=args)
        df["ts"] = pd.to_datetime(df["ts"])
        return df

    # ---- eventos y capital
    def event(self, ts, kind: str, detail: str = "") -> None:
        self.db.execute("INSERT INTO events VALUES (?,?,?)", (iso(ts), kind, detail))
        self.db.commit()

    def events(self, where: str = "", args: tuple = ()) -> pd.DataFrame:
        return pd.read_sql_query(f"SELECT * FROM events {where} ORDER BY ts", self.db, params=args)

    def mark_equity(self, ts, equity: float) -> None:
        self.db.execute("INSERT INTO equity VALUES (?,?)", (iso(ts), float(equity)))
        self.db.commit()


def closed_r(journal: Journal) -> np.ndarray:
    df = journal.trades("WHERE t_out IS NOT NULL AND r IS NOT NULL")
    return df["r"].to_numpy()
