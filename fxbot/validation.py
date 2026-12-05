"""Herramientas para juzgar una estrategia antes de confiar en ella.

1. Monte Carlo: con la lista de resultados (en R) de una estrategia, se barajan y remuestrean
   miles de veces para ver lo que puede pasarle a la cuenta: cuanto puede caer, que tan larga
   puede ser una racha de perdidas y que probabilidad hay de perder la mitad del capital.
   El orden en que llegan las operaciones es suerte; Monte Carlo muestra el rango de esa suerte.

2. Sensibilidad de parametros: se corre la estrategia con muchas combinaciones de parametros
   alrededor de los elegidos. Una regla solida gana en casi todo el vecindario; una regla
   sobreajustada solo gana con un numero exacto y pierde apenas se mueve un poco.

3. Walk-forward: se divide la historia en bloques; en cada bloque se eligen los parametros con
   los datos anteriores y se prueban en el bloque siguiente, que la eleccion no vio.

    python -m fxbot.validation montecarlo trades.parquet [--risk 0.5] [--trades 250]
"""
from __future__ import annotations

import argparse
import itertools
from dataclasses import replace
from typing import Callable, Iterable

import numpy as np
import pandas as pd


# ------------------------------------------------------------------ 1. Monte Carlo
def monte_carlo(r: Iterable[float], risk_pct: float = 0.5, n_trades: int | None = None,
                n_runs: int = 5000, block: int = 1, ruin_level: float = 0.5, seed: int = 7) -> dict:
    """Simula `n_runs` cuentas que operan `n_trades` veces con resultados sacados de `r`.

    risk_pct: % del capital arriesgado por operacion (interes compuesto).
    block: tamano de los bloques que se remuestrean juntos (>1 conserva rachas reales).
    ruin_level: fraccion del capital inicial que se considera "ruina" (0,5 = perder la mitad).
    """
    r = np.asarray(list(r), dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 10:
        raise ValueError("Se necesitan al menos 10 operaciones.")
    n = int(n_trades or len(r))
    rng = np.random.default_rng(seed)
    block = max(1, int(block))
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, len(r) - block + 1, size=(n_runs, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_runs, -1)[:, :n]
    sample = r[idx]                                                   # (n_runs, n)

    growth = np.maximum(1.0 + sample * risk_pct / 100.0, 1e-9)
    equity = np.cumprod(growth, axis=1)
    peak = np.maximum.accumulate(np.concatenate([np.ones((n_runs, 1)), equity], axis=1), axis=1)[:, 1:]
    dd = 1.0 - equity / peak
    max_dd = dd.max(axis=1)
    final = equity[:, -1] - 1.0
    ruined = (equity.min(axis=1) <= ruin_level)

    losing = sample < 0
    streak = np.zeros(n_runs, dtype=int)
    cur = np.zeros(n_runs, dtype=int)
    for j in range(n):
        cur = np.where(losing[:, j], cur + 1, 0)
        streak = np.maximum(streak, cur)

    q = lambda a, p: float(np.percentile(a, p))                       # noqa: E731
    return {
        "operaciones_por_corrida": n, "corridas": n_runs, "riesgo_pct": risk_pct,
        "r_medio": float(r.mean()),
        "retorno_p5": q(final, 5), "retorno_mediana": q(final, 50), "retorno_p95": q(final, 95),
        "prob_terminar_perdiendo": float((final < 0).mean()),
        "caida_mediana": q(max_dd, 50), "caida_p95": q(max_dd, 95),
        "prob_caida_20": float((max_dd >= 0.20).mean()),
        "prob_ruina": float(ruined.mean()),
        "racha_perdidas_mediana": int(np.median(streak)), "racha_perdidas_p95": int(q(streak, 95)),
        "_finales": final, "_caidas": max_dd,
    }


def montecarlo_text(mc: dict) -> str:
    p = lambda x: f"{100 * x:+.1f} %"                                 # noqa: E731
    return "\n".join([
        f"Monte Carlo: {mc['corridas']} cuentas de {mc['operaciones_por_corrida']} operaciones, "
        f"arriesgando {mc['riesgo_pct']} % por operacion (promedio {mc['r_medio']:+.3f} R).",
        f"- Resultado: en 9 de cada 10 cuentas entre {p(mc['retorno_p5'])} y {p(mc['retorno_p95'])}; "
        f"la cuenta tipica {p(mc['retorno_mediana'])}.",
        f"- Probabilidad de terminar perdiendo: {100 * mc['prob_terminar_perdiendo']:.0f} %.",
        f"- Caida maxima: tipica {100 * mc['caida_mediana']:.1f} %, en el peor 5 % de los casos "
        f"{100 * mc['caida_p95']:.1f} % o mas. Probabilidad de caer 20 % o mas: {100 * mc['prob_caida_20']:.0f} %.",
        f"- Probabilidad de perder la mitad de la cuenta: {100 * mc['prob_ruina']:.1f} %.",
        f"- Racha de perdidas seguidas: tipica {mc['racha_perdidas_mediana']}, puede llegar a "
        f"{mc['racha_perdidas_p95']} (peor 5 %).",
    ])


# ------------------------------------------------------------------ 2. sensibilidad de parametros
def param_grid(base, grid: dict[str, list]) -> list:
    """Todas las combinaciones de `grid` aplicadas sobre la estrategia `base` (dataclass)."""
    keys = list(grid)
    return [replace(base, **dict(zip(keys, vals))) for vals in itertools.product(*(grid[k] for k in keys))]


def sensitivity(run: Callable[[object], np.ndarray], base, grid: dict[str, list]) -> pd.DataFrame:
    """Corre `run(estrategia) -> array de R` para cada combinacion y resume.

    Devuelve una fila por combinacion con operaciones, promedio en R, t y factor de ganancia, mas la
    columna `vecinos_positivos`: que fraccion de las combinaciones a un paso de distancia tambien
    gana. Una regla robusta tiene mucho verde alrededor, no un punto aislado.
    """
    keys = list(grid)
    rows, coords = [], []
    for vals in itertools.product(*(grid[k] for k in keys)):
        coords.append([grid[k].index(v) for k, v in zip(keys, vals)])
        r = np.asarray(run(replace(base, **dict(zip(keys, vals)))), dtype=float)
        n = len(r)
        mean = float(r.mean()) if n else np.nan
        sd = float(r.std(ddof=1)) if n > 1 else np.nan
        gains, losses = r[r > 0].sum(), -r[r < 0].sum()
        rows.append({**dict(zip(keys, vals)), "operaciones": n, "r_media": mean,
                     "t": mean / (sd / np.sqrt(n)) if n > 1 and sd > 0 else np.nan,
                     "pf": float(gains / losses) if losses > 0 else np.nan})
    df = pd.DataFrame(rows)
    coords = np.array(coords)
    good = (df["r_media"] > 0).to_numpy()
    share = []
    for i in range(len(df)):
        d = np.abs(coords - coords[i]).sum(axis=1)
        nb = d == 1
        share.append(float(good[nb].mean()) if nb.any() else np.nan)
    df["vecinos_positivos"] = share
    return df


def robustness(df: pd.DataFrame) -> dict:
    """Resumen de una tabla de sensibilidad."""
    return {"combinaciones": len(df), "positivas": float((df["r_media"] > 0).mean()),
            "mejor_r": float(df["r_media"].max()), "mediana_r": float(df["r_media"].median()),
            "peor_r": float(df["r_media"].min())}


# ------------------------------------------------------------------ 3. walk-forward
def walk_forward(run_period: Callable[[object, str, str], np.ndarray], candidates: list,
                 years: list[int], train_years: int = 4, score: str = "t") -> pd.DataFrame:
    """Para cada ano de prueba elige el mejor candidato con los `train_years` anteriores.

    run_period(estrategia, desde, hasta) -> array de R.
    Devuelve una fila por ano con el candidato elegido, su puntaje al entrenar y su resultado
    en el ano de prueba (que no vio).
    """
    rows = []
    for test in years:
        if test - train_years < min(years) - train_years:
            continue
        lo, hi = f"{test - train_years}-01-01", f"{test}-01-01"
        best, best_s = None, -np.inf
        for c in candidates:
            r = np.asarray(run_period(c, lo, hi), dtype=float)
            if len(r) < 30:
                continue
            s = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if score == "t" else r.mean()
            if s > best_s:
                best, best_s = c, s
        if best is None:
            continue
        r = np.asarray(run_period(best, hi, f"{test + 1}-01-01"), dtype=float)
        rows.append({"ano": test, "elegido": best, "puntaje_entrenando": float(best_s),
                     "n_prueba": len(r), "r_media_prueba": float(r.mean()) if len(r) else np.nan,
                     "r_total_prueba": float(r.sum())})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("montecarlo")
    m.add_argument("trades", nargs="+", help="archivos parquet o csv con una columna 'r'")
    m.add_argument("--risk", type=float, default=0.5)
    m.add_argument("--trades", dest="n", type=int, default=250)
    m.add_argument("--block", type=int, default=1)
    a = ap.parse_args()
    frames = [pd.read_parquet(f) if f.endswith(".parquet") else pd.read_csv(f) for f in a.trades]
    r = pd.concat(frames)["r"].to_numpy()
    print(montecarlo_text(monte_carlo(r, a.risk, a.n, block=a.block)))


if __name__ == "__main__":
    main()
