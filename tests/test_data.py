import numpy as np
import pandas as pd

from fxbot.data import append_parquet, load_bid_ask_csv, load_parquet, resample, save_parquet


def _csv(tmp_path, name, base):
    ts = pd.date_range("2024-01-02 08:00", periods=5, freq="1min", tz="UTC")
    ms = (ts - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)
    d = pd.DataFrame({"timestamp": ms, "open": base, "high": base + 0.0002,
                      "low": base - 0.0002, "close": base + 0.0001, "volume": 1.5})
    p = tmp_path / name
    d.to_csv(p, index=False)
    return p


def test_bid_ask_csv_gives_mid(tmp_path):
    bid = _csv(tmp_path, "bid.csv", 1.1000)
    ask = _csv(tmp_path, "ask.csv", 1.1001)
    mid = load_bid_ask_csv(bid, ask)
    assert len(mid) == 5
    assert str(mid.index.tz) == "UTC"
    assert np.isclose(mid["open"].iloc[0], 1.10005)


def test_append_keeps_order_and_dedupes(tmp_path):
    bid = _csv(tmp_path, "bid.csv", 1.1000)
    df = load_bid_ask_csv(bid, default_spread=0.0001)
    path = tmp_path / "x.parquet"
    save_parquet(df, path)
    out = append_parquet(df, path)
    assert len(out) == 5 and out.index.is_monotonic_increasing
    assert len(load_parquet(path, start="2024-01-02 08:02")) == 3


def test_resample_labels_bar_start(tmp_path):
    ts = pd.date_range("2024-01-02 08:00", periods=10, freq="1min", tz="UTC")
    m1 = pd.DataFrame({"open": np.arange(10.0), "high": np.arange(10.0) + 0.5, "low": np.arange(10.0) - 0.5,
                       "close": np.arange(10.0) + 0.2, "volume": 1.0}, index=ts)
    m5 = resample(m1, 5)
    assert list(m5.index.minute) == [0, 5]
    assert m5["open"].iloc[1] == 5.0 and m5["close"].iloc[1] == 9.2 and m5["high"].iloc[0] == 4.5
