"""Pares: sin mirar el futuro, y gana antes de costos cuando el spread de verdad vuelve."""
import numpy as np
import pandas as pd

from fxbot.pairs import PairRule, backtest, signals


def synthetic(n=4000, seed=3, kappa=0.15):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2010-01-04", periods=n, freq="h", tz="UTC")
    b = np.cumsum(rng.normal(0, 0.002, n))
    s = np.zeros(n)
    for i in range(1, n):                                   # spread que vuelve a cero (AR(1))
        s[i] = (1 - kappa) * s[i - 1] + rng.normal(0, 0.001)
    a = 0.8 * b + s
    pa, pb = np.exp(a) * 1.2, np.exp(b) * 1.5
    df = pd.DataFrame({"open_a": pa, "close_a": pa, "open_b": pb, "close_b": pb}, index=idx)
    return df


def test_signals_do_not_use_the_future():
    df = synthetic()
    full = signals(df, 120)
    cut = signals(df.iloc[:2500], 120)
    pd.testing.assert_frame_equal(full.iloc[:2500], cut)


def test_mean_reverting_spread_makes_money_before_costs():
    df = synthetic()
    tr = backtest(df, signals(df, 240), PairRule(lookback=240, entry=2.0), 0.0, 0.0)
    assert len(tr) > 30
    assert tr["bruto_pb"].mean() > 0
    assert set(tr["salida"]) <= {"objetivo", "stop", "tiempo", "viernes"}
    assert (tr["t_exit"] > tr["t_entry"]).all()


def test_random_walks_do_not_make_money():
    rng = np.random.default_rng(5)
    idx = pd.date_range("2010-01-04", periods=6000, freq="h", tz="UTC")
    pa, pb = np.exp(np.cumsum(rng.normal(0, 0.002, 6000))), np.exp(np.cumsum(rng.normal(0, 0.002, 6000)))
    df = pd.DataFrame({"open_a": pa, "close_a": pa, "open_b": pb, "close_b": pb}, index=idx)
    tr = backtest(df, signals(df, 240), PairRule(), 0.0, 0.0)
    if len(tr) > 10:
        x = tr["bruto_pb"]
        assert abs(x.mean()) < 3 * x.std(ddof=1) / np.sqrt(len(x))
