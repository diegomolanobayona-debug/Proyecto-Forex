"""Arbitraje estadistico por pares (idea del video 5).

Dos activos que se mueven juntos (euro y libra, S&P y Nasdaq, maiz y trigo...) a veces se
separan. La apuesta es que la distancia entre ellos vuelve a lo normal, sin importar si el
mercado sube o baja: se compra el que quedo barato y se vende el que quedo caro.

Reglas (velas de 1 hora, todo calculado solo con datos pasados):
  * Relacion entre los dos: regresion de log(A) sobre log(B) en las ultimas L horas -> beta.
  * Distancia (spread) = log(A) - beta * log(B). Se mide en desviaciones (z) respecto a su
    promedio de las ultimas L horas.
  * Tiempo de reversion (del paper de Yeo y Papanicolaou): se ajusta un AR(1) al spread y se
    calcula su vida media. Solo se opera si el spread vuelve rapido (vida media corta) y si de
    verdad tiende a volver (coeficiente negativo).
  * Entrada: cuando |z| pasa de `entry`, en la apertura de la vela siguiente.
  * Salida: z vuelve a `exit_z`, o |z| pasa de `stop_z`, o se cumple `hold_mult` veces la vida
    media, o llega el viernes 15:00 NY (nada abierto el fin de semana).
  * Resultado en puntos basicos (pb) del valor total de las dos patas, despues de costos:
    spread y deslizamiento de las dos patas, y financiacion por cada noche.

    python -m fxbot.pairs --data /ruta/fxdata --out resultados/pares.json
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .data import load_parquet

# Costo de ida y vuelta (spread + 2 deslizamientos) en pb del valor, por instrumento.
# FX, oro e indices salen del modelo del laboratorio en horario de Londres/NY.
# Materias primas y bonos son SUPUESTOS de spreads tipicos de CFD minorista: hay que medirlos.
ROUND_TRIP_BPS = {
    "EUR_USD": 1.0, "GBP_USD": 1.2, "AUD_USD": 2.0, "USD_CAD": 1.7, "EUR_JPY": 1.5, "AUD_JPY": 2.6,
    "SPX500_USD": 1.5, "NAS100_USD": 1.5, "XAU_USD": 2.0,
    "CORN_USD": 40.0, "WHEAT_USD": 35.0, "SOYBN_USD": 25.0, "NATGAS_USD": 30.0, "WTICO_USD": 6.0,
    "USB02Y_USD": 2.5, "USB10Y_USD": 3.0, "DE10YB_EUR": 2.5, "UK10YB_GBP": 3.5,
}
FINANCING_PCT_YEAR = 3.0          # costo por noche por pata (supuesto conservador, % anual)

PAIRS = [
    ("EUR_USD", "GBP_USD"), ("AUD_USD", "USD_CAD"), ("EUR_JPY", "AUD_JPY"),
    ("SPX500_USD", "NAS100_USD"),
    ("CORN_USD", "WHEAT_USD"), ("CORN_USD", "SOYBN_USD"), ("WHEAT_USD", "SOYBN_USD"),
    ("USB02Y_USD", "USB10Y_USD"), ("USB10Y_USD", "DE10YB_EUR"), ("DE10YB_EUR", "UK10YB_GBP"),
]
INVERT = {"USD_CAD"}               # se usa 1/USD_CAD para que suba con el dolar canadiense


@dataclass(frozen=True)
class PairRule:
    lookback: int = 240            # horas para beta, promedio y desviacion
    entry: float = 2.0
    exit_z: float = 0.0
    stop_z: float = 4.0
    hl_min: float = 2.0            # vida media minima y maxima (horas)
    hl_max_frac: float = 0.25      # vida media maxima = esta fraccion del lookback
    hold_mult: float = 3.0


def hourly(m1: pd.DataFrame) -> pd.DataFrame:
    return m1.resample("60min", label="left", closed="left").agg(
        {"open": "first", "close": "last"}).dropna()


def align(a: pd.DataFrame, b: pd.DataFrame, inv_b: bool = False, inv_a: bool = False) -> pd.DataFrame:
    df = hourly(a).join(hourly(b), how="inner", lsuffix="_a", rsuffix="_b")
    for side, inv in (("a", inv_a), ("b", inv_b)):
        if inv:
            df[f"open_{side}"], df[f"close_{side}"] = 1.0 / df[f"open_{side}"], 1.0 / df[f"close_{side}"]
    return df


def signals(df: pd.DataFrame, L: int) -> pd.DataFrame:
    """z, beta y vida media en cada hora, usando solo las L horas hasta esa hora."""
    a, b = np.log(df["close_a"]), np.log(df["close_b"])
    roll = lambda x: x.rolling(L, min_periods=L)                      # noqa: E731
    ma, mb = roll(a).mean(), roll(b).mean()
    va, vb, cab = roll(a).var(), roll(b).var(), roll(a).cov(b)
    beta = cab / vb
    resid_var = (va - beta * cab).clip(lower=1e-14)
    z = (a - ma - beta * (b - mb)) / np.sqrt(resid_var)
    A, B, dA, dB = a.shift(1), b.shift(1), a.diff(), b.diff()
    num = roll(A).cov(dA) - beta * roll(A).cov(dB) - beta * roll(B).cov(dA) + beta ** 2 * roll(B).cov(dB)
    den = roll(A).var() - 2 * beta * roll(A).cov(B) + beta ** 2 * roll(B).var()
    phi = num / den
    with np.errstate(invalid="ignore", divide="ignore"):
        hl = np.where((phi < 0) & (phi > -1), -np.log(2) / np.log1p(phi), np.inf)
    return pd.DataFrame({"z": z, "beta": beta, "hl": hl}, index=df.index)


def backtest(df: pd.DataFrame, sig: pd.DataFrame, rule: PairRule, cost_a: float, cost_b: float,
             cost_factor: float = 1.0) -> pd.DataFrame:
    """Lista de operaciones. Entradas y salidas en la apertura de la vela siguiente a la senal."""
    ny = df.index.tz_convert("America/New_York")
    friday_late = np.asarray((ny.dayofweek == 4) & (ny.hour >= 15))
    oa, ob = np.log(df["open_a"].to_numpy()), np.log(df["open_b"].to_numpy())
    ca, cb = np.log(df["close_a"].to_numpy()), np.log(df["close_b"].to_numpy())
    z, beta, hl = sig["z"].to_numpy(), sig["beta"].to_numpy(), sig["hl"].to_numpy()
    t = df.index
    n = len(df)
    hl_max = rule.hl_max_frac * rule.lookback
    rows = []
    i = rule.lookback
    pos = 0
    while i < n - 1:
        if pos == 0:
            ok = np.isfinite(z[i]) and np.isfinite(beta[i]) and rule.hl_min <= hl[i] <= hl_max
            if ok and abs(z[i]) >= rule.entry and not friday_late[i] and abs(z[i]) < rule.stop_z:
                pos = -1 if z[i] > 0 else 1                     # z alto: A cara -> vender A, comprar B
                j0, b0, h0 = i + 1, beta[i], hl[i]
                max_hold = max(2, int(np.ceil(rule.hold_mult * h0)))
            i += 1
            continue
        # posicion abierta: revisar al cierre de la vela i
        why = None
        if friday_late[i]:
            why = "viernes"
        elif (pos == -1 and z[i] <= rule.exit_z) or (pos == 1 and z[i] >= -rule.exit_z):
            why = "objetivo"
        elif abs(z[i]) >= rule.stop_z:
            why = "stop"
        elif i - j0 + 1 >= max_hold:
            why = "tiempo"
        if why is None:
            i += 1
            continue
        if why == "viernes":                                    # salida programada al cierre de la vela
            xa, xb, k = ca[i], cb[i], i
        else:
            xa, xb, k = oa[i + 1], ob[i + 1], i + 1
        gross_w = 1.0 + abs(b0)
        move = pos * ((xa - oa[j0]) - b0 * (xb - ob[j0])) / gross_w * 1e4
        nights = max(0, (t[k].normalize() - t[j0].normalize()).days)
        cost = cost_factor * (cost_a + abs(b0) * cost_b) / gross_w
        fin = FINANCING_PCT_YEAR / 365 * 1e2 * nights               # pb por noche, ambas patas
        rows.append({"t_entry": t[j0], "t_exit": t[k], "side": pos, "beta": b0, "hl": h0,
                     "horas": k - j0, "noches": nights, "bruto_pb": move, "costo_pb": cost + fin,
                     "neto_pb": move - cost - fin, "salida": why})
        pos = 0
        i = k + 1 if why != "viernes" else i + 1
    return pd.DataFrame(rows)


def stats(x: np.ndarray) -> dict:
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return {"n": int(len(x)), "media_pb": float("nan"), "t": float("nan")}
    sd = x.std(ddof=1)
    return {"n": int(len(x)), "media_pb": float(x.mean()), "t": float(x.mean() / (sd / np.sqrt(len(x)))) if sd > 0 else 0.0,
            "acierto": float((x > 0).mean())}


GRID = {"lookback": [120, 240, 480], "entry": [1.5, 2.0, 2.5]}


def run(data_dir: Path, discovery_end: str = "2014-01-01", end: str | None = None) -> dict:
    out = {"protocolo": "descubrimiento hasta 2013; pasa con t neto >= 3 y mayoria de vecinos positivos; "
                        "2014-2020 solo se abre para las que pasan",
           "costos_supuestos_pb": ROUND_TRIP_BPS, "financiacion_pct_anual_por_pata": FINANCING_PCT_YEAR,
           "pares": {}}
    variants = 0
    for a_name, b_name in PAIRS:
        pa, pb_ = data_dir / f"{a_name}_M1.parquet", data_dir / f"{b_name}_M1.parquet"
        if not pa.exists() or not pb_.exists():
            out["pares"][f"{a_name}~{b_name}"] = {"error": "faltan datos"}
            continue
        df = align(load_parquet(pa, None, end), load_parquet(pb_, None, end),
                   inv_b=b_name in INVERT, inv_a=a_name in INVERT)
        disc = df[df.index < pd.Timestamp(discovery_end, tz="UTC")]
        rows = []
        for L in GRID["lookback"]:
            sig = signals(disc, L)
            for e in GRID["entry"]:
                rule = PairRule(lookback=L, entry=e)
                tr = backtest(disc, sig, rule, ROUND_TRIP_BPS[a_name], ROUND_TRIP_BPS[b_name])
                variants += 1
                rows.append({"lookback": L, "entry": e, "bruto": stats(tr["bruto_pb"]) if len(tr) else {},
                             "neto": stats(tr["neto_pb"]) if len(tr) else {}})
        net = np.array([r["neto"].get("media_pb", np.nan) for r in rows])
        tt = np.array([r["neto"].get("t", np.nan) for r in rows])
        best = int(np.nanargmax(tt)) if np.isfinite(tt).any() else 0
        res = {"horas_comunes": len(df), "desde": str(df.index[0]), "hasta": str(df.index[-1]),
               "variantes": rows, "positivas_netas": float(np.nanmean(net > 0)),
               "mejor": {"lookback": rows[best]["lookback"], "entry": rows[best]["entry"], **rows[best]["neto"]}}
        passed = res["mejor"].get("t", 0) >= 3.0 and res["positivas_netas"] >= 0.5
        res["pasa_descubrimiento"] = bool(passed)
        if passed:
            rule = PairRule(lookback=res["mejor"]["lookback"], entry=res["mejor"]["entry"])
            sig = signals(df, rule.lookback)
            tr = backtest(df, sig, rule, ROUND_TRIP_BPS[a_name], ROUND_TRIP_BPS[b_name])
            conf = tr[tr["t_entry"] >= pd.Timestamp(discovery_end, tz="UTC")]
            res["confirmacion"] = {"neto": stats(conf["neto_pb"]), "bruto": stats(conf["bruto_pb"])}
        out["pares"][f"{a_name}~{b_name}"] = res
        print(a_name, b_name, "mejor", res["mejor"], "positivas", round(res["positivas_netas"], 2),
              "pasa" if passed else "no pasa", flush=True)
    out["variantes_probadas"] = variants
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="pares.json")
    a = ap.parse_args()
    res = run(Path(a.data))
    Path(a.out).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
