"""El buscador de la ronda 2 tampoco puede mirar el futuro."""
import numpy as np
import pandas as pd
import pytest

from fxbot.screen import Inst, catalog, k, mark_prices
from tests.conftest import random_walk_m1


@pytest.fixture(scope="module")
def table():
    return mark_prices(random_walk_m1(days=420, seed=4))


def test_marks_follow_new_york_clock():
    assert k("17:00") == 0 and k("19:00") == 4 and k("02:00") == 18 and k("16:00") == 46


def test_mark_prices_shape_and_values(table):
    days, P = table
    assert P.shape == (len(days), 48)
    assert np.isfinite(P[5:-5, [4, 18, 28, 46]]).all()
    assert np.all(np.diff(days) > 0)


@pytest.mark.parametrize("hyp", [h for h in catalog()], ids=lambda h: h["id"])
def test_hypotheses_do_not_change_when_future_is_removed(table, hyp):
    days, P = table
    name = "EUR_USD" if hyp["universe"] == "fx" else "SPX500_USD"
    P = P if name == "EUR_USD" else P * 2500.0
    full = hyp["fn"](Inst(name, days, P).finalize())
    cut = len(days) - 40
    part = hyp["fn"](Inst(name, days[:cut].copy(), P[:cut].copy()).finalize())
    limit = days[cut - 15]                      # margen para operaciones de varios dias
    a = full[full["day"] <= limit].reset_index(drop=True)
    b = part[part["day"] <= limit].reset_index(drop=True)
    assert len(a) > 20, "la prueba no genero operaciones"
    pd.testing.assert_frame_equal(a, b)
