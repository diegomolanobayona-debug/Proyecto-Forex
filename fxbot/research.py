"""Corre toda la investigacion y deja los resultados en una carpeta.

    python -m fxbot.research --data <carpeta_parquet> --out <carpeta_salida>

Salida: results.json (lo que lee el reporte) y un Parquet de operaciones por estrategia y par.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import BASE_SPREAD_PIPS, CostModel
from .data import load_parquet
from .events import Bars5, day_levels, find_touches, touch_outcomes
from .metrics import by_year, summarize
from .nulltest import random_twins
from .sessions import ASIA, LONDON, NY_AM
from .sim import Market, run_orders
from .strategies import AsiaMeanReversion, HourlyDrift, LondonBreakout, SweepReversal, hourly_table

COST_FACTORS = [0.0, 0.5, 1.0, 1.5]

SPECS = [
    {
        "id": "barrida_reversion", "title": "Barrida de liquidez y reversión",
        "hypothesis": "Cuando el precio supera un nivel obvio (máximo o mínimo de Asia o del día anterior) "
                      "y cierra de vuelta adentro, se devuelve lo suficiente para pagar 2 veces el riesgo.",
        "rules": ["Niveles: máximo y mínimo del rango asiático (19:00–02:00 NY) y del día anterior",
                  "Señal: primer toque del nivel entre 02:00 y 11:00 NY, y cierre de 5 min de vuelta adentro en máximo 20 min",
                  "Entrada a mercado en contra de la ruptura",
                  "Stop 1 pip más allá del extremo de la barrida; riesgo entre 5 y 40 pips",
                  "Objetivo: 2 veces el riesgo. Salida forzada 16:00 NY"],
        "null_window": (LONDON[0], 1140), "one_at_a_time": True,
    },
    {
        "id": "ruptura_londres", "title": "Ruptura del rango asiático en Londres",
        "hypothesis": "La primera ruptura del rango asiático en la apertura de Londres continúa "
                      "al menos un rango completo.",
        "rules": ["Órdenes stop 1 pip por fuera del máximo y del mínimo de Asia, activas 02:00–06:00 NY",
                  "Se toma la primera que se dispare; rango mínimo de 10 pips",
                  "Stop en la mitad del rango",
                  "Objetivo: 2 veces el riesgo. Salida forzada 16:00 NY"],
        "null_window": LONDON, "one_at_a_time": True,
    },
    {
        "id": "reversion_asia", "title": "Reversión a la media en la sesión asiática",
        "hypothesis": "En las horas quietas, un cierre de 5 min que sale de la banda (media de 20 velas ± 2 "
                      "desviaciones) regresa a la media.",
        "rules": ["Señales entre 20:00 y 02:00 NY",
                  "Entrada a mercado hacia la media",
                  "Objetivo: la media en el momento de la señal (mínimo 4 pips)",
                  "Stop a 1,5 veces la distancia al objetivo. Salida forzada 03:00 NY"],
        "null_window": (180, ASIA[1]), "one_at_a_time": True,
    },
    {
        "id": "deriva_horaria", "title": "Deriva horaria con reaprendizaje anual",
        "hypothesis": "Hay horas del día en que cada par tiende a subir o a bajar; lo aprendido en los 5 años "
                      "anteriores sirve para operar el año siguiente.",
        "rules": ["Cada año se reaprende solo con los 5 años anteriores",
                  "Se operan los bloques de una hora con deriva significativa (|t| ≥ 2,5)",
                  "Solo si la ganancia esperada supera el costo de la operación (variante permisiva: 1 vez; "
                  "con el umbral original de 2 veces casi no hay operaciones)",
                  "Entrada al inicio del tramo y salida al final; stop de emergencia a 3 desviaciones"],
        "null_window": None, "one_at_a_time": False,
    },
]


def _strategy(spec_id: str):
    return {"barrida_reversion": SweepReversal(), "ruptura_londres": LondonBreakout(),
            "reversion_asia": AsiaMeanReversion(), "deriva_horaria": HourlyDrift(cost_mult=1.0)}[spec_id]


def _orders(strat, mk, ctx):
    arg = {"barrida_reversion": ctx["touches"], "ruptura_londres": ctx["levels"],
           "reversion_asia": ctx["b5"], "deriva_horaria": ctx["levels"]}[strat.name]
    return strat.orders(mk, arg)


def _downsample(n: int, k: int = 400) -> np.ndarray:
    if n <= k:
        return np.arange(n)
    return np.unique(np.linspace(0, n - 1, k).round().astype(int))


def _hour_label(h: int) -> str:
    return f"{(17 + h) % 24:02d}:00"


def run(data_dir: Path, out_dir: Path, pairs: list[str], n_null: int = 200,
        start: str | None = None, end: str | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {"meta": {}, "strategies": [], "farm": {"touches": [], "hourly": {}}, "examples": []}
    per = {s["id"]: {"by_pair": {}, "trades": []} for s in SPECS}
    span = [None, None]
    examples_src = {}

    for pair in pairs:
        t0 = time.time()
        m1 = load_parquet(data_dir / f"{pair}_M1.parquet", start, end)
        span[0] = str(m1.index[0]) if span[0] is None else min(span[0], str(m1.index[0]))
        span[1] = str(m1.index[-1]) if span[1] is None else max(span[1], str(m1.index[-1]))
        base = Market.from_frame(pair, m1, CostModel(pair, 1.0))
        b5 = Bars5.from_m1(m1)
        levels = day_levels(base)
        touches = find_touches(base, b5, levels)
        ctx = {"b5": b5, "levels": levels, "touches": touches}

        # --- granja: que pasa despues de tocar un nivel
        to = touch_outcomes(base, touches)
        to = to[(to["s_touch"] >= LONDON[0]) & (to["s_touch"] < NY_AM[1])]
        for (lvl, kind), g in to.groupby(["level", "kind"]):
            m60 = g["move_60"].dropna()
            n_lvl = int((to["level"] == lvl).sum())
            results["farm"]["touches"].append({
                "pair": pair, "level": lvl, "kind": kind, "n": int(len(g)),
                "share": float(len(g) / n_lvl) if n_lvl else 0.0,
                "cont60": float((m60 > 0).mean()), "m60": float(m60.mean()),
                "t60": float(m60.mean() / (m60.std(ddof=1) / np.sqrt(len(m60)))) if len(m60) > 2 else None,
                "m240": float(g["move_240"].mean()),
            })
        tab = hourly_table(base, levels)
        mu, sd, n = tab.mean(), tab.std(ddof=1), tab.count()
        results["farm"]["hourly"][pair] = [
            {"h": int(h), "label": _hour_label(int(h)), "mean": float(mu[h]),
             "t": float(mu[h] / (sd[h] / np.sqrt(n[h]))), "n": int(n[h])} for h in tab.columns]

        # --- estrategias
        for spec in SPECS:
            entry = {}
            for f in COST_FACTORS:
                cm = CostModel(pair, f) if f > 0 else CostModel(pair, 0.0, 0.0, 0.0)
                mk = base.with_cost(cm)
                strat = _strategy(spec["id"])
                tr = run_orders(mk, _orders(strat, mk, ctx), one_at_a_time=spec["one_at_a_time"])
                entry[f"f{f:g}"] = summarize(tr)
                if f == 1.0:
                    trades_f1 = tr
                    if spec["id"] == "deriva_horaria":
                        entry["plans"] = {str(y): [{"de": _hour_label(p["s_in"] // 60),
                                                    "a": _hour_label(p["s_out"] // 60 % 24),
                                                    "lado": "compra" if p["side"] > 0 else "venta",
                                                    "esperado_pips": round(p["exp_pips"], 2),
                                                    "costo_pips": round(p["cost_pips"], 2)} for p in pl]
                                          for y, pl in getattr(strat, "_plans", {}).items() if pl}
            if len(trades_f1):
                trades_f1.to_parquet(out_dir / f"trades_{spec['id']}_{pair}.parquet")
                per[spec["id"]]["trades"].append(trades_f1)
                entry["by_year"] = by_year(trades_f1)
                rr = trades_f1.sort_values("t_entry")
                ix = _downsample(len(rr))
                entry["curve"] = {"n": (ix + 1).tolist(),
                                  "t": [str(pd.Timestamp(v).date()) for v in rr["t_entry"].to_numpy()[ix]],
                                  "real": np.cumsum(rr["r"].to_numpy())[ix].round(2).tolist()}
                if spec["null_window"] is not None:
                    nt = random_twins(base, trades_f1, spec["null_window"], n_runs=n_null)
                    m = len(nt["band_p50"])
                    ixn = ix[ix < m]
                    for k in ("band_p05", "band_p50", "band_p95"):
                        entry["curve"][k[5:]] = nt.pop(k)[ixn].round(2).tolist()
                    entry["null"] = nt
                if spec["id"] in ("barrida_reversion", "ruptura_londres"):
                    examples_src[(spec["id"], pair)] = (trades_f1, base, b5, levels)
            per[spec["id"]]["by_pair"][pair] = entry
            print(f"  {pair} {spec['id']}: n={entry['f1'].get('n', 0)} "
                  f"exp={entry['f1'].get('expectancy_r', float('nan')):+.3f}R", flush=True)
        print(f"{pair} listo en {time.time() - t0:.0f}s", flush=True)

    # --- agregados y veredictos
    for spec in SPECS:
        allt = pd.concat(per[spec["id"]]["trades"]) if per[spec["id"]]["trades"] else pd.DataFrame()
        pooled = summarize(allt)
        nulls = [e["null"]["p_value"] for e in per[spec["id"]]["by_pair"].values() if "null" in e]
        reasons = []
        if pooled.get("n", 0) < 300:
            reasons.append("menos de 300 operaciones")
        if pooled.get("n", 0) and not pooled["expectancy_ci95"][0] > 0:
            reasons.append("la expectativa no es positiva con 95% de confianza")
        if pooled.get("n", 0) and pooled["profit_factor"] < 1.3:
            reasons.append("factor de beneficio menor a 1,3")
        if nulls and sum(p <= 0.05 for p in nulls) <= len(nulls) / 2:
            reasons.append("no le gana a las entradas al azar en la mayoría de pares")
        results["strategies"].append({
            "id": spec["id"], "title": spec["title"], "hypothesis": spec["hypothesis"],
            "rules": spec["rules"], "pooled": pooled, "by_year": by_year(allt),
            "by_pair": per[spec["id"]]["by_pair"],
            "verdict": {"pass": not reasons, "reasons": reasons},
        })

    results["examples"] = _examples(examples_src)
    results["meta"] = {
        "generated": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC"),
        "pairs": pairs, "data_start": span[0][:10], "data_end": span[1][:10],
        "cost_factors": COST_FACTORS, "base_spread_pips": {p: BASE_SPREAD_PIPS[p] for p in pairs},
        "n_null": n_null, "n_variants_tested": 5,
    }
    (out_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, default=_json))
    return results


def _json(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def _examples(src: dict, per_strategy: int = 6) -> list[dict]:
    """Dias de ejemplo para el explorador de velas: los ultimos ganadores y perdedores."""
    out = []
    for (sid, pair), (tr, mk, b5, levels) in src.items():
        if pair != "EUR_USD":
            continue
        tr = tr.sort_values("t_entry")
        picks = pd.concat([tr[tr["reason"] == "tp"].tail(per_strategy // 2),
                           tr[tr["reason"] == "sl"].tail(per_strategy // 2)]).sort_values("t_entry")
        for t in picks.itertuples(index=False):
            d = int(t.day)
            i0, i1 = b5.day_range[d]
            keep = np.flatnonzero((b5.s[i0:i1] >= ASIA[0]) & (b5.s[i0:i1] <= 1380)) + i0
            lv = levels.loc[d]
            ts = (b5.t[keep].astype("datetime64[s]").astype(np.int64)).tolist()
            out.append({
                "strategy": sid, "pair": pair,
                "date": str(pd.Timestamp(t.t_entry).date()),
                "result_r": round(float(t.r), 2), "reason": t.reason, "side": int(t.side),
                "candles": [[int(a), round(float(o), 5), round(float(h), 5), round(float(l), 5),
                             round(float(c), 5)]
                            for a, o, h, l, c in zip(ts, b5.o[keep], b5.h[keep], b5.l[keep], b5.c[keep])],
                "s": b5.s[keep].tolist(),
                "levels": {k: (round(float(lv[k]), 5) if np.isfinite(lv[k]) else None)
                           for k in ("asia_high", "asia_low", "pdh", "pdl")},
                "trade": {"t_entry": int(np.datetime64(t.t_entry, "s").astype(np.int64)),
                          "t_exit": int(np.datetime64(t.t_exit, "s").astype(np.int64)),
                          "entry": round(float(t.entry), 5), "exit": round(float(t.exit), 5),
                          "sl": round(float(t.sl), 5), "tp": round(float(t.tp), 5),
                          "level": t.level},
            })
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--pairs", nargs="+", default=["EUR_USD", "GBP_USD", "AUD_USD", "USD_CAD"])
    ap.add_argument("--null-runs", type=int, default=200)
    ap.add_argument("--start", default=None)
    ap.add_argument("--end", default=None)
    a = ap.parse_args()
    run(a.data, a.out, a.pairs, a.null_runs, a.start, a.end)


if __name__ == "__main__":
    main()
