"""Monte Carlo, sensibilidad de parametros y walk-forward."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest

from fxbot.validation import monte_carlo, robustness, sensitivity, walk_forward


def test_montecarlo_separates_winning_from_losing_rules():
    win = np.tile([2.0, -1.0, -1.0, 2.0, -1.0], 200)        # +0,2 R
    lose = np.tile([1.0, -1.0, -1.0, 1.0, -1.0], 200)       # -0,2 R
    a, b = monte_carlo(win, 1.0, 500, 2000), monte_carlo(lose, 1.0, 500, 2000)
    assert a["prob_terminar_perdiendo"] < 0.05 < 0.95 < b["prob_terminar_perdiendo"]
    assert a["caida_p95"] < b["caida_p95"]
    assert b["prob_ruina"] > a["prob_ruina"]
    assert a["racha_perdidas_p95"] >= 3


def test_montecarlo_with_constant_results_is_exact():
    mc = monte_carlo(np.full(50, 1.0), 1.0, 10, 100)
    assert mc["retorno_mediana"] == pytest.approx(1.01 ** 10 - 1)
    assert mc["caida_p95"] == 0 and mc["racha_perdidas_p95"] == 0


@dataclass(frozen=True)
class Toy:
    a: int = 0
    b: int = 0


def test_sensitivity_flags_an_isolated_peak():
    # gana solo en (a=2, b=2): pico aislado, todos sus vecinos pierden
    run = lambda s: np.array([1.0, -0.5] * 20) if (s.a, s.b) == (2, 2) else np.array([-1.0, 0.5] * 20)
    df = sensitivity(run, Toy(), {"a": [1, 2, 3], "b": [1, 2, 3]})
    peak = df[(df.a == 2) & (df.b == 2)].iloc[0]
    assert peak["r_media"] > 0 and peak["vecinos_positivos"] == 0
    assert robustness(df)["positivas"] == pytest.approx(1 / 9)


def test_walk_forward_only_uses_past_data():
    seen = []

    def run(c, lo, hi):
        seen.append((c.a, lo, hi))
        year = int(lo[:4])
        return np.full(40, 1.0 if (c.a == 1) == (year < 2010) else -1.0) + np.linspace(-0.1, 0.1, 40)
    wf = walk_forward(run, [Toy(a=1), Toy(a=2)], years=[2010, 2011], train_years=3)
    assert list(wf["ano"]) == [2010, 2011]
    assert wf.iloc[0]["elegido"].a == 1                      # elegido con 2007-2009
    assert wf.iloc[0]["r_media_prueba"] < 0                  # y en 2010 cambio el regimen
