import sqlite3

from fxbot.live.calendario import daily_pnl, render, write
from fxbot.sessions import day_to_date


def _db(path, rows):
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE trades (plan_day INTEGER, pnl_money REAL, r REAL, t_out TEXT)")
    c.executemany("INSERT INTO trades VALUES (?,?,?,?)", rows)
    c.commit(); c.close()


def test_suma_por_dia_y_colores(tmp_path):
    _db(tmp_path / "bitacora.sqlite", [(20773, 5.0, 1.0, "x"), (20773, -2.0, -0.4, "x"),
                                       (20774, -4.8, -1.0, "x"), (20775, 9.0, 2.0, None)])
    d = daily_pnl(tmp_path / "bitacora.sqlite")
    assert list(d["dinero"].round(2)) == [3.0, -4.8]          # la abierta (t_out nulo) no cuenta
    assert list(d["ops"]) == [2, 1] and list(d["ganadas"]) == [1, 0]
    assert d["fecha"].iloc[0] == day_to_date(20773).normalize().tz_localize(None)
    html = render(d)
    assert "td class='pos" in html and "td class='neg" in html
    assert (write(tmp_path)).exists()


def test_bitacora_vacia(tmp_path):
    _db(tmp_path / "bitacora.sqlite", [])
    assert "sin operaciones cerradas" in render(daily_pnl(tmp_path / "bitacora.sqlite"))
