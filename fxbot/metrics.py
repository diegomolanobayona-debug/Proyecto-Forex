"""Metricas de un conjunto de operaciones. La unidad principal es R (multiplos del riesgo)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def max_drawdown(cum: np.ndarray) -> float:
    if len(cum) == 0:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate(([0.0], cum)))[1:]
    return float((peak - cum).max())


def longest_losing_streak(r: np.ndarray) -> int:
    best = cur = 0
    for v in r:
        cur = cur + 1 if v < 0 else 0
        best = max(best, cur)
    return best


def bootstrap_ci(r: np.ndarray, n_boot: int = 2000, seed: int = 7) -> tuple[float, float]:
    if len(r) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(r), size=(n_boot, len(r)))
    means = r[idx].mean(axis=1)
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def summarize(tr: pd.DataFrame) -> dict:
    if tr is None or len(tr) == 0:
        return {"n": 0}
    tr = tr.sort_values("t_entry")
    r, pips = tr["r"].to_numpy(), tr["pnl_pips"].to_numpy()
    wins, losses = r[r > 0], r[r <= 0]
    gp, gl = pips[pips > 0].sum(), -pips[pips <= 0].sum()
    lo, hi = bootstrap_ci(r)
    sd = r.std(ddof=1) if len(r) > 1 else float("nan")
    return {
        "n": int(len(r)),
        "win_rate": float((r > 0).mean()),
        "avg_win_r": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss_r": float(losses.mean()) if len(losses) else 0.0,
        "expectancy_r": float(r.mean()),
        "expectancy_ci95": [lo, hi],
        "t_stat": float(r.mean() / (sd / np.sqrt(len(r)))) if sd and sd > 0 else float("nan"),
        "expectancy_pips": float(pips.mean()),
        "profit_factor": float(gp / gl) if gl > 0 else float("inf"),
        "total_r": float(r.sum()),
        "max_dd_r": max_drawdown(np.cumsum(r)),
        "longest_losing_streak": longest_losing_streak(r),
        "avg_risk_pips": float(tr["risk_pips"].mean()),
        "exit_tp": float((tr["reason"] == "tp").mean()),
        "exit_sl": float((tr["reason"] == "sl").mean()),
        "exit_time": float((tr["reason"] == "time").mean()),
    }


def by_year(tr: pd.DataFrame) -> list[dict]:
    if tr is None or len(tr) == 0:
        return []
    y = pd.to_datetime(tr["t_entry"]).dt.year
    out = []
    for year, g in tr.groupby(y):
        out.append({"year": int(year), "n": int(len(g)), "win_rate": float((g["r"] > 0).mean()),
                    "total_r": float(g["r"].sum()), "expectancy_r": float(g["r"].mean())})
    return out
