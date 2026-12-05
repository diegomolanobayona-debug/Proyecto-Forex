"""Conector de MetaTrader 5, probado con un doble (la libreria real solo existe en Windows)."""
import numpy as np
import pandas as pd
import pytest

from fxbot.live import news
from fxbot.live.journal import Journal
from fxbot.live.mt5 import MAGIC, NY_PLUS_7, MT5Broker, NotDemoError, server_to_utc
from fxbot.live.run import live

from .conftest import random_walk_m1
from .fake_mt5 import FakeMT5

NOW = "2018-01-10 08:00"


@pytest.fixture(scope="module")
def m1():
    return random_walk_m1(days=14, seed=11)


def make(m1, **kw):
    fake = FakeMT5(m1, NOW, **kw)
    broker = MT5Broker(mt5=fake, clock=fake.clock)
    return fake, broker


def test_refuses_to_connect_to_a_real_account(m1):
    fake, broker = make(m1, trade_mode=FakeMT5.ACCOUNT_TRADE_MODE_REAL)
    with pytest.raises(NotDemoError):
        broker.connect()


def test_server_time_is_detected_and_bars_come_out_in_utc_mid_prices(m1):
    fake, broker = make(m1)                        # servidor en UTC+2 = Nueva York + 7 en enero
    broker.connect()
    assert not broker.fresh("EUR_USD")             # todavia no se conoce el horario del servidor
    assert broker.detect_offset("EUR_USD") == NY_PLUS_7
    assert broker.fresh("EUR_USD")                 # ya existe la vela de este minuto
    bars = broker.bars("EUR_USD", 500)
    ref = m1[m1.index <= pd.Timestamp(NOW, tz="UTC")].iloc[-500:]
    assert bars.index.equals(ref.index)
    assert np.allclose(bars["open"], ref["open"])                       # de bid a precio medio
    assert np.allclose(bars["high"].iloc[:-1], ref["high"].iloc[:-1])
    last = bars.iloc[-1]
    assert last["high"] == last["low"] == last["close"] == last["open"]   # vela en formacion: solo apertura


def test_other_server_offsets_and_summer_time():
    fake, broker = make(random_walk_m1(days=14, seed=11), server_hours=0.0)
    broker.connect()
    assert broker.detect_offset("EUR_USD") == 0.0
    # con la regla NY+7, medianoche del servidor es 17:00 de Nueva York en invierno y en verano
    for day, utc in (("2018-01-10", "2018-01-09 22:00"), ("2018-07-10", "2018-07-09 21:00")):
        epoch = int(pd.Timestamp(day).timestamp())
        assert server_to_utc([epoch], NY_PLUS_7)[0] == pd.Timestamp(utc, tz="UTC")


def test_offset_unknown_while_market_is_closed(m1):
    fake, broker = make(m1)
    broker.connect()
    fake.now += pd.Timedelta(hours=7, minutes=13)      # el ultimo precio ya es viejo
    stale = fake.symbol_info_tick("EURUSD")
    fake.symbol_info_tick = lambda name: type(stale)(bid=stale.bid, ask=stale.ask, time=stale.time - 26_000)
    assert broker.detect_offset("EUR_USD") is None
    assert len(broker.bars("EUR_USD", 100)) == 0


def test_order_carries_stop_target_and_magic_and_retries_filling_mode(m1):
    fake, broker = make(m1, accept_filling=FakeMT5.ORDER_FILLING_IOC)
    broker.connect(); broker.detect_offset("EUR_USD")
    q = broker.quote("EUR_USD")
    pos = broker.market_order("EUR_USD", +1, 0.03, q.ask - 0.0010, q.ask + 0.0020, "barrida_reversion")
    assert pos is not None and pos.side == 1 and pos.volume == 0.03 and pos.tag == "barrida_reversion"
    assert [r["type_filling"] for r in fake.requests] == [FakeMT5.ORDER_FILLING_FOK, FakeMT5.ORDER_FILLING_IOC]
    req = fake.requests[-1]
    assert req["action"] == FakeMT5.TRADE_ACTION_DEAL and req["magic"] == MAGIC
    assert req["sl"] == pytest.approx(q.ask - 0.0010, abs=1e-5) and req["tp"] == pytest.approx(q.ask + 0.0020, abs=1e-5)
    assert pos.t_in == np.datetime64(pd.Timestamp(NOW), "ns")           # hora de entrada en UTC
    assert [p.ticket for p in broker.positions()] == [pos.ticket]


