"""El bot de practica: mismas operaciones que el simulador, riesgo, noticias, bitacora y revision."""
import numpy as np
import pandas as pd
import pytest

from fxbot.costs import CostModel
from fxbot.events import Bars5, day_levels, find_touches
from fxbot.live import news
from fxbot.live.broker import ClosedTrade, PaperBroker, Position
from fxbot.live.engine import Engine, EngineConfig, clock
from fxbot.live.journal import Journal, contexts
from fxbot.live.review import (context_table, daily_summary, postmortem, run_shadows, scorecard,
                               update_pauses)
from fxbot.live.run import load_config, replay
from fxbot.sim import Market, run_orders
from fxbot.strategies import AsiaMeanReversion, SweepReversal

from .conftest import make_m1, random_walk_m1


def backtest(m1, start):
    mk = Market.from_frame("EUR_USD", m1, CostModel("EUR_USD"))
    b5 = Bars5.from_m1(m1)
    out = []
    for st in (SweepReversal(), AsiaMeanReversion()):
        orders = (st.orders(mk, find_touches(mk, b5, day_levels(mk))) if isinstance(st, SweepReversal)
                  else st.orders(mk, b5))
        tr = run_orders(mk, orders)
        out.append(tr[tr["t_entry"] >= np.datetime64(pd.Timestamp(start))].assign(strategy=st.name))
    return pd.concat(out)


def test_replay_gives_the_same_trades_as_the_simulator(tmp_path):
    m1 = random_walk_m1(days=14, seed=11)
    start = "2018-01-09"
    cfg = EngineConfig(pairs=["EUR_USD"], auto_pause=False)
    j = replay({"EUR_USD": m1}, cfg, tmp_path, start=start)
    live = j.trades("WHERE t_out IS NOT NULL")
    bt = backtest(m1, start)
    assert len(bt) >= 5, "el dato sintetico deberia dar varias operaciones"
    for name in ("barrida_reversion", "reversion_asia"):
        a = live[live.strategy == name].set_index("t_in")
        b = bt[bt.strategy == name].set_index("t_entry")
        assert list(a.index) == list(b.index)
        assert np.allclose(a["r"].to_numpy(dtype=float), b["r"].to_numpy(dtype=float), atol=1e-9)
        assert list(a["reason"]) == list(b["reason"])
    assert list((tmp_path / "resumenes").glob("*.md")), "debe escribir un resumen por dia"


def test_no_duplicate_orders_when_a_minute_is_processed_twice(tmp_path):
    m1 = random_walk_m1(days=14, seed=11)
    broker = PaperBroker({"EUR_USD": m1})
    j = Journal(tmp_path / "b.sqlite")
    eng = Engine(broker, j, EngineConfig(pairs=["EUR_USD"], use_real_spread=False, auto_pause=False))
    broker.seek("2018-01-09")
    while not broker.done() and len(j.trades()) == 0:
        eng.step()
        eng.step()                                   # reinicio o doble llamada en el mismo minuto
        broker.process_bar()
        if not broker.advance():
            break
    assert len(j.trades()) == 1
    assert len(broker.positions()) + len(j.trades("WHERE t_out IS NOT NULL")) == 1


# ------------------------------------------------------------------ dobles de prueba
class StubBroker:
    """Broker minimo para probar decisiones sin datos."""
    def __init__(self, demo=True, equity=1000.0):
        self.demo, self._equity, self.sent = demo, equity, []
    def is_demo(self): return self.demo
    def now(self): return np.datetime64("2018-01-10T08:00", "ns")
    def equity(self): return self._equity
    def spec(self, pair):
        from fxbot.live.broker import SymbolSpec
        return SymbolSpec(pair, 1e-4)
    def bars(self, pair, n): return pd.DataFrame()
    def quote(self, pair): return None
    def positions(self): return []
    def market_order(self, *a): self.sent.append(a)
    def close(self, ticket, reason="time"): return None
    def pop_closed(self): return []


def test_engine_refuses_a_real_account():
    with pytest.raises(RuntimeError, match="demo"):
        Engine(StubBroker(demo=False), Journal(), EngineConfig(pairs=["EUR_USD"]))


