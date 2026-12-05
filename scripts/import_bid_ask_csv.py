"""Agrega velas de 1 minuto exportadas en CSV (bid y ask) al Parquet de un par.

Uso:
    python scripts/import_bid_ask_csv.py EUR_USD datos/EUR_USD_M1.parquet eurusd-bid.csv eurusd-ask.csv
"""
import json
import sys

from fxbot.data import append_parquet, load_bid_ask_csv, quality_report

pair, out, bid = sys.argv[1], sys.argv[2], sys.argv[3]
ask = sys.argv[4] if len(sys.argv) > 4 else None
df = append_parquet(load_bid_ask_csv(bid, ask), out)
print(pair, json.dumps(quality_report(df)))
