import numpy as np
import pytest

from fxbot.costs import CostModel
from fxbot.sim import Order, run_orders, simulate_order
from tests.conftest import make_m1

PIP = 1e-4
START = "2019-07-02 08:00"     # 04:00 NY: spread base (0,9 pips en EUR/USD)


def test_long_hits_target(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000, 1.1005, 1.1012, 1.1025, 1.1030]), zero_cost)
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.0990, rr=2.0))
    assert r["reason"] == "tp"
    assert r["entry"] == pytest.approx(1.1000)
    assert r["tp"] == pytest.approx(1.1020)
    assert r["r"] == pytest.approx(2.0)


def test_long_hits_stop(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000, 1.0996, 1.0988, 1.0980, 1.0990]), zero_cost)
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.0990, rr=2.0))
    assert r["reason"] == "sl"
    assert r["r"] == pytest.approx(-1.0)


def test_same_bar_stop_and_target_counts_as_stop(mk_factory, zero_cost):
    m1 = make_m1(START, [1.1000, 1.1000, 1.1000, 1.1000])
    m1.iloc[2, m1.columns.get_loc("high")] = 1.1030
    m1.iloc[2, m1.columns.get_loc("low")] = 1.0980
    mk = mk_factory(m1, zero_cost)
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=3, sl=1.0990, rr=2.0))
    assert r["reason"] == "sl"


def test_gap_through_stop_exits_at_worse_open(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000, 1.1000, 1.0970, 1.0970, 1.0970]), zero_cost)
    # la vela 3 abre en 1.0970, por debajo del stop 1.0990
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.0990, rr=2.0))
    assert r["reason"] == "sl"
    assert r["exit"] <= 1.0990
    assert r["r"] <= -1.0


def test_time_exit(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000, 1.1002, 1.1003, 1.1004, 1.1005]), zero_cost)
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.0990, rr=2.0))
    assert r["reason"] == "time"
    assert r["exit"] == pytest.approx(1.1004)      # apertura de la vela 4


def test_short_is_symmetric(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000, 1.0995, 1.0985, 1.0975, 1.0970]), zero_cost)
    r = simulate_order(mk, Order(side=-1, i_entry=1, i_exit=4, sl=1.1010, rr=2.0))
    assert r["reason"] == "tp"
    assert r["r"] == pytest.approx(2.0)


def test_costs_make_a_flat_trade_lose_the_spread(mk_factory):
    mk = mk_factory(make_m1(START, [1.1000] * 6), CostModel("EUR_USD", 1.0, 0.1, 0.2))
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=5, sl_dist=20 * PIP, rr=2.0))
    # compra al ask (medio + 0,45), sale al bid (medio - 0,45), mas 0,1 de deslizamiento por lado
    assert r["pnl_pips"] == pytest.approx(-(0.9 + 0.2), abs=1e-6)
    r = simulate_order(mk, Order(side=-1, i_entry=1, i_exit=5, sl_dist=20 * PIP, rr=2.0))
    assert r["pnl_pips"] == pytest.approx(-(0.9 + 0.2), abs=1e-6)


def test_short_stop_triggers_on_ask(mk_factory):
    # el medio llega a 1.10096; el ask (medio + 0,45 pips) toca el stop 1.1010
    m1 = make_m1(START, [1.1000, 1.1000, 1.10096, 1.1000, 1.1000])
    mk = mk_factory(m1, CostModel("EUR_USD", 1.0, 0.0, 0.0))
    r = simulate_order(mk, Order(side=-1, i_entry=1, i_exit=4, sl=1.1010, rr=2.0))
    assert r["reason"] == "sl"


def test_stop_entry_does_not_credit_target_on_fill_bar(mk_factory, zero_cost):
    m1 = make_m1(START, [1.1000, 1.1000, 1.1000, 1.1000, 1.1000])
    m1.iloc[1, m1.columns.get_loc("high")] = 1.1050      # dispara y "toca" objetivo en la misma vela
    mk = mk_factory(m1, zero_cost)
    r = simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.0995, rr=2.0, stop_level=1.1005))
    assert r["entry"] == pytest.approx(1.1005)
    assert r["reason"] != "tp"


def test_one_position_at_a_time(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000] * 20), zero_cost)
    orders = [Order(side=1, i_entry=1, i_exit=10, sl_dist=10 * PIP, rr=2.0),
              Order(side=1, i_entry=5, i_exit=15, sl_dist=10 * PIP, rr=2.0),
              Order(side=1, i_entry=10, i_exit=18, sl_dist=10 * PIP, rr=2.0)]
    tr = run_orders(mk, orders)
    assert list(tr["i_entry"]) == [1, 10]
    assert len(run_orders(mk, orders, one_at_a_time=False)) == 3


def test_invalid_orders_are_rejected(mk_factory, zero_cost):
    mk = mk_factory(make_m1(START, [1.1000] * 5), zero_cost)
    assert simulate_order(mk, Order(side=1, i_entry=3, i_exit=3, sl=1.0990, rr=2.0)) is None
    assert simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.1010, rr=2.0)) is None   # stop del lado malo
    assert np.isfinite(simulate_order(mk, Order(side=1, i_entry=1, i_exit=4, sl=1.0990, rr=2.0))["r"])
