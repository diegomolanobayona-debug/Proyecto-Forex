"""Prueba nula: la estrategia contra entradas al azar con las MISMAS salidas.

Por cada operacion real se arma una gemela al azar: mismo dia, misma distancia de stop y de
objetivo, misma hora limite de salida, pero con el minuto de entrada sorteado dentro de la
ventana permitida y el sentido a cara o sello. Si la estrategia no rinde mas que la nube de
gemelas, su regla de entrada no aporta nada.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .sim import Market, Order, simulate_order


def random_twins(mk: Market, trades: pd.DataFrame, window: tuple[int, int],
                 n_runs: int = 200, seed: int = 11) -> dict:
    rng = np.random.default_rng(seed)
    tmpl = []
    for tr in trades.itertuples(index=False):
        i0, i1 = mk.day_start[int(tr.day)]
        s = mk.s[i0:i1]
        a = i0 + int(np.searchsorted(s, window[0], side="left"))
        b = i0 + int(np.searchsorted(s, window[1], side="left"))
        i_exit = int(tr.i_exit) if tr.reason == "time" else None
        tmpl.append((a, b, abs(tr.entry - tr.sl), abs(tr.tp - tr.entry), int(tr.day), i_exit))
    # hora limite de salida: la misma regla de la estrategia (se recalcula por dia)
    exit_by_day = {}
    for tr in trades.itertuples(index=False):
        if tr.reason == "time":
            exit_by_day[int(tr.day)] = int(tr.i_exit)
    s_exit_guess = int(np.median([mk.s[i] for i in exit_by_day.values()])) if exit_by_day else None

    def exit_idx(day: int) -> int:
        if day in exit_by_day:
            return exit_by_day[day]
        i0, i1 = mk.day_start[day]
        if s_exit_guess is None:
            return i1 - 1
        k = i0 + int(np.searchsorted(mk.s[i0:i1], s_exit_guess, side="left"))
        return min(k, i1 - 1)

    means, curves = [], []
    for _ in range(n_runs):
        rs = []
        for a, b, sl_d, tp_d, day, _ in tmpl:
            ix = exit_idx(day)
            hi = min(b, ix)
            if hi - a < 2:
                continue
            od = Order(side=1 if rng.random() < 0.5 else -1, i_entry=int(rng.integers(a, hi)),
                       i_exit=ix, sl_dist=sl_d, tp_dist=tp_d)
            res = simulate_order(mk, od)
            if res is not None:
                rs.append(res["r"])
        rs = np.asarray(rs)
        means.append(float(rs.mean()) if len(rs) else float("nan"))
        curves.append(np.cumsum(rs))
    means = np.asarray(means)
    real = float(trades["r"].mean())
    m = min(len(c) for c in curves)
    mat = np.vstack([c[:m] for c in curves])
    return {
        "n_runs": n_runs,
        "null_mean_r": float(np.nanmean(means)),
        "null_p05": float(np.nanpercentile(means, 5)),
        "null_p95": float(np.nanpercentile(means, 95)),
        "p_value": float((np.sum(means >= real) + 1) / (n_runs + 1)),
        "band_p05": np.percentile(mat, 5, axis=0),
        "band_p50": np.percentile(mat, 50, axis=0),
        "band_p95": np.percentile(mat, 95, axis=0),
    }
