"""Granja de datos: niveles de liquidez y lo que el precio hace al tocarlos.

Vocabulario:
  * nivel: maximo/minimo del rango asiatico (asia_high / asia_low) y del dia anterior (pdh / pdl)
  * toque: la primera vela de 5 min del dia que supera el nivel por `pen_pips`
  * barrida (sweep): tras el toque, alguna de las siguientes `k_reject` velas cierra de vuelta
    adentro del nivel
  * ruptura (breakout): ninguna cierra de vuelta adentro

Cada evento guarda el momento en que YA se conoce (`t_known`); nada de lo que pasa despues
se usa para decidir.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import resample
from .sessions import ASIA, session_clock
from .sim import Market, to_ns

M5 = np.timedelta64(5, "m")


@dataclass
class Bars5:
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    s: np.ndarray
    day: np.ndarray
    day_range: dict      # day -> (i0, i1)

    @classmethod
    def from_m1(cls, m1: pd.DataFrame) -> "Bars5":
        b = resample(m1, 5)
        s, day = session_clock(b.index)
        t = b.index.tz_convert("UTC").tz_localize(None).to_numpy().astype("datetime64[ns]")
        cuts = np.flatnonzero(np.diff(day)) + 1
        starts = np.concatenate(([0], cuts))
        ends = np.concatenate((cuts, [len(day)]))
        rng = {int(day[a]): (int(a), int(e)) for a, e in zip(starts, ends)}
        return cls(t, b["open"].to_numpy(), b["high"].to_numpy(), b["low"].to_numpy(),
                   b["close"].to_numpy(), s, day, rng)


def day_levels(mk: Market, min_bars: int = 1000, min_asia_bars: int = 250) -> pd.DataFrame:
    """Tabla por dia de trading: rango asiatico, maximo/minimo del dia y del dia previo.

    `valid` solo usa lo que ya se sabe a las 02:00 NY (hubo sesion asiatica con datos).
    `full` marca dias completos y se usa unicamente para el dia SIGUIENTE (pdh / pdl).
    """
    rows = []
    for d, (i0, i1) in mk.day_start.items():
        s = mk.s[i0:i1]
        a = (s >= ASIA[0]) & (s < ASIA[1])
        rows.append({
            "day": d, "n": i1 - i0,
            "valid": int(a.sum()) >= min_asia_bars,
            "full": (i1 - i0) >= min_bars,
            "asia_high": mk.h[i0:i1][a].max() if a.any() else np.nan,
            "asia_low": mk.l[i0:i1][a].min() if a.any() else np.nan,
            "day_high": mk.h[i0:i1].max(), "day_low": mk.l[i0:i1].min(),
        })
    lv = pd.DataFrame(rows).sort_values("day").reset_index(drop=True)
    prev = lv[["day_high", "day_low"]].where(lv["full"]).ffill().shift(1)
    lv["pdh"], lv["pdl"] = prev["day_high"], prev["day_low"]
    return lv.set_index("day")


LEVELS = {            # nombre -> (lado, reloj desde el que el nivel puede tocarse)
    "asia_high": (+1, ASIA[1]),
    "asia_low": (-1, ASIA[1]),
    "pdh": (+1, 0),
    "pdl": (-1, 0),
}


def find_touches(mk: Market, b5: Bars5, levels: pd.DataFrame,
                 pen_pips: float = 1.0, k_reject: int = 3) -> pd.DataFrame:
    """Primer toque de cada nivel en cada dia, clasificado como barrida o ruptura."""
    pen = pen_pips * mk.pip
    rows = []
    for d, lv in levels.iterrows():
        if d not in b5.day_range:
            continue
        i0, i1 = b5.day_range[d]
        s = b5.s[i0:i1]
        for name, (side, s_from) in LEVELS.items():
            L = lv[name]
            # los niveles de Asia exigen sesion asiatica con datos (se sabe a las 02:00 NY);
            # los del dia previo se conocen desde el inicio del dia
            if not np.isfinite(L) or (name.startswith("asia") and not lv["valid"]):
                continue
            armed = s >= s_from
            if side > 0:
                touch = armed & (b5.h[i0:i1] >= L + pen)
            else:
                touch = armed & (b5.l[i0:i1] <= L - pen)
            if not touch.any():
                continue
            i = i0 + int(np.argmax(touch))
            j_end = min(i + k_reject, i1 - 1)
            closes = b5.c[i:j_end + 1]
            back = closes < L if side > 0 else closes > L
            if back.any():
                j = i + int(np.argmax(back))
                kind = "sweep"
            else:
                j = j_end
                kind = "breakout"
            ext = b5.h[i:j + 1].max() if side > 0 else b5.l[i:j + 1].min()
            rows.append({
                "day": int(d), "level": name, "side": side, "price": float(L),
                "i5_touch": i, "i5_confirm": j, "kind": kind, "extreme": float(ext),
                "s_touch": int(b5.s[i]), "t_touch": b5.t[i],
                "t_known": b5.t[j] + M5,
            })
    return pd.DataFrame(rows)


def touch_outcomes(mk: Market, touches: pd.DataFrame, horizons=(60, 240)) -> pd.DataFrame:
    """Para cada toque: cuanto se movio el precio DESPUES de conocerse, a favor de la ruptura.

    move_H > 0 significa que el precio siguio en la direccion de la ruptura H minutos despues;
    move_H < 0, que se devolvio. Se mide en pips desde el precio medio en `t_known`.
    """
    out = touches.copy()
    n = len(mk.t)
    for H in horizons:
        mv = np.full(len(out), np.nan)
        for r, (tk, side, d) in enumerate(zip(out["t_known"].to_numpy(), out["side"].to_numpy(),
                                              out["day"].to_numpy())):
            tk = to_ns(tk)
            a = mk.idx_at_or_after(tk)
            if a >= n or mk.day[a] != d:
                continue
            b = mk.idx_at_or_after(tk + np.timedelta64(H, "m"))
            b = min(b, mk.day_start[int(d)][1] - 1)
            if b <= a:
                continue
            mv[r] = side * (mk.o[b] - mk.o[a]) / mk.pip
        out[f"move_{H}"] = mv
    return out