def test_position_without_stop_is_closed_at_once(m1):
    fake, broker = make(m1, drop_sl=True)
    broker.connect(); broker.detect_offset("EUR_USD")
    q = broker.quote("EUR_USD")
    assert broker.market_order("EUR_USD", -1, 0.01, q.bid + 0.0010, q.bid - 0.0020, "reversion_asia") is None
    assert broker.positions() == [] and "sin stop" in broker.last_reject


def test_no_order_is_sent_if_the_account_stops_being_demo(m1):
    fake, broker = make(m1)
    broker.connect(); broker.detect_offset("EUR_USD")
    fake.trade_mode = FakeMT5.ACCOUNT_TRADE_MODE_REAL
    with pytest.raises(NotDemoError):
        broker.market_order("EUR_USD", +1, 0.01, 1.0, 2.0, "x")
    assert fake.requests == []


def test_stop_hit_on_the_server_is_picked_up_with_reason_and_money(m1):
    fake, broker = make(m1)
    broker.connect(); broker.detect_offset("EUR_USD")
    q = broker.quote("EUR_USD")
    pos = broker.market_order("EUR_USD", +1, 0.10, q.ask - 0.0010, q.ask + 0.0020, "barrida_reversion")
    assert broker.pop_closed() == []
    fake.tick_minutes(7)
    fake.server_hits_stop(pos.ticket)
    closed = broker.pop_closed()
    assert len(closed) == 1 and closed[0].reason == "sl" and closed[0].ticket == pos.ticket
    assert closed[0].exit == pytest.approx(pos.sl)
    assert closed[0].pnl_money == pytest.approx(-0.0010 * 100_000 * 0.10 - 0.14, abs=0.02)   # perdida + comisiones
    assert closed[0].t_out == np.datetime64(pd.Timestamp(NOW) + pd.Timedelta(minutes=7), "ns")
    assert broker.pop_closed() == []


def test_time_exit_and_restart_adoption(m1):
    fake, broker = make(m1)
    broker.connect(); broker.detect_offset("EUR_USD")
    q = broker.quote("EUR_USD")
    pos = broker.market_order("EUR_USD", -1, 0.02, q.bid + 0.0010, q.bid - 0.0020, "reversion_asia")
    again = MT5Broker(mt5=fake, clock=fake.clock)        # el bot se reinicia
    again.connect(); again.detect_offset("EUR_USD")
    again.adopt([pos.ticket])
    tr = again.close(pos.ticket, "time")
    assert tr is not None and tr.reason == "time" and again.positions() == []


def test_live_loop_runs_against_the_fake_terminal(m1, tmp_path, monkeypatch):
    monkeypatch.setattr(news, "update_if_old", lambda *a, **k: "vigente")
    cfg = tmp_path / "config.toml"
    work = (tmp_path / "practica").as_posix()
    cfg.write_text(f'pares = ["EUR_USD"]\ncarpeta = "{work}"\n', encoding="utf-8")
    fake = FakeMT5(m1, "2018-01-10 02:00")
    import fxbot.live.mt5 as mod
    orig = mod.MT5Broker.__init__
    monkeypatch.setattr(mod.MT5Broker, "__init__",
                        lambda self, mt5=None, **kw: orig(self, mt5=mt5, clock=mt5.clock, **kw))
    real_step = __import__("fxbot.live.engine", fromlist=["Engine"]).Engine.step

    def step_and_advance(self):
        real_step(self)
        fake.tick_minutes(1)
    monkeypatch.setattr("fxbot.live.engine.Engine.step", step_and_advance)
    live(str(cfg), mt5=fake, max_minutes=240)
    j = Journal(tmp_path / "practica" / "bitacora.sqlite")
    assert list(j.events()["kind"])[0] == "arranque"
    arranque = j.events()["detail"].iloc[0]
    assert "'cuenta':" not in arranque and "123" not in arranque, "la bitacora no guarda el numero de cuenta"
    assert "error" not in set(j.events()["kind"])
    sg = j.signals()
    assert (sg["decision"] == "tomada").sum() >= 1         # vio senales y opero en esas cuatro horas
    opens = [r for r in fake.requests if "position" not in r and r["type_filling"] == fake.accept_filling]
    assert opens and all(r["sl"] and r["tp"] and r["magic"] == MAGIC for r in opens)
    assert len(j.trades()) == len(opens)
    live(str(cfg), check_only=True, mt5=fake)             # la revision de conexion tampoco falla
