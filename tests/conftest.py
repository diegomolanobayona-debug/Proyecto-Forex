import numpy as np
import pandas as pd
import pytest

from fxbot.costs import CostModel
from fxbot.sim import Market


def make_m1(start: str, closes: list[float], spread_hl: float = 0.0) -> pd.DataFrame:
    """Velas planas de 1 minuto a partir de una lista de cierres (apertura = cierre previo)."""
    idx = pd.date_range(start, periods=len(closes), freq="1min", tz="UTC")
    c = np.asarray(closes, dtype=float)
    o = np.concatenate(([c[0]], c[:-1]))
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) + spread_hl,
                         "low": np.minimum(o, c) - spread_hl, "close": c, "volume": 1.0}, index=idx)


def random_walk_m1(days: int = 40, seed: int = 3, vol_pips: float = 1.2) -> pd.DataFrame:
    """Caminata aleatoria sin deriva, de lunes a viernes, 24 horas (17:00 NY a 17:00 NY)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2018-01-01 22:00", periods=days * 7 * 1440 // 5, freq="1min", tz="UTC")
    ny = idx.tz_convert("America/New_York")
    wk = ny.weekday.to_numpy()
    hr = ny.hour.to_numpy()
    open_mkt = ~((wk == 5) | ((wk == 4) & (hr >= 17)) | ((wk == 6) & (hr < 17)))
    idx = idx[open_mkt]
    n = len(idx)
    steps = rng.normal(0, vol_pips * 1e-4, size=(n, 4))
    c = 1.2 + np.cumsum(steps.sum(axis=1))
    o = np.concatenate(([1.2], c[:-1]))
    path = o[:, None] + np.cumsum(steps, axis=1)
    hi = np.maximum(o, path.max(axis=1))
    lo = np.minimum(o, path.min(axis=1))
    return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c, "volume": 1.0}, index=idx)


@pytest.fixture
def zero_cost():
    return CostModel("EUR_USD", factor=0.0, slip_entry_pips=0.0, slip_stop_pips=0.0)


@pytest.fixture
def mk_factory():
    def _mk(m1, cost=None):
        return Market.from_frame("EUR_USD", m1, cost or CostModel("EUR_USD"))
    return _mk
