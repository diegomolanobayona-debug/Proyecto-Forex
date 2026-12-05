"""Revision de errores: lo que el bot aprende al final de cada dia.

Cuatro cosas, todas a partir de la bitacora:
  1. Lectura de cada operacion: si perdio, que hizo el precio despues del stop (el stop quedo
     apretado, o la direccion estaba mal).
  2. Senales que no tomo (por noticia, por spread, por contexto en pausa): se calcula como les
     habria ido, para saber si esos filtros ayudan o estorban.
  3. Contextos (par, nivel, hora) donde pierde de forma repetida: se ponen en pausa solos, y
     vuelven solos si sus senales, seguidas en la sombra, dejan de perder.
  4. Marcador contra el criterio para pensar en dinero real.

Un dia malo no cambia reglas: diez operaciones no distinguen una mala regla de una mala racha.
El bot corrige cuando el patron tiene suficientes casos.

    python -m fxbot.live.review bitacora.sqlite
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from ..costs import PIP, CostModel
from ..metrics import summarize
from ..sessions import day_to_date, session_clock
from ..sim import Market, Order, simulate_order, to_ns
from .journal import Journal, contexts

SHADOW_REASONS = ("noticia", "spread", "contexto en pausa", "freno")   # filtros que se evaluan en la sombra
CRITERIA = {"n": 300, "pf": 1.3}



def _js(x) -> dict:
    """Lee un campo JSON de la bitacora; vacio, nulo o NaN (asi llegan de pandas) da {}."""
    if not isinstance(x, (str, bytes, bytearray)) or not x:
        return {}
    try:
        out = json.loads(x)
    except ValueError:
        return {}
    return out if isinstance(out, dict) else {}

# ------------------------------------------------------------------ 1. lectura de cada operacion
def postmortem(tr: pd.Series, m1: pd.DataFrame) -> dict:
    """Que hizo el precio durante la operacion y despues de salir (hasta la hora limite del plan)."""
    idx = m1.index.tz_convert("UTC").tz_localize(None)
    s, day = session_clock(m1.index)
    side, entry, risk = int(tr["side"]), float(tr["entry"]), float(tr["risk"])
    during = np.asarray((idx >= tr["t_in"]) & (idx <= tr["t_out"]))
    after = np.asarray(idx > tr["t_out"]) & (day == tr["plan_day"]) & (s < tr["plan_s_exit"])
    hi_all, lo_all = m1["high"].to_numpy(), m1["low"].to_numpy()
    out = {}
    if during.any():
        hi, lo = hi_all[during].max(), lo_all[during].min()
        out["mejor_r"] = float((hi - entry) / risk if side > 0 else (entry - lo) / risk)
        out["peor_r"] = float((entry - lo) / risk if side > 0 else (hi - entry) / risk)
    if tr["reason"] == "sl":
        if after.any():
            hi, lo = hi_all[after].max(), lo_all[after].min()
            reached = hi >= tr["tp"] if side > 0 else lo <= tr["tp"]
            worse = (tr["sl"] - lo) / risk if side > 0 else (hi - tr["sl"]) / risk
            if reached:
                out["lectura"] = "stop apretado: después del stop el precio llegó al objetivo"
            elif worse >= 1.0:
                out["lectura"] = "dirección equivocada: el precio siguió en contra"
            else:
                out["lectura"] = "sin dirección: ni objetivo ni caída fuerte después del stop"
        else:
            out["lectura"] = "sin datos después del stop"
    elif tr["reason"] == "tp":
        out["lectura"] = "llegó al objetivo"
    elif tr["reason"] == "time":
        out["lectura"] = "salió por hora límite"
    else:
        out["lectura"] = "cerrada a mano"
    return out


def run_postmortems(journal: Journal, day: int, bars: dict[str, pd.DataFrame]) -> None:
    df = journal.trades("WHERE plan_day=? AND t_out IS NOT NULL", (int(day),))
    for _, tr in df.iterrows():
        m1 = bars.get(tr["pair"])
        if m1 is not None and len(m1) and tr["risk"]:
            journal.set_post(int(tr["ticket"]), postmortem(tr, m1))


# ------------------------------------------------------------------ 2. senales no tomadas
def _day_bounds(day: int) -> tuple[str, str]:
    date = pd.Timestamp(day_to_date(day).date())
    return str(date - pd.Timedelta(hours=8)), str(date + pd.Timedelta(hours=24))


def run_shadows(journal: Journal, day: int, bars: dict[str, pd.DataFrame]) -> None:
    """Simula, con las reglas del laboratorio, las senales del dia que el bot decidio no tomar."""
    lo, hi = _day_bounds(day)
    sg = journal.signals("WHERE ts>=? AND ts<? AND decision='omitida' AND shadow_r IS NULL AND sl IS NOT NULL",
                         (lo, hi))
    markets: dict[str, Market] = {}
    for _, g in sg.iterrows():
        m1 = bars.get(g["pair"])
        if m1 is None or len(m1) == 0:
            continue
        mk = markets.get(g["pair"])
        if mk is None:
            mk = markets[g["pair"]] = Market.from_frame(g["pair"], m1, CostModel(g["pair"]))
        i = mk.idx_at_or_after(to_ns(g["ts"]))
        if i >= len(mk.t) or mk.t[i] != to_ns(g["ts"]):
            continue
        meta = _js(g["meta"])
        d = int(mk.day[i])
        i_exit = mk.first_idx_in_day(d, int(meta.get("s_exit", 1380)))
        if i_exit is None:
            i_exit = mk.day_start[d][1] - 1
        res = simulate_order(mk, Order(side=int(g["side"]), i_entry=i, i_exit=i_exit,
                                       sl=float(g["sl"]), tp=float(g["tp"])))
        if res is not None:
            journal.set_shadow(g["strategy"], g["pair"], g["ts"], res["r"])


# ------------------------------------------------------------------ 3. contextos y pausas
def results(journal: Journal) -> pd.DataFrame:
    """Una fila por senal con resultado: las operaciones reales y las seguidas en la sombra."""
    tr = journal.trades("WHERE t_out IS NOT NULL AND r IS NOT NULL")
    rows = [{"ts": t["t_in"], "strategy": t["strategy"], "pair": t["pair"], "r": float(t["r"]),
             "meta": _js(t["meta"]), "fuente": "real",
             "lectura": _js(t["post"]).get("lectura", "")}
            for _, t in tr.iterrows()]
    sg = journal.signals("WHERE shadow_r IS NOT NULL")
    for _, g in sg.iterrows():
        if any(k in (g["reason"] or "") for k in SHADOW_REASONS):
            rows.append({"ts": g["ts"], "strategy": g["strategy"], "pair": g["pair"], "r": float(g["shadow_r"]),
                         "meta": _js(g["meta"]), "fuente": "sombra", "lectura": ""})
    df = pd.DataFrame(rows, columns=["ts", "strategy", "pair", "r", "meta", "fuente", "lectura"])
    return df.sort_values("ts").reset_index(drop=True)


def _stat(r: np.ndarray) -> tuple[float, float]:
    mean = float(r.mean())
    sd = r.std(ddof=1) if len(r) > 1 else 0.0
    return mean, float(mean / (sd / np.sqrt(len(r)))) if sd > 0 else 0.0


def context_table(journal: Journal, window: int = 60) -> pd.DataFrame:
    """Resultado por contexto sobre sus ultimas `window` senales (reales y en la sombra)."""
    df = results(journal)
    cols = ["contexto", "n", "acierto", "r_media", "t", "en_pausa"]
    if df.empty:
        return pd.DataFrame(columns=cols + ["suficiente"])
    paused = journal.paused()
    bucket: dict[str, list[float]] = {}
    for _, row in df.iterrows():
        for c in contexts(row["strategy"], row["pair"], row["meta"]):
            bucket.setdefault(c, []).append(row["r"])
    rows = []
    for c, vals in bucket.items():
        r = np.asarray(vals[-window:], dtype=float)
        mean, t = _stat(r)
        rows.append({"contexto": c, "n": len(r), "acierto": float((r > 0).mean()), "r_media": mean, "t": t,
                     "en_pausa": c in paused})
    out = pd.DataFrame(rows, columns=cols)
    out["suficiente"] = out["n"] >= 30
    return out.sort_values(["suficiente", "t"], ascending=[False, True]).reset_index(drop=True)


def update_pauses(journal: Journal, now, min_n: int = 30, t_pause: float = -2.0, window: int = 60) -> list[str]:
    """Pone en pausa los contextos que pierden de forma repetida y reactiva los que se recuperan."""
    changes = []
    paused = journal.paused()
    tab = context_table(journal, window)
    for _, row in tab.iterrows():
        c = row["contexto"]
        if c not in paused and row["n"] >= min_n and row["t"] <= t_pause:
            motivo = f"{int(row['n'])} señales, promedio {row['r_media']:+.2f} R"
            journal.pause(c, now, motivo)
            journal.event(now, "contexto en pausa", f"{c}: {motivo}")
            changes.append(f"En pausa: {c} ({motivo})")
    if paused:
        df = results(journal)
        for c, since in paused.items():
            r = np.asarray([row["r"] for _, row in df[df["ts"] > pd.Timestamp(since)].iterrows()
                            if c in contexts(row["strategy"], row["pair"], row["meta"])], dtype=float)
            if len(r) >= min_n and r.mean() >= 0:
                journal.unpause(c)
                journal.event(now, "contexto reactivado", f"{c}: {len(r)} señales en la sombra, {r.mean():+.2f} R")
                changes.append(f"Reactivado: {c} ({len(r)} señales en la sombra, promedio {r.mean():+.2f} R)")
    return changes


# ------------------------------------------------------------------ 4. marcador
def scorecard(journal: Journal) -> dict:
    tr = journal.trades("WHERE t_out IS NOT NULL AND r IS NOT NULL")
    if tr.empty:
        return {"n": 0, "cumple": False}
    pip = tr["pair"].map(PIP).to_numpy()
    frame = pd.DataFrame({"t_entry": tr["t_in"], "r": tr["r"].astype(float),
                          "pnl_pips": tr["side"] * (tr["exit"] - tr["entry"]) / pip,
                          "risk_pips": tr["risk"] / pip, "reason": tr["reason"]})
    out = summarize(frame)
    out["cumple"] = bool(out["n"] >= CRITERIA["n"] and out["expectancy_ci95"][0] > 0
                         and out["profit_factor"] >= CRITERIA["pf"])
    return out


def scorecard_text(sc: dict) -> str:
    if sc["n"] == 0:
        return "Marcador: todavía no hay operaciones cerradas."
    lo, hi = sc["expectancy_ci95"]
    return (f"Marcador acumulado: {sc['n']} de {CRITERIA['n']} operaciones; promedio {sc['expectancy_r']:+.3f} R "
            f"(rango probable {lo:+.3f} a {hi:+.3f}); factor de ganancia {sc['profit_factor']:.2f} "
            f"(se pide {CRITERIA['pf']} o más). "
            + ("Cumple el criterio." if sc["cumple"] else "Todavía no cumple el criterio para pensar en dinero real."))


# ------------------------------------------------------------------ resumen del dia
def daily_summary(journal: Journal, day: int, equity: float | None = None, changes: list[str] | None = None,
                  calendar_note: str = "", tz: str = "UTC") -> str:
    date = day_to_date(day).date()
    tr = journal.trades("WHERE plan_day=?", (int(day),))
    closed = tr[tr["t_out"].notna()]
    lo, hi = _day_bounds(day)
    sg = journal.signals("WHERE ts>=? AND ts<?", (lo, hi))
    L = [f"# Resumen del {date} (cuenta demo)", ""]
    if closed.empty:
        L += ["No se cerró ninguna operación.", ""]
    else:
        r = closed["r"].to_numpy(dtype=float)
        wins = int((r > 0).sum())
        L += [f"- Operaciones cerradas: {len(r)} ({wins} ganadas, {len(r) - wins} perdidas)",
              f"- Resultado: {r.sum():+.2f} R ({closed['pnl_money'].sum():+.2f} en dinero de la cuenta demo)"]
        if equity is not None:
            L.append(f"- Capital de la cuenta demo: {equity:,.2f}")
        place = tz.split("/")[-1].replace("_", " ")
        L += ["", f"| Hora ({place}) | Par | Estrategia | Lado | Resultado | Salida | Lectura |",
              "|---|---|---|---|---:|---|---|"]
        for _, t in closed.iterrows():
            post = _js(t["post"])
            local = t["t_in"].tz_localize("UTC").tz_convert(tz)
            how = {"sl": "stop", "tp": "objetivo", "time": "hora límite", "manual": "a mano",
                   "regla": "rebote"}.get(t["reason"], t["reason"])
            L.append(f"| {local:%H:%M} | {t['pair'].replace('_', '/')} | {t['strategy']} | "
                     f"{'compra' if t['side'] > 0 else 'venta'} | {t['r']:+.2f} R | {how} | "
                     f"{post.get('lectura', '')} |")
        L.append("")
        losses = closed[closed["r"] < 0]
        if len(losses):
            reads = pd.Series([(_js(p).get("lectura", "").split(":")[0] or "sin lectura")
                               for p in losses["post"]]).value_counts()
            L += ["## Qué pasó con las pérdidas", ""] + [f"- {n} x {k}" for k, n in reads.items()] + [""]
    skipped = sg[sg["decision"] != "tomada"]
    if not skipped.empty:
        L += ["## Señales que no tomó", ""]
        for reason, g in skipped.groupby("reason"):
            sh = g["shadow_r"].dropna()
            extra = f" (les habría ido {sh.sum():+.2f} R en total)" if len(sh) else ""
            L.append(f"- {len(g)} por {reason}{extra}")
        L.append("")
    L += ["## Corrección de rumbo", ""]
    L += [f"- {c}" for c in (changes or [])] or ["- Hoy no cambió nada: ningún contexto junta suficientes casos "
                                                  "en contra para pausarlo, ni a favor para reactivarlo."]
    paused = journal.paused()
    if paused:
        L += ["", "Contextos en pausa ahora: " + "; ".join(sorted(paused)) + "."]
    ev = journal.events("WHERE ts>=? AND ts<? AND kind LIKE 'freno%'", (lo, hi))
    if not ev.empty:
        L += ["", "## Frenos", ""] + [f"- {e['kind']}: {e['detail']}" for _, e in ev.iterrows()]
    L += ["", scorecard_text(scorecard(journal)), ""]
    if calendar_note:
        L += [f"Calendario de noticias: {calendar_note}", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("journal")
    a = ap.parse_args()
    j = Journal(a.journal)
    print(scorecard_text(scorecard(j)), "\n")
    tab = context_table(j)
    if tab.empty:
        return
    pd.set_option("display.width", 200)
    print(tab.round(3).to_string(index=False))
    print("\nCon menos de 30 señales en un contexto (suficiente = False), su número es ruido.")


if __name__ == "__main__":
    main()
