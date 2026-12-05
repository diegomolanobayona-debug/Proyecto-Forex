"""Regresion del 4 dic 2026: a las 17:00 NY MetaTrader no respondia (account_info() devolvio None) y el
resumen diario se cayo con AttributeError("'NoneType' object has no attribute 'equity'"). No quedo
resumen de ese dia."""
import pandas as pd
import pytest

from fxbot.live.engine import EngineConfig, clock
from fxbot.live.journal import Journal
from fxbot.live.mt5 import MT5Broker
from fxbot.live.run import DayEnd
from fxbot.sessions import day_to_date

from .conftest import random_walk_m1
from .fake_mt5 import FakeMT5

NOW = "2018-01-10 08:00"


class FakeMT5Desconectado(FakeMT5):
    """Como el terminal real cuando se cierra o pierde la sesion: la cuenta viene vacia."""
    conectado = True

    def account_info(self):
        return super().account_info() if self.conectado else None

    def last_error(self):
        return (1, "ok") if self.conectado else (-10004, "No IPC connection")


@pytest.fixture()
def broker_y_fake():
    fake = FakeMT5Desconectado(random_walk_m1(days=14, seed=11), NOW)
    broker = MT5Broker(mt5=fake, clock=fake.clock)
    broker.connect()
    broker.detect_offset("EUR_USD")
    return broker, fake


def test_equity_sin_cuenta_da_un_error_claro(broker_y_fake):
    broker, fake = broker_y_fake
    assert broker.equity() == 1000.0
    fake.conectado = False
    with pytest.raises(ConnectionError, match="MetaTrader 5 no responde"):
        broker.equity()


def test_sin_conexion_no_se_confunde_con_cuenta_real(broker_y_fake):
    """P3: antes is_demo() daba False sin conexion y la orden fallaba con "la cuenta dejo de ser demo",
    que es el error que tumba el bot. Sin conexion debe ser un error de conexion (el bot sigue y reintenta)."""
    from fxbot.live.mt5 import NotDemoError
    broker, fake = broker_y_fake
    assert broker.is_demo() is True
    fake.conectado = False
    with pytest.raises(ConnectionError):
        broker.is_demo()
    with pytest.raises(ConnectionError) as exc:
        broker.market_order("EUR_USD", 1, 0.01, 1.0, 2.0, "prueba")
    assert not isinstance(exc.value, NotDemoError)
    fake.trade_mode = fake.trade_mode + 1                     # cuenta real de verdad: sigue siendo NotDemoError
    fake.conectado = True
    with pytest.raises(NotDemoError):
        broker.market_order("EUR_USD", 1, 0.01, 1.0, 2.0, "prueba")


def test_el_resumen_sale_aunque_metatrader_no_responda(broker_y_fake, tmp_path):
    broker, fake = broker_y_fake
    j = Journal(tmp_path / "b.sqlite")
    cfg = EngineConfig(pairs=["EUR_USD"], auto_pause=False)
    fin_de_dia = DayEnd(broker, j, cfg, tmp_path)
    fake.conectado = False
    _, day = clock(broker.now())
    fin_de_dia(day)                                   # antes: AttributeError
    archivo = tmp_path / "resumenes" / f"{day_to_date(day).date()}.md"
    assert archivo.exists() and "Resumen" in archivo.read_text(encoding="utf-8")
    ev = pd.read_sql("SELECT kind, detail FROM events", j.db)
    assert (ev["kind"] == "aviso").sum() == 1 and "MetaTrader 5 no responde" in ev["detail"].iloc[0]
    assert pd.read_sql("SELECT * FROM equity", j.db).empty, "sin cuenta no se anota un capital inventado"
