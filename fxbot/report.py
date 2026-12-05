"""Genera el reporte HTML (un solo archivo, se abre con doble clic) a partir de results.json.

    python -m fxbot.report --results <carpeta>/results.json --out <carpeta>/reporte.html
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("report_template.html")


def build(results: dict) -> str:
    payload = json.dumps(results, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
                         default=float).replace("</", "<\\/")
    return TEMPLATE.read_text(encoding="utf-8").replace("__FXBOT_DATA__", payload)


def _clean(o):
    """JSON no admite NaN ni infinito: se vuelven null."""
    if isinstance(o, float):
        return o if o == o and abs(o) != float("inf") else None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def night_years(screen: dict, holdout: dict) -> list[dict]:
    """Resultado anual del efecto noche con costos de futuros: CFD hasta mayo de 2020, fondos despues."""
    years: dict[int, dict] = {}
    rep = next((r for r in screen.get("replication", []) if r["id"] == "I3"), None)
    if rep:
        for y in rep["venues"]["futures"]["by_year"]:
            years[y["year"]] = {"year": y["year"], "pct": y["total_bps"] / 100.0, "final": False}
    final = [v for k, v in holdout.items() if k in ("QQQ", "VTI")]
    if final:
        per = [next(val for key, val in f.items() if key.startswith("prueba final"))["por_ano_futuros_pct"]
               for f in final]
        for y in sorted({int(k) for d in per for k in d}):
            add = sum(d.get(str(y), d.get(y, 0.0)) for d in per) / len(per)
            row = years.setdefault(y, {"year": y, "pct": 0.0, "final": True})
            row["pct"] += add
            row["final"] = True
    return [years[y] for y in sorted(years)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--screen", type=Path, default=None, help="screen.json de la ronda 2 (opcional)")
    ap.add_argument("--holdout", type=Path, default=None, help="holdout_night.json (opcional)")
    a = ap.parse_args()
    results = json.loads(a.results.read_text(encoding="utf-8"))
    if a.screen and a.screen.exists():
        results["screen"] = json.loads(a.screen.read_text(encoding="utf-8"))
        holdout = json.loads(a.holdout.read_text(encoding="utf-8")) if a.holdout and a.holdout.exists() else {}
        results["holdout"] = holdout
        results["night_years"] = night_years(results["screen"], holdout)
    a.out.write_text(build(_clean(results)), encoding="utf-8")
    print(f"Reporte escrito en {a.out} ({a.out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