def test_position_size_follows_risk_percent():
    eng = Engine(StubBroker(equity=10_000.0), Journal(), EngineConfig(pairs=["EUR_USD"], risk_pct=0.5))
    # 0,5 % de 10.000 = 50; stop a 10 pips = 0,0010 -> 50 / (0,0010 x 100.000) = 0,5 lotes
    assert eng._size("EUR_USD", 0.0010) == pytest.approx(0.50)
    small = Engine(StubBroker(equity=50.0), Journal(), EngineConfig(pairs=["EUR_USD"], risk_pct=0.5))
    assert small._size("EUR_USD", 0.0010) == pytest.approx(0.01)          # lote minimo
    strict = Engine(StubBroker(equity=50.0), Journal(),
                    EngineConfig(pairs=["EUR_USD"], risk_pct=0.5, allow_min_lot=False))
    assert strict._size("EUR_USD", 0.0010) is None


def _closed(j, ticket, r, day, strategy="barrida_reversion", pair="EUR_USD", meta=None, t="2018-01-10 08:00"):
    pos = Position(ticket, pair, 1, 0.1, 1.2000, 1.1990, 1.2020, np.datetime64(t, "ns"), strategy)
    j.open_trade(pos, strategy, risk=0.0010, plan_day=day, plan_s_exit=1380, meta=meta or {"level": "pdh", "s_entry": 900})
    j.close_trade(ClosedTrade(ticket, pair, 1, 0.1, 1.2000, 1.2000 + r * 0.0010, pos.t_in,
                              pos.t_in + np.timedelta64(30, "m"), r * 10.0, "sl" if r < 0 else "tp", strategy))


def test_brakes_only_record_by_default_and_block_when_asked():
    _, day = clock("2018-01-10T08:00")
    for mode, kind in (("registrar", "freno que se habría activado"), ("frenar", "freno activado")):
        j = Journal()
        for k in range(4):
            _closed(j, k + 1, -1.0, day)
        eng = Engine(StubBroker(), j, EngineConfig(pairs=["EUR_USD"], brakes=mode, daily_loss_r=3.0))
        eng._brakes = eng._brake_state(day)
        eng._check_brakes(eng.broker.now(), day)
        ev = j.events()
        assert list(ev["kind"]) == [kind]
        assert "pérdida del día" in ev["detail"].iloc[0]
        eng._check_brakes(eng.broker.now(), day)
        assert len(j.events()) == 1                                    # no repite el aviso


# ------------------------------------------------------------------ noticias
XML = """<?xml version="1.0" encoding="windows-1252"?>
<weeklyevents>
 <event><title>CPI y/y</title><country>CNY</country><date><![CDATA[11-09-2026]]></date>
  <time><![CDATA[1:30am]]></time><impact><![CDATA[Medium]]></impact></event>
 <event><title>Non-Farm Employment Change</title><country>USD</country><date><![CDATA[11-13-2026]]></date>
  <time><![CDATA[1:30pm]]></time><impact><![CDATA[High]]></impact></event>
 <event><title>Bank Holiday</title><country>JPY</country><date><![CDATA[11-11-2026]]></date>
  <time><![CDATA[All Day]]></time><impact><![CDATA[Holiday]]></impact></event>
</weeklyevents>"""


def test_news_calendar_blocks_only_around_high_impact_for_the_pair():
    cal = news.Calendar(news.parse_xml(XML))
    assert len(cal.events) == 2                                         # el dia festivo no tiene hora
    assert cal.events[0].when == np.datetime64("2026-11-09T01:30")
    assert cal.blocking("EUR_USD", "2026-11-13T13:10") is not None
    assert cal.blocking("EUR_USD", "2026-11-13T13:55") is not None
    assert cal.blocking("EUR_USD", "2026-11-13T12:50") is None
    assert cal.blocking("EUR_USD", "2026-11-13T14:10") is None
    assert cal.blocking("EUR_GBP", "2026-11-13T13:30") is None          # no es su moneda
    assert cal.blocking("USD_CNY", "2026-11-09T01:30") is None          # impacto medio no bloquea
    assert not cal.stale("2026-11-12") and cal.stale("2026-11-20")


def test_calendar_file_missing_or_unreachable_never_crashes(tmp_path, monkeypatch):
    assert news.Calendar.from_file(tmp_path / "no_existe.xml").events == []
    monkeypatch.setattr(news, "update", lambda *a, **k: (_ for _ in ()).throw(OSError("sin internet")))
    assert "no se pudo" in news.update_if_old(tmp_path / "cal.xml")


