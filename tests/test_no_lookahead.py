"""La prueba mas importante del proyecto: nada puede usar informacion del futuro.

Si se recortan los datos en un momento T, toda senal anterior a T tiene que salir identica.
Una estrategia que 've' el futuro da ganancias falsas en el backtest y pierde en vivo.
"""
import numpy as np
import pandas as pd
import pytest

from fxbot.costs import CostModel
from fxbot.events import Bars5, day_levels, find_touches
from fxbot.sim import Market
from fxbot.strategies import AsiaMeanReversion, HourlyDrift, LondonBreakout, SweepReversal
from tests.conftest import random_walk_m1


def build(m1):
    mk = Market.from_frame("EUR_USD", m1, CostModel("EUR_USD"))
    b5 = Bars5.from_m1(m1)
    lv = day_levels(mk)
    return mk, b5, lv, find_touches(mk, b5, lv)


def keyed(mk, orders):
    return {(mk.t[o.i_entry], o.side, None if o.sl is None else round(o.sl, 7),
             None if o.sl_dist is None else round(o.sl_dist, 7),
             None if o.tp is None else round(o.tp, 7),
             None if o.stop_level is None else round(o.stop_level, 7)) for o in orders}


@pytest.fixture(scope="module")
def full():
    m1 = random_walk_m1(days=40)
    return m1, build(m1)


@pytest.mark.parametrize("frac", [0.35, 0.5, 0.62, 0.8, 0.93])
def test_signals_do_not_change_when_future_is_removed(full, frac):
    m1, (mk, b5, lv, tc) = full
    cut = int(len(m1) * frac)
    m1c = m1.iloc[:cut]
    mkc, b5c, lvc, tcc = build(m1c)
    t_cut = mkc.t[-1] - np.timedelta64(30, "m")     # margen: la ultima vela de 5 min queda incompleta

    # eventos de la granja
    a = tc[tc["t_known"] <= t_cut][["day", "level", "kind", "extreme", "t_known"]].reset_index(drop=True)
    b = tcc[tcc["t_known"] <= t_cut][["day", "level", "kind", "extreme", "t_known"]].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)

    # ordenes de cada estrategia
    for strat, arg_full, arg_cut in [(SweepReversal(), tc, tcc), (LondonBreakout(), lv, lvc),
                                     (AsiaMeanReversion(), b5, b5c)]:
        of = {k for k in keyed(mk, strat.orders(mk, arg_full)) if k[0] <= t_cut}
        oc = {k for k in keyed(mkc, strat.orders(mkc, arg_cut)) if k[0] <= t_cut}
        assert of == oc, strat.name
        assert len(of) > 0, f"{strat.name}: la prueba no genero senales"


def test_hourly_drift_plan_only_uses_past_years():
    rng = np.random.default_rng(5)
    days = pd.bdate_range("2010-01-04", "2016-12-30")
    idx = ((days - pd.Timestamp("1970-01-01")) // pd.Timedelta(days=1)).to_numpy()
    tab = pd.DataFrame(rng.normal(0, 10, size=(len(idx), 24)), index=idx, columns=range(24))
    tab[6] += 3.0                                   # deriva fuerte en un bloque
    mk = type("M", (), {"cost": CostModel("EUR_USD"), "pip": 1e-4})()
    strat = HourlyDrift(cost_mult=1.0)
    plan_before = strat.plan_for_year(mk, tab, 2016)
    assert any(p["s_in"] <= 6 * 60 < p["s_out"] for p in plan_before)
    tab2 = tab.copy()
    yrs = (pd.Timestamp("1970-01-01") + pd.to_timedelta(tab2.index.to_numpy(), unit="D")).year
    tab2.loc[yrs >= 2016] = 999.0                   # cambiar el futuro no puede cambiar el plan
    assert strat.plan_for_year(mk, tab2, 2016) == plan_before


def test_random_walk_has_no_edge_without_costs():
    """En una caminata aleatoria y sin costos, ninguna regla deberia ganar ni perder en promedio."""
    from fxbot.sim import run_orders
    m1 = random_walk_m1(days=400, seed=9)
    mk = Market.from_frame("EUR_USD", m1, CostModel("EUR_USD", 0.0, 0.0, 0.0))
    b5 = Bars5.from_m1(m1)
    lv = day_levels(mk)
    tc = find_touches(mk, b5, lv)
    for strat, arg in [(SweepReversal(), tc), (LondonBreakout(), lv)]:
        tr = run_orders(mk, strat.orders(mk, arg))
        assert len(tr) > 150
        se = tr["r"].std(ddof=1) / np.sqrt(len(tr))
        assert abs(tr["r"].mean()) < 4 * se, f"{strat.name}: {tr['r'].mean():+.3f}R"
