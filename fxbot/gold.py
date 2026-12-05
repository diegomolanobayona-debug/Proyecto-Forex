"""Ruptura de rango en oro con filtros (idea del video 2: el robot RANGE_BREAKOUT_XAUUSD).

Rango: maximo y minimo de la sesion de Asia (19:00-02:00 NY). Desde las 02:00 hasta las 12:00 NY
se opera la primera ruptura. Stop en la mitad del rango, objetivo a 2 veces el riesgo, cierre a
las 16:00 NY. Una operacion por dia. Filtros del video:
  * tendencia: solo romper a favor de la media exponencial de 200 velas de 15 minutos;
  * tamano del rango: saltar los dias con rango demasiado chico o demasiado grande
    (fuera del 20 %-80 % de los ultimos 60 dias).
El cierre parcial y el stop movil del video no se prueban: el simulador no parte operaciones.

    python -m fxbot.gold --data /ruta/fxdata
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import CostModel
from .data import load_parquet
from .events import day_levels
from .metrics import summarize
from .sessions import FLAT
from .sim import Market, Order, run_orders
from .strategies import _exit_idx, _first_true

WINDOW = (540, 1140)          # 02:00-12:00 NY


def orders(mk: Market, m1: pd.DataFrame, trend: bool, range_filter: bool, rr: float = 2.0,
           buffer_pips: float = 1.0) -> list[Order]:
    lv = day_levels(mk)
    rng = (lv["asia_high"] - lv["asia_low"]).where(lv["valid"])
    lo = rng.rolling(60, min_periods=30).quantile(0.2).shift(1)
    hi = rng.rolling(60, min_periods=30).quantile(0.8).shift(1)
    m15 = m1["close"].resample("15min", label="right", closed="left").last().dropna()
    ema = m15.ewm(span=200, adjust=False).mean()
    ema.index = ema.index.tz_convert("UTC").tz_localize(None)
    out = []
    for d, row in lv.iterrows():
        if not row["valid"] or not np.isfinite(rng[d]) or rng[d] / mk.pip < 10:
            continue
        if range_filter and not (np.isfinite(lo[d]) and lo[d] <= rng[d] <= hi[d]):
            continue
        a, b = mk.first_idx_in_day(d, WINDOW[0]), mk.first_idx_in_day(d, WINDOW[1])
        if a is None:
            continue
        b = b if b is not None else mk.day_start[int(d)][1]
        if b - a < 30:
            continue
        ah, al = row["asia_high"], row["asia_low"]
        buy_lvl = ah + buffer_pips * mk.pip + mk.hs[a]
        sell_lvl = al - buffer_pips * mk.pip - mk.hs[a]
        kb = _first_true((mk.h[a:b] + mk.hs[a:b]) >= buy_lvl)
        ks = _first_true((mk.l[a:b] - mk.hs[a:b]) <= sell_lvl)
        never = b - a + 10
        kb = never if kb is None or kb < 0 else kb
        ks = never if ks is None or ks < 0 else ks
        if trend:
            e = ema.asof(pd.Timestamp(mk.t[a]))
            if not np.isfinite(e):
                continue
            if mk.o[a] > e:
                ks = never
            else:
                kb = never
        if kb == ks:
            continue
        side, k, lvl = (+1, kb, buy_lvl) if kb < ks else (-1, ks, sell_lvl)
        if k >= b - a:
            continue
        out.append(Order(side=side, i_entry=a + k, i_exit=_exit_idx(mk, d, FLAT), sl=(ah + al) / 2.0, rr=rr,
                         stop_level=lvl, tag="ruptura_oro", meta={"range": float(rng[d])}))
    return out


def run(data_dir: Path, end: str = "2014-01-01", start: str | None = None) -> pd.DataFrame:
    m1 = load_parquet(data_dir / "XAU_USD_M1.parquet", start, end)
    mk = Market.from_frame("XAU_USD", m1, CostModel("XAU_USD"))
    rows = []
    for name, tr, rf in (("base", False, False), ("con tendencia", True, False), ("con filtro de rango", False, True),
                         ("con los dos filtros", True, True)):
        t = run_orders(mk, orders(mk, m1, tr, rf))
        s = summarize(t)
        r = t["r"].to_numpy()
        rows.append({"variante": name, "operaciones": s["n"], "acierto": s["win_rate"], "r_media": s["expectancy_r"],
                     "ic95_bajo": s["expectancy_ci95"][0], "ic95_alto": s["expectancy_ci95"][1],
                     "factor_ganancia": s["profit_factor"], "t": float(r.mean() / r.std(ddof=1) * np.sqrt(len(r)))})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    a = ap.parse_args()
    pd.set_option("display.width", 200)
    print(run(Path(a.data)).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
