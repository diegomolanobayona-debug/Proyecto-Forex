"""Regresion del 17 nov 2026: el resumen diario se caia con operaciones sin lectura (post NULL) y,
como se reintentaba cada minuto, el bot dejaba de operar hasta reiniciarlo."""
import numpy as np
import pandas as pd

from fxbot.live.broker import PaperBroker
from fxbot.live.engine import Engine, EngineConfig
from fxbot.live.journal import Journal
from fxbot.live.review import _js, daily_summary, results

from .conftest import random_walk_m1


def test_campos_json_vacios_o_nan_no_tumban_la_lectura():
    assert _js(None) == {} and _js(float("nan")) == {} and _js("") == {} and _js("no es json") == {}
    assert _js('{"lectura": "x"}') == {"lectura": "x"}


def test_resumen_con_operaciones_sin_lectura(tmp_path):
    m1 = random_walk_m1(days=14, seed=11)
    broker = PaperBroker({"EUR_USD": m1})
    j = Journal(tmp_path / "b.sqlite")
    eng = Engine(broker, j, EngineConfig(pairs=["EUR_USD"], use_real_spread=False, auto_pause=False))
    broker.seek("2018-01-09")
    while not broker.done():
        eng.step()
        broker.process_bar()
        if not broker.advance():
            break
    tr = j.trades("WHERE t_out IS NOT NULL")
    assert len(tr) > 0
    j.db.execute("UPDATE trades SET post=NULL")       # como en la bitacora real
    j.db.commit()
    day = int(j.trades()["plan_day"].iloc[0])
    assert "Resumen" in daily_summary(j, day, 1000.0, [], "")
    assert len(results(j)) == len(tr)


def test_un_resumen_que_falla_no_frena_al_bot(tmp_path):
    m1 = random_walk_m1(days=14, seed=11)
    broker = PaperBroker({"EUR_USD": m1})
    j = Journal(tmp_path / "b.sqlite")
    llamadas = []

    def resumen_roto(day):
        llamadas.append(day)
        raise TypeError("the JSON object must be str, bytes or bytearray, not float")

    eng = Engine(broker, j, EngineConfig(pairs=["EUR_USD"], use_real_spread=False, auto_pause=False),
                 on_day_end=resumen_roto)
    broker.seek("2018-01-09")
    while not broker.done():
        eng.step()
        broker.process_bar()
        if not broker.advance():
            break
    assert len(j.trades()) > 0, "debe seguir operando aunque el resumen falle"
    assert len(llamadas) == len(set(llamadas)), "no debe reintentar el mismo dia cada minuto"
    ev = pd.read_sql("SELECT kind FROM events", j.db)
    assert (ev["kind"] == "error en el resumen diario").sum() == len(llamadas)
