"""Compra de caidas en indices: decide igual que el laboratorio y opera bien en el terminal."""
import numpy as np
import pandas as pd
import pytest

from fxbot.daily import rsi2_pullback
from fxbot.live import indices as ix
from fxbot.live.journal import Journal
from fxbot.live.mt5 import MT5Broker

from .fake_mt5 import FakeMT5


def daily_walk(n=900, seed=2):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-02", periods=n)
    return pd.Series(4000 * np.exp(np.cumsum(rng.normal(0.0004, 0.011, n))), index=idx)


def test_live_decision_matches_the_lab_rule_day_by_day():
    P = daily_walk()
    lab = rsi2_pullback(P).to_numpy()
    pos, live = 0, []
    for i in range(len(P)):
        a = ix.decide(P.iloc[:i].to_numpy(), P.iloc[i], pos == 1)
        if a == "comprar":
            pos = 1
        elif a == "vender":
            pos = 0
        live.append(pos)
    live = np.array(live, dtype=float)
    assert lab.sum() > 20                                   # hubo operaciones
    assert np.array_equal(live[210:], lab[210:])


def hourly_index(days=420, seed=8):
    """Velas de 1 hora de un indice, 24 h de domingo a viernes, en UTC."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-05-01", periods=days * 24, freq="h", tz="UTC")
    idx = idx[idx.tz_convert("America/New_York").dayofweek < 5]
    c = 6000 * np.exp(np.cumsum(rng.normal(0.00002, 0.002, len(idx))))
    return pd.DataFrame({"open": c, "high": c * 1.0005, "low": c * 0.9995, "close": c}, index=idx)


def make_broker(m, now):
    fake = FakeMT5(m, now, symbol="US500", server_hours=2.0, spread_points=50)
    base = fake.symbol_info

    def realista(name):                       # US500: 1 USD por punto y por lote (el lote minimo cabe en 500 USD)
        info = base(name)
        if info is not None:
            info.trade_tick_value, info.trade_tick_size = 0.01, 0.01
        return info
    fake.symbol_info = realista
    b = MT5Broker(mt5=fake, clock=fake.clock)
    b.connect()
    b.detect_offset("SPX500_USD")
    return fake, b


def test_daily_closes_are_the_4pm_new_york_close():
    m = hourly_index()
    now = "2026-06-10 19:55"                                 # 15:55 NY (verano)
    fake, b = make_broker(m, now)
    assert b.symbol("SPX500_USD") == "US500"
    closes = b.daily_closes("SPX500_USD")
    ny = m.tz_convert("America/New_York") if False else m.copy()
    ny.index = m.index.tz_convert("America/New_York")
    ref = ny[ny.index.hour == 15]["close"]
    ref.index = ref.index.tz_localize(None).normalize()
    ref = ref[ref.index < pd.Timestamp("2026-06-10")]
    assert len(closes) >= 205
    common = closes.index.intersection(ref.index)
    assert len(common) >= 200
    assert np.allclose(closes.loc[common], ref.loc[common])  # precio medio = bid + medio spread
    assert closes.index.max() == pd.Timestamp("2026-06-09")  # hoy no entra: la vela no ha cerrado


def test_buy_then_sell_with_emergency_stop(monkeypatch):
    m = hourly_index()
    fake, b = make_broker(m, "2026-06-10 19:56")
    j = Journal()
    dips = ix.IndexDips(b, j, ["SPX500_USD"], exposure_pct=50, stop_pct=10)
    monkeypatch.setattr(ix, "decide", lambda closes, price, in_pos: "vender" if in_pos else "comprar")
    dips.step(b.now())
    req = [r for r in fake.requests if "position" not in r][-1]
    price = fake.symbol_info_tick("US500").ask
    assert req["sl"] == pytest.approx(price * 0.90, rel=1e-4)
    # valor de la posicion = 50 % de 1.000 USD, redondeado al paso de lote (minimo 0,01)
    per_lot = price * b.spec("SPX500_USD").money_per_price_unit
    assert req["volume"] == pytest.approx(max(0.01, np.floor(500 / per_lot / 0.01) * 0.01))
    assert len(b.positions()) == 1
    dips.step(b.now())                                       # mismo dia: no repite
    sent = [r for r in fake.requests if "position" not in r and r["type_filling"] == fake.accept_filling]
    assert len(sent) == 1
    fake.now += pd.Timedelta(days=1)
    dips.step(b.now())                                       # al dia siguiente: rebote -> vende
    assert b.positions() == []
    tr = j.trades("WHERE t_out IS NOT NULL")
    assert len(tr) == 1 and tr["reason"].iloc[0] == "regla" and tr["strategy"].iloc[0] == "caidas_indices"


def test_outside_the_window_or_on_weekends_it_does_nothing(monkeypatch):
    m = hourly_index()
    calls = []
    monkeypatch.setattr(ix, "decide", lambda *a: calls.append(1))
    for now in ("2026-06-10 18:00", "2026-06-13 19:56"):     # 14:00 NY; sabado
        fake, b = make_broker(m, now)
        ix.IndexDips(b, Journal(), ["SPX500_USD"]).step(b.now())
    assert calls == []
