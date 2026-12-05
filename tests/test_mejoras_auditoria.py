"""Mejoras de la auditoria del 5 dic 2026: reconexion y alertas (P1), resumenes pendientes (P2),
compra de caidas con reintentos y aviso (P4), lote minimo que no cabe (P5) y pruebas de recorte (P8)."""
import numpy as np
import pandas as pd
import pytest

from fxbot import daily
from fxbot.live import indices as ix
from fxbot.live import news
from fxbot.live.journal import Journal
from fxbot.live.mt5 import MT5Broker
from fxbot.live.run import live, pending_days

from .fake_mt5 import FakeMT5
from .test_indices import daily_walk, hourly_index


# ------------------------------------------------------------------ P8: sin mirar el futuro
def _walk(n=1500, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2012-01-02", periods=n)
    return pd.Series(3000 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, n))), index=idx)


RULES = {
    "tsmom_combo": daily.tsmom_combo, "sma_cross": daily.sma_cross, "donchian": daily.donchian,
    "rsi2_pullback": daily.rsi2_pullback, "reversal5": daily.reversal5, "turn_of_month": daily.turn_of_month,
    "same_month": daily.same_month,
}


@pytest.mark.parametrize("name", list(RULES))
def test_las_reglas_diarias_no_miran_el_futuro(name):
    """La senal del dia k no cambia si se borran los precios posteriores a k (se dejan planos). Se
    conserva el calendario, que en la vida real se sabe de antemano (turn_of_month y same_month lo usan)."""
    P = _walk()
    f = RULES[name]
    full = f(P)
    for k in range(260, len(P) - 1, 23):
        plano = P.copy()
        plano.iloc[k + 1:] = P.iloc[k]
        a, b = full.iloc[k], f(plano).iloc[k]
        assert (pd.isna(a) and pd.isna(b)) or a == pytest.approx(b), f"{name} cambia en {P.index[k].date()}"


def test_indices_decide_no_usa_cierres_futuros():
    P = daily_walk(n=700, seed=4).to_numpy()
    otra = P.copy()
    corte = 450
    otra[corte + 1:] = otra[corte + 1:] * np.random.default_rng(1).uniform(0.7, 1.3, len(P) - corte - 1)
    for pos in (False, True):
        a = [ix.decide(P[:i], P[i], pos) for i in range(210, corte + 1)]
        b = [ix.decide(otra[:i], otra[i], pos) for i in range(210, corte + 1)]
        assert a == b


# ------------------------------------------------------------------ P4 y P5: compra de caidas
class FakeIndice(FakeMT5):
    """US500 con valor de contrato realista: 1 USD por punto y por lote."""
    min_lot = 0.01
    rechazar = 0

    def symbol_info(self, name):
        info = super().symbol_info(name)
        if info is not None:
            info.trade_tick_value, info.trade_tick_size, info.volume_min = 0.01, 0.01, self.min_lot
        return info

    def order_send(self, req):
        if self.rechazar > 0 and "position" not in req:
            self.rechazar -= 1
            from types import SimpleNamespace as NS
            return NS(retcode=10017, comment="Trade disabled", order=0)
        return super().order_send(req)


def _broker(now, **kw):
    fake = FakeIndice(hourly_index(), now, symbol="US500", server_hours=2.0, spread_points=50)
    for k, v in kw.items():
        setattr(fake, k, v)
    b = MT5Broker(mt5=fake, clock=fake.clock)
    b.connect()
    b.detect_offset("SPX500_USD")
    return fake, b


def test_rechazo_se_reintenta_y_en_el_ultimo_minuto_avisa(monkeypatch):
    monkeypatch.setattr(ix, "decide", lambda closes, price, in_pos: "comprar")
    fake, b = _broker("2026-06-10 19:55", rechazar=99)                   # 15:55 NY
    j, alertas = Journal(), []
    dips = ix.IndexDips(b, j, ["SPX500_USD"], notify=lambda t, x: alertas.append((t, x)))
    for _ in range(5):                                                   # 15:55 a 15:59
        dips.step(b.now())
        fake.tick_minutes(1)
    sg = j.signals()
    assert len(sg) == 1 and sg["decision"].iloc[0] == "rechazada" and "10017" in sg["reason"].iloc[0]
    assert len(alertas) == 1 and "rechazada" in alertas[0][0]
    ev = j.events()
    assert (ev["kind"] == "aviso").sum() == 4                            # cuatro reintentos anotados


def test_rechazo_pasajero_compra_al_minuto_siguiente(monkeypatch):
    monkeypatch.setattr(ix, "decide", lambda closes, price, in_pos: "comprar")
    fake, b = _broker("2026-06-10 19:55", rechazar=1)
    j = Journal()
    dips = ix.IndexDips(b, j, ["SPX500_USD"])
    dips.step(b.now())
    assert j.signals().empty and len(b.positions()) == 0
    fake.tick_minutes(1)
    dips.step(b.now())
    sg = j.signals()
    assert list(sg["decision"]) == ["tomada"] and len(b.positions()) == 1


