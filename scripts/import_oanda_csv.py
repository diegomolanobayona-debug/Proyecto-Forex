"""Convierte los CSV mensuales (FutureSharks/financial-data) a un Parquet por par.

Uso: python scripts/import_oanda_csv.py <carpeta_oanda> <carpeta_salida> EUR_USD GBP_USD ...
"""
import json
import sys
from pathlib import Path

from fxbot.data import load_oanda_csv_dir, quality_report, save_parquet

src, out, pairs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
for p in pairs:
    df = load_oanda_csv_dir(src / p)
    save_parquet(df, out / f"{p}_M1.parquet")
    print(p, json.dumps(quality_report(df)))
