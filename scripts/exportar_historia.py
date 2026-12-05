"""Exporta historia de precios de MetaTrader 5 a un zip, para el laboratorio. Solo lee: no opera.

Uso (con MetaTrader 5 abierto y el entorno activado), desde la carpeta del bot:

    python scripts\\exportar_historia.py

Deja el archivo `historia_mt5.zip` en esa misma carpeta. Trae velas diarias de todo lo que
encuentre de la lista y velas de 1 hora de los principales. Las horas son las del servidor.
"""
from __future__ import annotations

import csv
import io
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

DIARIO = ["EURUSD", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "USDJPY", "EURJPY", "AUDJPY", "GBPJPY", "EURGBP",
          "USDMXN", "USDZAR", "USDTRY", "USDSEK", "USDNOK", "USDPLN", "USDSGD", "USDCNH", "USDHKD", "USDCOP", "USDBRL",
          "XAUUSD", "XAGUSD", "US500", "USTEC", "US30"]
HORARIO = ["EURUSD", "GBPUSD", "AUDUSD", "USDCAD", "USDJPY", "EURJPY", "AUDJPY", "EURGBP", "XAUUSD", "US500", "USTEC"]


def fetch(mt5, symbol: str, timeframe: int, count: int, tries: int = 3, pause: float = 1.5):
    """Pide velas; MetaTrader descarga la historia por partes, asi que se reintenta."""
    best = None
    for _ in range(tries):
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is not None and len(rates) and (best is None or len(rates) > len(best)):
            best = rates
            if len(rates) >= count:
                break
        time.sleep(pause)
    return best


def to_csv(rates) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["time_servidor", "open", "high", "low", "close", "tick_volume", "spread"])
    for r in rates:
        t = datetime.fromtimestamp(int(r["time"]), tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        w.writerow([t, r["open"], r["high"], r["low"], r["close"], int(r["tick_volume"]), int(r["spread"])])
    return buf.getvalue()


def export(mt5, out_path: Path, pause: float = 1.5) -> list[str]:
    lines = []
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, symbols, tf, count in (("D1", DIARIO, mt5.TIMEFRAME_D1, 9000), ("H1", HORARIO, mt5.TIMEFRAME_H1, 45000)):
            for sym in symbols:
                print(f"[{name}] pidiendo {sym} ...", flush=True)
                print(f"[{name}] {sym} ...", end=" ", flush=True)
                info = mt5.symbol_info(sym)
                if info is None:
                    print("no existe", flush=True)
                    lines.append(f"{sym} {name}: no existe en este broker")
                    continue
                mt5.symbol_select(sym, True)
                rates = fetch(mt5, sym, tf, count, pause=pause)
                if rates is None:
                    print("sin datos", flush=True)
                    lines.append(f"{sym} {name}: sin datos")
                    continue
                print(f"{len(rates)} velas", flush=True)
                z.writestr(f"{sym}_{name}.csv", to_csv(rates))
                first = datetime.fromtimestamp(int(rates["time"][0]), tz=timezone.utc).date()
                lines.append(f"{sym} {name}: {len(rates)} velas desde {first}, punto {info.point}, digitos {info.digits}")
                print(f"    listo: {len(rates)} velas desde {first}", flush=True)
        acc = mt5.account_info()
        z.writestr("LEEME.txt", "\n".join([f"servidor: {getattr(acc, 'server', '?')}",
                                            f"exportado: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", ""] + lines))
    return lines


def main() -> None:
    import MetaTrader5 as mt5
    print("Conectando con MetaTrader 5 ...", flush=True)
    if not mt5.initialize():
        sys.exit(f"No se pudo conectar con MetaTrader 5: {mt5.last_error()}. Abrelo e inicia sesion en la demo.")
    try:
        print("Conectado. Descargando (cada linea es un simbolo; si una tarda mas de 1 minuto, avisame cual).", flush=True)
        out = Path("historia_mt5.zip")
        for line in export(mt5, out):
            print(line)
        print(f"\nListo: {out.resolve()} ({out.stat().st_size / 1e6:.1f} MB)")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
