"""Reconstruccion de la validacion de la compra de caidas con los datos que si estan en el PC.

Auditoria del 5 dic 2026. Solo lee archivos locales: no se conecta a MetaTrader ni baja nada.

Fuentes:
  * historia_mt5.zip -> US500_D1.csv (2012-2026) y US500_H1.csv (2019-2026), hora del servidor NY+7
  * resultados/caidas_operaciones.csv -> las 460 operaciones de la ronda 3 (2005-2026)

Regla (la del bot, fxbot/live/indices.py): comprar cuando RSI(2) < 10 y el precio esta sobre su
media de 200 dias; vender cuando el precio supera su media de 5 dias; stop 10 %; salida a los
28 dias. Precio de cada dia: cierre de la vela H1 de las 15:00 NY (lo mismo que usa el bot) o el
cierre D1 del servidor (17:00 NY). Costos: 0,04 % ida y vuelta + financiacion del CFD por noche
(tasa Fed + 2,5 % - 2 % de dividendos) / 365.

    python scripts/reconstruir_caidas.py
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fxbot.daily import rsi  # noqa: E402

FED = {2012: 0.1, 2013: 0.1, 2014: 0.1, 2015: 0.1, 2016: 0.4, 2017: 1.0, 2018: 1.8, 2019: 2.2, 2020: 0.6,
       2021: 0.1, 2022: 1.9, 2023: 5.2, 2024: 5.2, 2025: 4.2, 2026: 3.7}       # aproximadas, como en daily.py
SPREAD_RT = 0.0004


def load_mt5(name: str) -> pd.DataFrame:
    z = zipfile.ZipFile(ROOT / "historia_mt5.zip")
    df = pd.read_csv(io.BytesIO(z.read(name)), parse_dates=["time_servidor"])
    return df.set_index("time_servidor")


def closes_h1_15ny() -> pd.Series:
    h = load_mt5("US500_H1.csv")
    mid = h["close"] + h["spread"] * 0.01 / 2
    s = mid[h.index.hour == 22]                     # 22:00 servidor = 15:00 NY (servidor NY+7)
    s.index = s.index.normalize()
    return s.groupby(level=0).last()


def closes_d1() -> pd.Series:
    d = load_mt5("US500_D1.csv")
    s = d["close"]
    s.index = s.index.normalize()
    return s[s.index.dayofweek < 5]


def backtest(P: pd.Series, thr=10.0, trend=200, exit_n=5, stop=0.10, max_days=28, costs=True) -> pd.DataFrame:
    p = P.to_numpy(dtype=float)
    r = rsi(P, 2).to_numpy()
    ma_t = P.rolling(trend).mean().to_numpy()
    ma_x = P.rolling(exit_n).mean().to_numpy()
    out, k, n = [], None, len(p)
    for i in range(n):
        if np.isnan(ma_t[i]):
            continue
        if k is not None:
            days = (P.index[i] - P.index[k]).days
            hit_stop = stop is not None and p[i] <= p[k] * (1 - stop)
            if p[i] > ma_x[i] or hit_stop or days > max_days or i == n - 1:
                px = p[k] * (1 - stop) if hit_stop else p[i]
                gross = px / p[k] - 1
                fin = 0.0
                if costs:
                    rate = FED.get(P.index[k].year, 2.0)
                    fin = (rate + 2.5 - 2.0) / 100 / 365 * days
                net = gross - (SPREAD_RT if costs else 0.0) - fin
                out.append({"entrada": P.index[k], "salida": P.index[i], "dias": days, "bruto": gross, "neto": net,
                            "motivo": "stop" if hit_stop else "tiempo" if days > max_days else "regla"})
                k = None
                continue
        if k is None and r[i] < thr and p[i] > ma_t[i]:
            k = i
    return pd.DataFrame(out)


def stats(x: pd.Series) -> dict:
    x = x.dropna()
    if len(x) < 2:
        return {"n": int(len(x))}
    m, sd = x.mean(), x.std(ddof=1)
    gains, losses = x[x > 0].sum(), -x[x < 0].sum()
    return {"n": int(len(x)), "media_pct": round(100 * m, 3), "t": round(m / (sd / np.sqrt(len(x))), 2),
            "ic95_pct": [round(100 * (m - 1.96 * sd / np.sqrt(len(x))), 3), round(100 * (m + 1.96 * sd / np.sqrt(len(x))), 3)],
            "acierto": round(float((x > 0).mean()), 3), "factor_ganancia": round(float(gains / losses), 2) if losses else None,
            "peor_pct": round(100 * x.min(), 2)}


def by_period(tr: pd.DataFrame, cuts=("2017-01-01", "2021-01-01")) -> dict:
    e = pd.to_datetime(tr["entrada"])
    edges = [pd.Timestamp("1900-01-01")] + [pd.Timestamp(c) for c in cuts] + [pd.Timestamp("2100-01-01")]
    return {f"{a.year if a.year > 1900 else 'inicio'}-{b.year - 1 if b.year < 2100 else 'fin'}":
            stats(tr.loc[(e >= a) & (e < b), "neto"]) for a, b in zip(edges[:-1], edges[1:])}


def main() -> None:
    res = {}
    for label, P in (("US500_H1_15NY", closes_h1_15ny()), ("US500_D1", closes_d1())):
        tr = backtest(P)
        res[label] = {"desde": str(P.index[0].date()), "hasta": str(P.index[-1].date()),
                      "neto": stats(tr["neto"]), "bruto": stats(tr["bruto"]), "por_tramo": by_period(tr),
                      "motivos": tr["motivo"].value_counts().to_dict()}
        # sensibilidad: rejilla de 45 variantes alrededor de la regla
        grid = []
        for thr in (5, 10, 15, 20, 25):
            for trend in (150, 200, 250):
                for ex in (3, 5, 10):
                    t2 = backtest(P, thr=thr, trend=trend, exit_n=ex)
                    s = stats(t2["neto"])
                    grid.append({"rsi": thr, "media": trend, "salida": ex, **{k: s.get(k) for k in ("n", "media_pct", "t")}})
        g = pd.DataFrame(grid)
        res[label]["rejilla"] = {"variantes": len(g), "positivas": int((g["media_pct"] > 0).sum()),
                                 "t_mayor_2": int((g["t"] >= 2).sum()), "mediana_media_pct": float(g["media_pct"].median()),
                                 "regla_del_bot_rango_percentil_t": float((g["t"] <= g.loc[(g.rsi == 10) & (g.media == 200) & (g.salida == 5), "t"].iloc[0]).mean())}
        if label == "US500_D1":
            tr.to_csv(ROOT / "auditoria_tmp" / "caidas_us500_d1.csv", index=False)
    # ronda 3: 460 operaciones guardadas
    r3 = pd.read_csv(ROOT / "resultados" / "caidas_operaciones.csv", parse_dates=["entrada"])
    res["ronda3_guardada"] = {"total": stats(r3["neto_pct"] / 100),
                              "por_periodo": {p: stats(g["neto_pct"] / 100) for p, g in r3.groupby("periodo")},
                              "por_mercado": {m: stats(g["neto_pct"] / 100) for m, g in r3.groupby("mercado")},
                              "por_ano": r3.groupby(r3["entrada"].dt.year)["neto_pct"].mean().round(2).to_dict()}
    print(json.dumps(res, indent=1, default=str, ensure_ascii=False))


if __name__ == "__main__":
    main()
