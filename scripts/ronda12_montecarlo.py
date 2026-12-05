"""Reconstruye la ronda 12 (27 nov 2026): operaciones de la compra de caidas sobre series diarias de FRED y
Monte Carlo de cuentas de 5 anos. El script original no estaba en el PC (auditoria del 5 dic, H9 y H10).

Datos: datos/fred/SP500.csv y datos/fred/NASDAQCOM.csv, tal como los baja
https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500 (columnas fecha y valor; "." = sin dato).
Sin esos archivos se puede probar con el US500 diario del zip de MetaTrader: --serie mt5.

Regla (la del bot, fxbot.live.indices.decide): compra al cierre con RSI(2) < 10 y precio sobre la media
de 200 dias; vende al cierre que supere la media de 5 dias; stop 10 % (con cierres diarios: se mira al
cierre, asi que puede salir peor que -10 %); salida a los 28 dias.
Costos: 0,04 % ida y vuelta + financiacion del CFD (tasa de la Fed + 2,5 % - 2 % de dividendos) por dia
calendario. Antes de 2005 la tasa usada es la de 2005 (fxbot.daily._rate): supuesto, no dato.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from fxbot.daily import _rate                       # noqa: E402
from fxbot.live.indices import MAX_DAYS, decide     # noqa: E402

SPREAD = 0.0004
RECARGO, DIVIDENDO = 2.5, 2.0


def cargar(nombre: str) -> pd.Series:
    if nombre == "mt5":
        with zipfile.ZipFile(RAIZ / "historia_mt5.zip") as z:
            d = pd.read_csv(z.open("US500_D1.csv"))
        return pd.Series(d["close"].to_numpy(float), index=pd.to_datetime(d["time_servidor"]).dt.normalize().to_numpy())
    d = pd.read_csv(RAIZ / "datos" / "fred" / f"{nombre}.csv")
    d.columns = ["fecha", "valor"]
    v = pd.to_numeric(d["valor"], errors="coerce")
    return pd.Series(v.to_numpy(), index=pd.to_datetime(d["fecha"])).dropna()


def operaciones(P: pd.Series, stop_pct: float = 10.0) -> pd.DataFrame:
    x, t = P.to_numpy(), P.index
    ops, i, n = [], 205, len(P)
    while i < n:
        if decide(x[:i], x[i], False) != "comprar":
            i += 1
            continue
        e, j, motivo = x[i], i + 1, "fin de datos"
        while j < n:
            if x[j] <= e * (1 - stop_pct / 100):
                motivo = "stop"
                break
            if (t[j] - t[i]).days > MAX_DAYS:
                motivo = "28 dias"
                break
            if decide(x[:j], x[j], True) == "vender":
                motivo = "regla"
                break
            j += 1
        if j >= n:
            break                                     # operacion abierta al final: no cuenta
        dias = (t[j] - t[i]).days
        tasa = _rate("USD", np.array([t[i].year]))[0]
        fin = (tasa + RECARGO - DIVIDENDO) / 100 / 365 * dias
        bruto = x[j] / e - 1
        ops.append(dict(entrada=t[i], salida=t[j], dias=dias, motivo=motivo, bruto=bruto,
                        neto=bruto - SPREAD - fin))
        i = j + 1
    return pd.DataFrame(ops)


def montecarlo(netos: np.ndarray, por_ano: float, exposicion: float, anos: int = 5, cuentas: int = 20_000,
               semilla: int = 12) -> dict:
    rng = np.random.default_rng(semilla)
    k = int(round(por_ano * anos))
    r = rng.choice(netos, size=(cuentas, k)) * exposicion
    eq = np.cumprod(1 + r, axis=1)
    pico = np.maximum.accumulate(np.concatenate([np.ones((cuentas, 1)), eq], axis=1), axis=1)[:, 1:]
    caida = (1 - eq / pico).max(axis=1)
    anual = eq[:, -1] ** (1 / anos) - 1
    return {"exposicion_%": exposicion * 100, "anual_mediana_%": np.median(anual) * 100,
            "anual_peor5_%": np.percentile(anual, 5) * 100, "caida_mediana_%": np.median(caida) * 100,
            "caida_peor5_%": np.percentile(caida, 95) * 100, "caida_peor1_%": np.percentile(caida, 99) * 100,
            "prob_perder_5a_%": (eq[:, -1] < 1).mean() * 100}


def informe(nombre: str, P: pd.Series) -> None:
    ops = operaciones(P)
    anos = (P.index[-1] - P.index[0]).days / 365.25
    print(f"\n== {nombre}: {P.index[0].date()} a {P.index[-1].date()}, {len(ops)} operaciones "
          f"({len(ops) / anos:.1f} al ano)")
    print(f"neto medio {ops['neto'].mean() * 100:+.2f} % (t {ops['neto'].mean() / ops['neto'].std() * len(ops) ** .5:.2f}), "
          f"acierto {(ops['neto'] > 0).mean() * 100:.0f} %, peor {ops['neto'].min() * 100:.1f} %, "
          f"dias medios {ops['dias'].mean():.1f}, motivos {ops['motivo'].value_counts().to_dict()}")
    ops["decada"] = ops["entrada"].dt.year // 10 * 10
    t = ops.groupby("decada").agg(n=("neto", "size"), neto=("neto", "mean"), bruto=("bruto", "mean"),
                                  acierto=("neto", lambda s: (s > 0).mean()))
    t[["neto", "bruto", "acierto"]] *= 100
    print(t.round(2).to_string())
    ops["ano"] = ops["entrada"].dt.year
    print("por ano (% neto medio):", (ops.groupby("ano")["neto"].mean() * 100).round(2).to_dict())
    mc = pd.DataFrame([montecarlo(ops["neto"].to_numpy(), len(ops) / anos, e)
                       for e in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0)])
    print(mc.round(1).to_string(index=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--serie", nargs="+", default=["SP500", "NASDAQCOM"])
    a = ap.parse_args()
    for s in a.serie:
        try:
            informe(s, cargar(s))
        except FileNotFoundError as exc:
            print(f"\n== {s}: falta el archivo ({exc.filename}). Bajalo de "
                  f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}")


if __name__ == "__main__":
    main()
