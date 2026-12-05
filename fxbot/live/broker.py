"""Lo que el bot necesita de un broker, y un broker simulado para probar sin conectarse a nada.

El motor (`engine.py`) solo habla con esta interfaz. Hay dos implementaciones:
  * `PaperBroker` (este archivo): repite datos historicos minuto a minuto, con los mismos
    costos y reglas de llenado del simulador del laboratorio.
  * `MT5Broker` (`mt5.py`): MetaTrader 5, solo cuentas demo.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pandas as pd

from ..costs import PIP, CostModel
from ..sessions import session_clock
from ..sim import to_ns


@dataclass
class SymbolSpec:
    pair: str
    pip: float
    min_lot: float = 0.01
    lot_step: float = 0.01
    max_lot: float = 50.0
    money_per_price_unit: float = 100_000.0   # dinero por 1,0 de movimiento de precio y por lote


@dataclass
class Quote:
    bid: float
    ask: float


@dataclass
class Position:
    ticket: int
    pair: str
    side: int
    volume: float
    entry: float
    sl: float
    tp: float
    t_in: np.datetime64
    tag: str


@dataclass
class ClosedTrade:
    ticket: int
    pair: str
    side: int
    volume: float
    entry: float
    exit: float
    t_in: np.datetime64
    t_out: np.datetime64
    pnl_money: float
    reason: str               # "sl", "tp", "time" o "manual"
    tag: str = ""


class Broker(Protocol):
    def is_demo(self) -> bool: ...
    def now(self) -> np.datetime64: ...
    def equity(self) -> float: ...
    def spec(self, pair: str) -> SymbolSpec: ...
    def bars(self, pair: str, n: int) -> pd.DataFrame: ...
    def quote(self, pair: str) -> Quote | None: ...
    def positions(self) -> list[Position]: ...
    def market_order(self, pair: str, side: int, volume: float, sl: float, tp: float, tag: str) -> Position | None: ...
    def close(self, ticket: int, reason: str = "time") -> ClosedTrade | None: ...
    def pop_closed(self) -> list[ClosedTrade]: ...


class PaperBroker:
    """Broker simulado: avanza por velas historicas de 1 minuto.

    Ciclo de cada minuto (lo maneja `replay` en run.py):
        1. `engine.step()`  -> el bot ve la vela que acaba de abrir y decide
        2. `process_bar()`  -> se revisa si esa vela toca stops u objetivos
        3. `advance()`      -> siguiente minuto

    Las reglas de llenado son las del simulador: compras al ask, ventas al bid, si una vela toca
    stop y objetivo cuenta el stop, y los huecos se llenan al precio peor.
    """

    def __init__(self, data: dict[str, pd.DataFrame], balance: float = 10_000.0,
                 costs: dict[str, CostModel] | None = None):
        self._balance = balance
        self._pairs = {}
        times = []
        for pair, m1 in data.items():
            cost = (costs or {}).get(pair) or CostModel(pair)
            s, _ = session_clock(m1.index)
            t = m1.index.tz_convert("UTC").tz_localize(None).to_numpy().astype("datetime64[ns]")
            self._pairs[pair] = {"df": m1, "t": t, "o": m1["open"].to_numpy(), "h": m1["high"].to_numpy(),
                                 "l": m1["low"].to_numpy(), "hs": cost.half_spread(s), "cost": cost}
            times.append(t)
        self._clock = np.unique(np.concatenate(times))
        self._k = 0
        self._ticket = 0
        self._open: dict[int, Position] = {}
        self._closed: list[ClosedTrade] = []

    # ---- reloj
    def seek(self, ts) -> None:
        self._k = int(np.searchsorted(self._clock, to_ns(ts), side="left"))

    def advance(self) -> bool:
        self._k += 1
        return self._k < len(self._clock)

    def done(self) -> bool:
        return self._k >= len(self._clock)

    def _idx(self, pair: str) -> int | None:
        """Indice de la vela de este par que abre justo ahora (None si no hay)."""
        p = self._pairs[pair]
        now = self._clock[self._k]
        i = int(np.searchsorted(p["t"], now, side="left"))
        return i if i < len(p["t"]) and p["t"][i] == now else None

    # ---- interfaz
    def is_demo(self) -> bool:
        return True

    def now(self) -> np.datetime64:
        return self._clock[self._k]

    def equity(self) -> float:
        return self._balance

    def spec(self, pair: str) -> SymbolSpec:
        return SymbolSpec(pair=pair, pip=PIP[pair])

    def bars(self, pair: str, n: int) -> pd.DataFrame:
        p = self._pairs[pair]
        now = self._clock[self._k]
        i = int(np.searchsorted(p["t"], now, side="right")) - 1     # ultima vela ya abierta
        if i < 0:
            return p["df"].iloc[0:0]
        out = p["df"].iloc[max(0, i - n + 1): i + 1].copy()
        if p["t"][i] == now:
            # la vela en formacion: el bot solo conoce su apertura
            op = out["open"].iloc[-1]
            out.iloc[-1, out.columns.get_indexer(["high", "low", "close"])] = op
        return out

    def quote(self, pair: str) -> Quote | None:
        i = self._idx(pair)
        if i is None:
            return None
        p = self._pairs[pair]
        return Quote(bid=p["o"][i] - p["hs"][i], ask=p["o"][i] + p["hs"][i])

    def positions(self) -> list[Position]:
        return list(self._open.values())

    def market_order(self, pair, side, volume, sl, tp, tag) -> Position | None:
        q = self.quote(pair)
        if q is None:
            return None
        cost = self._pairs[pair]["cost"]
        slip = cost.slip_entry_pips * cost.pip
        fill = q.ask + slip if side > 0 else q.bid - slip
        self._ticket += 1
        pos = Position(self._ticket, pair, side, volume, float(fill), float(sl), float(tp), self.now(), tag)
        self._open[pos.ticket] = pos
        return pos

    def _settle(self, pos: Position, px: float, reason: str) -> ClosedTrade:
        spec = self.spec(pos.pair)
        pnl = pos.side * (px - pos.entry) * spec.money_per_price_unit * pos.volume
        self._balance += pnl
        del self._open[pos.ticket]
        tr = ClosedTrade(pos.ticket, pos.pair, pos.side, pos.volume, pos.entry, float(px), pos.t_in,
                         self.now(), float(pnl), reason, pos.tag)
        self._closed.append(tr)
        return tr

    def close(self, ticket: int, reason: str = "time") -> ClosedTrade | None:
        pos = self._open.get(ticket)
        if pos is None:
            return None
        q = self.quote(pos.pair)
        if q is None:
            return None
        cost = self._pairs[pos.pair]["cost"]
        slip = cost.slip_entry_pips * cost.pip
        px = q.bid - slip if pos.side > 0 else q.ask + slip
        return self._settle(pos, px, reason)

    def pop_closed(self) -> list[ClosedTrade]:
        out, self._closed = self._closed, []
        return out

    # ---- motor de llenado de stops y objetivos
    def process_bar(self) -> None:
        now = self._clock[self._k]
        for pos in list(self._open.values()):
            i = self._idx(pos.pair)
            if i is None:
                continue
            p = self._pairs[pos.pair]
            cost = p["cost"]
            slip_st = cost.slip_stop_pips * cost.pip
            o, h, l, hs = p["o"][i], p["h"][i], p["l"][i], p["hs"][i]
            entered_now = pos.t_in == now
            if pos.side > 0:
                if (l - hs) <= pos.sl:
                    px = pos.sl if entered_now else min(pos.sl, o - hs)
                    self._settle(pos, px - slip_st, "sl")
                elif (h - hs) >= pos.tp:
                    self._settle(pos, pos.tp, "tp")
            else:
                if (h + hs) >= pos.sl:
                    px = pos.sl if entered_now else max(pos.sl, o + hs)
                    self._settle(pos, px + slip_st, "sl")
                elif (l + hs) <= pos.tp:
                    self._settle(pos, pos.tp, "tp")
