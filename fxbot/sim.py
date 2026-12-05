"""Simulador de operaciones sobre velas de 1 minuto.

Reglas (todas del lado conservador):
  * compras entran al ask y salen al bid; ventas al reves
  * si en la misma vela se tocan stop y objetivo, cuenta el stop
  * si la vela abre mas alla del stop (hueco), se sale a esa apertura, que es peor
  * el objetivo nunca se llena mejor que su precio
  * hay deslizamiento en la entrada, en el stop y en la salida por tiempo
  * una sola posicion abierta por estrategia
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .costs import CostModel
from .sessions import session_clock

INF = np.iinfo(np.int64).max


def to_ns(ts) -> np.datetime64:
    """Cualquier marca de tiempo (pandas o numpy) a datetime64[ns] sin zona (UTC)."""
    if isinstance(ts, np.datetime64):
        return ts.astype("datetime64[ns]")
    ts = pd.Timestamp(ts)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return ts.to_datetime64().astype("datetime64[ns]")


@dataclass
class Market:
    """Velas de 1 minuto de un par, con reloj de sesion y spread ya calculados."""
    pair: str
    t: np.ndarray        # datetime64[ns] UTC, inicio de vela
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    s: np.ndarray        # reloj de sesion
    day: np.ndarray      # id de dia de trading
    hs: np.ndarray       # medio spread por vela
    cost: CostModel
    day_start: dict = field(default_factory=dict)   # day -> (i0, i1)

    @classmethod
    def from_frame(cls, pair: str, m1: pd.DataFrame, cost: CostModel | None = None) -> "Market":
        cost = cost or CostModel(pair)
        s, day = session_clock(m1.index)
        t = m1.index.tz_convert("UTC").tz_localize(None).to_numpy().astype("datetime64[ns]")
        mk = cls(pair, t, m1["open"].to_numpy(), m1["high"].to_numpy(), m1["low"].to_numpy(),
                 m1["close"].to_numpy(), s, day, cost.half_spread(s), cost)
        # limites de cada dia de trading
        cuts = np.flatnonzero(np.diff(day)) + 1
        starts = np.concatenate(([0], cuts))
        ends = np.concatenate((cuts, [len(day)]))
        mk.day_start = {int(day[a]): (int(a), int(b)) for a, b in zip(starts, ends)}
        return mk

    def with_cost(self, cost: CostModel) -> "Market":
        return Market(self.pair, self.t, self.o, self.h, self.l, self.c, self.s, self.day,
                      cost.half_spread(self.s), cost, self.day_start)

    @property
    def pip(self) -> float:
        return self.cost.pip

    def idx_at_or_after(self, ts) -> int:
        return int(np.searchsorted(self.t, to_ns(ts), side="left"))

    def first_idx_in_day(self, day: int, s_min: int) -> int | None:
        """Primer minuto del dia con reloj >= s_min (o None si no hay)."""
        rng = self.day_start.get(int(day))
        if rng is None:
            return None
        i0, i1 = rng
        k = int(np.searchsorted(self.s[i0:i1], s_min, side="left"))
        return i0 + k if i0 + k < i1 else None


@dataclass
class Order:
    side: int                 # +1 compra, -1 venta
    i_entry: int              # minuto en el que se entra (a su apertura si es a mercado)
    i_exit: int               # minuto de salida por tiempo (a su apertura)
    sl: float | None = None   # nivel absoluto del stop; o
    sl_dist: float | None = None   # distancia del stop desde el precio de entrada
    rr: float | None = None   # objetivo = rr x riesgo; o
    tp: float | None = None   # nivel absoluto del objetivo; o
    tp_dist: float | None = None   # distancia del objetivo desde la entrada
    stop_level: float | None = None  # si no es None, es una orden stop que ya se disparo en i_entry
    tag: str = ""
    meta: dict = field(default_factory=dict)


def _first_true(mask: np.ndarray) -> int:
    if mask.size == 0:
        return INF
    k = int(np.argmax(mask))
    return k if mask[k] else INF


def order_levels(od: Order, fill: float) -> tuple[float, float, float] | None:
    """Stop, objetivo y riesgo (en precio) de una orden para un precio de entrada dado.

    Lo usan el simulador y el bot en vivo, para que los dos calculen exactamente igual.
    Devuelve None si la orden no tiene sentido (stop del lado equivocado, objetivo sin recorrido).
    """
    side = od.side
    sl = od.sl if od.sl is not None else fill - side * od.sl_dist
    risk = side * (fill - sl)
    if not np.isfinite(risk) or risk <= 0:
        return None
    if od.tp is not None:
        tp = od.tp
    elif od.tp_dist is not None:
        tp = fill + side * od.tp_dist
    else:
        tp = fill + side * od.rr * risk
    if side * (tp - fill) <= 0:
        return None
    return float(sl), float(tp), float(risk)


def simulate_order(mk: Market, od: Order) -> dict | None:
    """Ejecuta una orden y devuelve el resultado, o None si no se puede operar."""
    i0, i1 = od.i_entry, od.i_exit
    n = len(mk.t)
    if i0 >= n or i1 <= i0:
        return None
    i1 = min(i1, n - 1)
    if i1 <= i0:
        return None
    side = od.side
    slip_in = mk.cost.slip_entry_pips * mk.pip
    slip_st = mk.cost.slip_stop_pips * mk.pip

    # precio de entrada
    if side > 0:
        px_open = mk.o[i0] + mk.hs[i0]                     # ask
        fill = px_open if od.stop_level is None else max(od.stop_level, px_open)
        fill += slip_in
    else:
        px_open = mk.o[i0] - mk.hs[i0]                     # bid
        fill = px_open if od.stop_level is None else min(od.stop_level, px_open)
        fill -= slip_in

    levels = order_levels(od, fill)
    if levels is None:
        return None
    sl, tp, risk = levels

    hs = mk.hs[i0:i1]
    if side > 0:      # se sale al bid
        hit_sl = (mk.l[i0:i1] - hs) <= sl
        hit_tp = (mk.h[i0:i1] - hs) >= tp
    else:             # se sale al ask
        hit_sl = (mk.h[i0:i1] + hs) >= sl
        hit_tp = (mk.l[i0:i1] + hs) <= tp
    if od.stop_level is not None:
        hit_tp = hit_tp.copy()
        hit_tp[0] = False      # en la vela del disparo no se sabe el orden: no se acredita objetivo
    k_sl, k_tp = _first_true(hit_sl), _first_true(hit_tp)

    if k_sl <= k_tp and k_sl != INF:
        k = i0 + k_sl
        if side > 0:
            px = sl if k_sl == 0 else min(sl, mk.o[k] - mk.hs[k])
            px -= slip_st
        else:
            px = sl if k_sl == 0 else max(sl, mk.o[k] + mk.hs[k])
            px += slip_st
        reason = "sl"
    elif k_tp != INF:
        k, px, reason = i0 + k_tp, tp, "tp"
    else:
        k = i1
        px = mk.o[k] - mk.hs[k] - slip_in if side > 0 else mk.o[k] + mk.hs[k] + slip_in
        reason = "time"

    pnl = side * (px - fill)
    return {
        "pair": mk.pair, "tag": od.tag, "side": side,
        "i_entry": i0, "i_exit": k,
        "t_entry": mk.t[i0], "t_exit": mk.t[k],
        "entry": fill, "exit": px, "sl": sl, "tp": tp,
        "risk_pips": risk / mk.pip, "pnl_pips": pnl / mk.pip, "r": pnl / risk,
        "reason": reason, "day": int(mk.day[i0]), **od.meta,
    }


def run_orders(mk: Market, orders: list[Order], one_at_a_time: bool = True) -> pd.DataFrame:
    """Ejecuta ordenes en orden cronologico; con una posicion a la vez se saltan las que se solapan."""
    out, busy_until = [], -1
    for od in sorted(orders, key=lambda x: x.i_entry):
        if one_at_a_time and od.i_entry < busy_until:
            continue
        res = simulate_order(mk, od)
        if res is None:
            continue
        out.append(res)
        busy_until = res["i_exit"] + 1 if res["reason"] != "time" else res["i_exit"]
    return pd.DataFrame(out)
