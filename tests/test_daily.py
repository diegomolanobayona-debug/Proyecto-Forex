"""Ronda 3: reglas diarias sin mirar el futuro y contabilidad de costos."""
import numpy as np
import pandas as pd
import pytest

from fxbot import daily, gold  # noqa: F401  (gold: que al menos importe)
from fxbot.daily import (RULES, donchian, financing, reversal5, rsi2_pullback, run_instrument, same_month,
                         tsmom, turn_of_month)


def walk(n=1500, seed=4, drift=0.0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2006-01-02", periods=n)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(drift, 0.01, n))), index=idx)


@pytest.mark.parametrize("rule", RULES, ids=[r["id"] for r in RULES])
def test_rules_do_not_look_ahead(rule):
    P = walk()
    full = rule["fn"](P)
    for cut in (700, 1100, 1377):          # 1377 no cae en fin de mes: el calendario si se conoce de antemano
        part = rule["fn"](P.iloc[:cut])
        if rule["id"] == "S1":              # el cambio de mes usa el calendario (conocido), no precios futuros
            last_month = (P.index[:cut].year == P.index[cut - 1].year) & (P.index[:cut].month == P.index[cut - 1].month)
            keep = ~last_month
            pd.testing.assert_series_equal(full.iloc[:cut][keep], part[keep], check_names=False)
        else:
            pd.testing.assert_series_equal(full.iloc[:cut].fillna(0), part.fillna(0), check_names=False)


def test_turn_of_month_window():
    idx = pd.bdate_range("2012-02-01", "2012-03-30")
    sig = turn_of_month(pd.Series(1.0, index=idx))
    held = [d.strftime("%m-%d") for d in idx[sig.to_numpy() > 0]]
    # penultimo y ultimo dia habil de febrero, primero y segundo de marzo; a mitad de mes, fuera
    assert ["02-28", "02-29", "03-01", "03-02"] == [h for h in held if "02-10" < h < "03-20"]
    assert "02-15" not in held and "03-15" not in held


def test_trend_sign_and_dip_buyer_is_long_only():
    up = pd.Series(np.linspace(100, 200, 400), index=pd.bdate_range("2010-01-01", periods=400))
    assert tsmom(up, 63).iloc[-1] == 1 and tsmom(up[::-1].set_axis(up.index), 63).iloc[-1] == -1
    P = walk(drift=0.0005)
    assert set(np.unique(rsi2_pullback(P))) <= {0.0, 1.0}
    assert set(np.unique(reversal5(P))) <= {-1.0, 0.0, 1.0}
    assert set(np.unique(donchian(P))) <= {-1.0, 0.0, 1.0}
    assert set(np.unique(same_month(P))) <= {-1.0, 0.0, 1.0}


def test_costs_reduce_pnl_and_flat_means_zero():
    P = walk(600, drift=0.001)
    flat = run_instrument("EUR_USD", P, pd.Series(0.0, index=P.index))
    assert flat["net"].abs().sum() == 0
    long = run_instrument("EUR_USD", P, pd.Series(1.0, index=P.index))
    free = run_instrument("EUR_USD", P, pd.Series(1.0, index=P.index), cost_factor=0.0)
    assert free["net"].sum() == pytest.approx(free["gross"].sum())
    assert long["net"].sum() < free["net"].sum()
    # la posicion de hoy solo gana con el retorno de manana
    r = P.pct_change().to_numpy()
    k = int(np.flatnonzero(long["pos"].to_numpy() != 0)[0])
    assert long["gross"].iloc[k] == 0 and long["gross"].iloc[k + 1] == pytest.approx(long["pos"].iloc[k] * r[k + 1])


def test_futures_financing_has_no_markup():
    y = np.array([2012, 2019])
    cfd_l, cfd_s = financing("SPX500_USD", y)
    fut_l, fut_s = financing("SPX500_USD", y, "futuros")
    assert np.all(cfd_l > fut_l) and np.all(cfd_s > fut_s)
    assert np.allclose(financing("USB10Y_USD", y, "futuros"), 0)