def test_un_error_no_pierde_la_senal(monkeypatch):
    calls = []

    def falla_una_vez(closes, price, in_pos):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("se cayo algo")
        return None
    monkeypatch.setattr(ix, "decide", falla_una_vez)
    fake, b = _broker("2026-06-10 19:55")
    j = Journal()
    dips = ix.IndexDips(b, j, ["SPX500_USD"])
    dips.step(b.now())
    fake.tick_minutes(1)
    dips.step(b.now())
    assert len(calls) == 2 and list(j.signals()["decision"]) == ["sin señal"]


def test_lote_minimo_que_no_cabe_se_omite_y_avisa(monkeypatch):
    monkeypatch.setattr(ix, "decide", lambda closes, price, in_pos: "comprar")
    fake, b = _broker("2026-06-10 19:55", min_lot=0.1)                   # 0,1 lote ~ 600 USD > 50 % de 1.000
    j, alertas = Journal(), []
    ix.IndexDips(b, j, ["SPX500_USD"], exposure_pct=50, notify=lambda t, x: alertas.append(t)).step(b.now())
    sg = j.signals()
    assert list(sg["decision"]) == ["omitida"] and "lote minimo" in sg["reason"].iloc[0]
    assert b.positions() == [] and alertas == ["fxbot: compra de caidas omitida"]


def test_lote_que_cabe_respeta_la_exposicion(monkeypatch):
    monkeypatch.setattr(ix, "decide", lambda closes, price, in_pos: "comprar")
    fake, b = _broker("2026-06-10 19:55")
    ix.IndexDips(b, Journal(), ["SPX500_USD"], exposure_pct=50).step(b.now())
    req = [r for r in fake.requests if "position" not in r][-1]
    assert req["volume"] * fake.symbol_info_tick("US500").ask <= 500 + 1e-6


# ------------------------------------------------------------------ P2: resumenes pendientes
def test_dias_sin_resumen(tmp_path):
    from fxbot.sessions import day_to_date
    folder = tmp_path / "resumenes"
    folder.mkdir()
    hoy = int((pd.Timestamp("2026-12-07") - pd.Timestamp("1970-01-01")).days)   # lunes
    assert pending_days(tmp_path, hoy) == []                             # sin resumenes: no inventa nada
    for f in ("2026-12-01", "2026-12-02", "2026-12-03"):
        (folder / f"{f}.md").write_text("x", encoding="utf-8")
    faltan = [str(day_to_date(d).date()) for d in pending_days(tmp_path, hoy)]
    assert faltan == ["2026-12-04"]                                      # el viernes; sabado y domingo no


# ------------------------------------------------------------------ P1: reconexion y alertas
class FakeQueSeCae(FakeMT5):
    """Se desconecta en un minuto dado y vuelve al reiniciar la conexion despues de otro."""
    caida_en = None
    vuelve_en = None
    inits = 0

    def _caido(self):
        return self.caida_en is not None and self.caida_en <= self.now < self.vuelve_en

    def account_info(self):
        return None if self._caido() else super().account_info()

    def initialize(self, *a, **k):
        self.inits += 1
        return not self._caido()


def test_el_bot_avisa_reconecta_y_recupera(tmp_path, monkeypatch):
    from .conftest import random_walk_m1
    m1 = random_walk_m1(days=14, seed=11)
    monkeypatch.setattr(news, "update_if_old", lambda *a, **k: "vigente")
    alertas = []
    import fxbot.live.run as run_mod
    monkeypatch.setattr(run_mod, "notifier", lambda raw: (lambda t, x: alertas.append(t)))
    cfg = tmp_path / "config.toml"
    work = tmp_path / "practica"
    cfg.write_text(f'pares = ["EUR_USD"]\ncarpeta = "{work.as_posix()}"\n', encoding="utf-8")
    fake = FakeQueSeCae(m1, "2018-01-10 02:00")
    fake.caida_en, fake.vuelve_en = pd.Timestamp("2018-01-10 02:30", tz="UTC"), pd.Timestamp("2018-01-10 03:10", tz="UTC")
    import fxbot.live.mt5 as mod
    orig = mod.MT5Broker.__init__
    monkeypatch.setattr(mod.MT5Broker, "__init__",
                        lambda self, mt5=None, **kw: orig(self, mt5=mt5, clock=mt5.clock, **kw))
    monkeypatch.setattr(run_mod, "keep_awake", lambda *a, **k: False)
    orig_write = run_mod.Path.write_text
    vueltas = {"n": 0}

    def latido(self, *a, **k):                    # cada vuelta escribe el latido: ahi avanza el reloj de prueba
        r = orig_write(self, *a, **k)
        if self.name == "latido.txt":
            if vueltas["n"]:
                fake.tick_minutes(1)
            vueltas["n"] += 1
        return r
    monkeypatch.setattr(run_mod.Path, "write_text", latido)
    live(str(cfg), mt5=fake, max_minutes=120)
    j = Journal(work / "bitacora.sqlite")
    kinds = list(j.events()["kind"])
    assert kinds.count("desconectado") == 1 and kinds.count("reconectado") == 1
    assert alertas == ["fxbot: MetaTrader desconectado", "fxbot: MetaTrader reconectado"]
    assert 2 < fake.inits < 12                                           # reintentos espaciados, no cada minuto
    assert (work / "latido.txt").exists()
    assert "error" not in kinds