# ------------------------------------------------------------------ revision
def test_postmortem_tells_tight_stop_from_wrong_direction():
    # compra a 1,2000 con stop 1,1990 y objetivo 1,2020; sale por stop en el minuto 5
    base = [1.2000] * 5 + [1.1989]
    for after, expected in (([1.2025] * 5, "stop apretado"), ([1.1975] * 5, "dirección equivocada"),
                            ([1.1992] * 5, "sin dirección")):
        m1 = make_m1("2018-01-10 08:00", base + after)
        _, day = clock("2018-01-10T08:00")
        tr = pd.Series({"side": 1, "entry": 1.2000, "risk": 0.0010, "sl": 1.1990, "tp": 1.2020, "reason": "sl",
                        "t_in": pd.Timestamp("2018-01-10 08:00"), "t_out": pd.Timestamp("2018-01-10 08:05"),
                        "plan_day": day, "plan_s_exit": 1380})
        assert postmortem(tr, m1)["lectura"].startswith(expected)


def test_skipped_signals_get_a_shadow_result():
    m1 = make_m1("2018-01-10 08:00", [1.2000] * 5 + [1.2030] * 5)
    j = Journal()
    ts = np.datetime64("2018-01-10T08:01", "ns")
    j.add_signal(ts, "EUR_USD", "barrida_reversion", 1, "omitida", "noticia de alto impacto: USD NFP",
                 entry=1.2001, sl=1.1990, tp=1.2020, meta={"s_exit": 1380, "level": "pdh", "s_entry": 900})
    _, day = clock(ts)
    run_shadows(j, day, {"EUR_USD": m1})
    r = j.signals()["shadow_r"].iloc[0]
    assert r == pytest.approx(1.9, abs=0.3)                              # habria llegado al objetivo
    assert "les habría ido" in daily_summary(j, day)


def test_losing_context_is_paused_and_comes_back_when_shadow_recovers():
    j = Journal()
    _, day = clock("2018-01-10T08:00")
    rng = np.random.default_rng(1)
    for k in range(40):                                                  # GBP pierde de forma repetida
        _closed(j, 100 + k, -1.0 if rng.random() < 0.9 else 2.0, day, pair="GBP_USD",
                meta={"level": "asia_high", "s_entry": 600}, t=f"2018-01-10 08:{k:02d}")
    for k in range(40):                                                  # EUR va parejo
        _closed(j, 200 + k, -1.0 if k % 3 else 2.0, day, pair="EUR_USD",
                meta={"level": "pdl", "s_entry": 900}, t=f"2018-01-10 09:{k:02d}")
    changes = update_pauses(j, "2018-01-10T21:00", min_n=30, t_pause=-2.0)
    paused = j.paused()
    assert "barrida_reversion | par GBP/USD" in paused
    assert "barrida_reversion | par EUR/USD" not in paused
    assert any("En pausa" in c for c in changes)
    assert bool(context_table(j).set_index("contexto").loc["barrida_reversion | par GBP/USD", "en_pausa"])
    # el motor deja de tomar senales de ese contexto
    assert "barrida_reversion | par GBP/USD" in contexts("barrida_reversion", "GBP_USD", {"s_entry": 600})
    # despues, en la sombra, el contexto se recupera -> se reactiva
    for k in range(30):
        ts = np.datetime64("2018-01-11T08:00", "ns") + np.timedelta64(k, "m")
        j.add_signal(ts, "GBP_USD", "barrida_reversion", 1, "omitida", "contexto en pausa: x", entry=1.3,
                     sl=1.299, tp=1.302, meta={"level": "asia_high", "s_entry": 600})
        j.set_shadow("barrida_reversion", "GBP_USD", ts, 2.0 if k % 2 else -1.0)
    changes = update_pauses(j, "2018-01-11T21:00", min_n=30)
    assert "barrida_reversion | par GBP/USD" not in j.paused()
    assert any("Reactivado" in c for c in changes)


def test_scorecard_needs_300_trades_and_a_real_edge():
    j = Journal()
    _, day = clock("2018-01-10T08:00")
    for k in range(40):
        _closed(j, k + 1, 2.0 if k % 2 else -1.0, day, t=f"2018-01-10 08:{k:02d}")
    sc = scorecard(j)
    assert sc["n"] == 40 and sc["expectancy_r"] == pytest.approx(0.5)
    assert not sc["cumple"]                                              # buen promedio, pero muy pocas


def test_config_file_maps_spanish_keys(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('pares = ["EUR_USD", "GBP_USD"]\nriesgo_por_operacion_pct = 0.25\nfrenos = "registrar"\n'
                 'pausa_automatica = false\ncarpeta = "x"\n', encoding="utf-8")
    cfg, raw = load_config(p)
    assert cfg.pairs == ["EUR_USD", "GBP_USD"] and cfg.risk_pct == 0.25 and cfg.auto_pause is False
    assert raw["carpeta"] == "x"
    p.write_text('pares = ["EUR_USD"]\nfrenos = "apagados"\n', encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(p)
