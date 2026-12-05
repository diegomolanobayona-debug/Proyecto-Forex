"""Carga y almacenamiento de velas de 1 minuto.

Convencion interna (todo el proyecto depende de esto):
  * indice: DatetimeIndex en UTC, marca el INICIO de la vela
  * columnas: open, high, low, close (precio MEDIO entre bid y ask), volume
  * el spread no viene en los datos: lo pone fxbot.costs
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

COLS = ["open", "high", "low", "close", "volume"]


def load_oanda_csv_dir(path: str | Path) -> pd.DataFrame:
    """Lee la carpeta de un par con CSV mensuales (formato FutureSharks/financial-data).

    Cada archivo trae: time,close,high,low,open,volume con hora en UTC y precio medio.
    """
    path = Path(path)
    files = sorted(path.glob("*/*.csv"))
    if not files:
        raise FileNotFoundError(f"No hay CSV en {path}")
    parts = [pd.read_csv(f, usecols=["time", *COLS]) for f in files]
    df = pd.concat(parts, ignore_index=True)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return _clean(df.set_index("time"))


def load_histdata_m1(files: list[str | Path]) -> pd.DataFrame:
    """Lee CSV 'Generic ASCII M1' de histdata.com (hora EST fija, sin horario de verano)."""
    parts = []
    for f in files:
        d = pd.read_csv(f, sep=";", header=None,
                        names=["time", "open", "high", "low", "close", "volume"])
        d["time"] = (pd.to_datetime(d["time"], format="%Y%m%d %H%M%S")
                     + pd.Timedelta(hours=5)).dt.tz_localize("UTC")
        parts.append(d)
    return _clean(pd.concat(parts, ignore_index=True).set_index("time"))


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df[COLS].astype("float64")
    df = df[~df.index.duplicated(keep="last")].sort_index()
    bad = (df["high"] < df["low"]) | (df[["open", "high", "low", "close"]] <= 0).any(axis=1)
    df = df[~bad]
    # una vela valida contiene su apertura y su cierre
    df["high"] = df[["open", "high", "close"]].max(axis=1)
    df["low"] = df[["open", "low", "close"]].min(axis=1)
    df.index.name = "time"
    return df


def save_parquet(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, compression="zstd")


def load_parquet(path: str | Path, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    df = pd.read_parquet(path)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    if start is not None:
        df = df[df.index >= pd.Timestamp(start, tz="UTC")]
    if end is not None:
        df = df[df.index < pd.Timestamp(end, tz="UTC")]
    return df


def resample(m1: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Agrupa velas de 1 minuto. El indice sigue siendo el INICIO de cada vela.

    Una vela de N minutos solo se conoce completa en `inicio + N minutos`.
    """
    rule = f"{minutes}min"
    out = m1.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return out.dropna(subset=["open"])


def quality_report(m1: pd.DataFrame) -> dict:
    gaps = m1.index.to_series().diff().dt.total_seconds().div(60)
    wk = gaps[(gaps > 10) & (gaps < 60 * 40)]
    return {
        "bars": int(len(m1)),
        "start": str(m1.index[0]),
        "end": str(m1.index[-1]),
        "gaps_10min_to_40h": int(len(wk)),
        "max_1min_range": float(np.nanmax(m1["high"].to_numpy() - m1["low"].to_numpy())),
    }


def load_bid_ask_csv(bid_csv: str | Path, ask_csv: str | Path | None = None,
                     default_spread: float = 0.0) -> pd.DataFrame:
    """Lee velas de 1 minuto exportadas como CSV (por ejemplo con dukascopy-node) y devuelve precio medio.

    Columnas esperadas: timestamp (milisegundos UTC o fecha ISO), open, high, low, close y,
    opcional, volume. Si se pasan los dos archivos (bid y ask) el medio es su promedio; si solo
    hay bid, se le suma `default_spread / 2`.
    """
    def read(path):
        d = pd.read_csv(path)
        d.columns = [c.strip().lower() for c in d.columns]
        ts = d["timestamp"]
        if pd.api.types.is_numeric_dtype(ts):
            d["time"] = pd.to_datetime(ts, unit="ms", utc=True)
        else:
            d["time"] = pd.to_datetime(ts, utc=True)
        if "volume" not in d.columns:
            d["volume"] = 0.0
        return d.set_index("time")[COLS].astype("float64")

    bid = read(bid_csv)
    if ask_csv is None:
        mid = bid.copy()
        mid[["open", "high", "low", "close"]] += default_spread / 2.0
    else:
        ask = read(ask_csv)
        idx = bid.index.intersection(ask.index)
        mid = (bid.loc[idx] + ask.loc[idx]) / 2.0
    return _clean(mid)


def append_parquet(new: pd.DataFrame, path: str | Path) -> pd.DataFrame:
    """Une datos nuevos a un Parquet existente (los nuevos mandan donde se crucen)."""
    path = Path(path)
    if path.exists():
        new = _clean(pd.concat([load_parquet(path), new]))
    save_parquet(new, path)
    return new
