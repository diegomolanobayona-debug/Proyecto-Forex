"""Prueba final del efecto 'noche' con datos que no se habian mirado (desde 2020-05-15).

Regla fijada antes de calcular: comprar al cierre y vender en la apertura siguiente, todas las noches.
Costos 'futuros': 1,0 pb ida y vuelta + tasa/360 por noche calendario (el dividendo va en el retorno).
Costos 'CFD':     1,8 pb ida y vuelta + (tasa + 2,5%)/360 por noche calendario.
Criterio: neto medio > 0 con t >= 2 bajo costos de futuros y positivo en los dos fondos.
"""
import json, sys
import numpy as np, pandas as pd

RATES = {2016: 0.4, 2017: 1.0, 2018: 1.8, 2019: 2.2, 2020: 0.4, 2021: 0.1, 2022: 1.7, 2023: 5.0, 2024: 5.1, 2025: 4.2, 2026: 3.7}
CUT = pd.Timestamp("2020-05-15")

def load(path):
    d = pd.read_csv(path, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    d["div"] = d["div"].fillna(0.0)
    assert d["split"].fillna(0).eq(0).all() or True
    prev = d["close"].shift(1)
    d["night"] = (d["open"] + d["div"]) / prev - 1.0          # cierre anterior -> apertura (con dividendo)
    d["day"] = d["close"] / d["open"] - 1.0
    d["hold"] = (d["close"] + d["div"]) / prev - 1.0
    d["nights"] = d["date"].diff().dt.days
    r = d["date"].dt.year.map(RATES)
    d.loc[(d["date"] >= "2020-03-16") & (d["date"].dt.year == 2020), "r"] = 0.1
    d["r"] = d["r"].fillna(r)
    d["net_fut"] = d["night"] - 1.0e-4 - d["r"] / 100 / 360 * d["nights"]
    d["net_cfd"] = d["night"] - 1.8e-4 - (d["r"] + 2.5) / 100 / 360 * d["nights"]
    return d.dropna(subset=["night"])

def st(x):
    x = np.asarray(x, float); n = len(x); mu = x.mean(); sd = x.std(ddof=1)
    return {"n": n, "mean_bps": mu * 1e4, "t": mu / (sd / np.sqrt(n)), "annual_pct": mu * 252 * 100, "sharpe": mu / sd * np.sqrt(252),
            "worst_bps": x.min() * 1e4}

out = {}
frames = {}
for name, path in (("QQQ", sys.argv[1]), ("VTI", sys.argv[2])):
    d = load(path); frames[name] = d
    assert d["split"].fillna(0).eq(0).all(), "hay splits: revisar"
    res = {}
    for label, sub in (("antes (2016-11 a 2020-05)", d[d.date < CUT]), ("prueba final (2020-05 a 2026-11)", d[d.date >= CUT])):
        res[label] = {"desde": str(sub.date.iloc[0].date()), "hasta": str(sub.date.iloc[-1].date()),
                      "bruto": st(sub.night), "futuros": st(sub.net_fut), "cfd": st(sub.net_cfd),
                      "dia": st(sub.day), "mantener": st(sub.hold)}
        yr = sub.groupby(sub.date.dt.year)
        res[label]["por_ano_futuros_pct"] = {int(y): round(float(g.net_fut.sum() * 100), 1) for y, g in yr}
        res[label]["por_ano_mantener_pct"] = {int(y): round(float(g.hold.sum() * 100), 1) for y, g in yr}
    out[name] = res
# cartera de pesos iguales, prueba final
a = frames["QQQ"].set_index("date"); b = frames["VTI"].set_index("date")
idx = a.index.intersection(b.index); idx = idx[idx >= CUT]
for k in ("night", "net_fut", "net_cfd", "day", "hold"):
    out.setdefault("CARTERA prueba final", {})[k] = st((a.loc[idx, k] + b.loc[idx, k]) / 2)
port = (a.loc[idx, "net_fut"] + b.loc[idx, "net_fut"]) / 2
out["curva"] = {"t": [str(x.date()) for x in idx[::4]], "cum": (port.cumsum().to_numpy()[::4] * 100).round(2).tolist()}
json.dump(out, open(sys.argv[3], "w"), ensure_ascii=False, indent=1, default=float)
for name in ("QQQ", "VTI"):
    for label, r in out[name].items():
        print(name, label, r["desde"], r["hasta"])
        for k in ("bruto", "futuros", "cfd", "dia", "mantener"):
            s = r[k]; print("   %-9s n=%d  %+.2f pb/noche  t=%.2f  anual %+.1f%%  sharpe %.2f  peor %.0f pb" % (k, s["n"], s["mean_bps"], s["t"], s["annual_pct"], s["sharpe"], s["worst_bps"]))
        print("   por año futuros %:", r["por_ano_futuros_pct"]); print("   por año mantener %:", r["por_ano_mantener_pct"])
print("CARTERA prueba final:", {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in out["CARTERA prueba final"].items()})
