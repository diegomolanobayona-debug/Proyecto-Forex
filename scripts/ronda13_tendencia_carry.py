import zipfile
import pandas as pd
import numpy as np
from pathlib import Path
from statistics import NormalDist
import math
import sys
import argparse
from typing import Dict, List, Tuple, Optional

# ============================================================
# CONSTANTES Y CONFIGURACIÓN
# ============================================================
ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = ROOT / "historia_mt5.zip"
RATES_PATH = ROOT / "datos" / "tasas" / "tasas_politica_mensual.csv"
OUT_DIR = ROOT / "auditoria_tmp"
OUT_DIR.mkdir(exist_ok=True)
OUT_CSV = OUT_DIR / "ronda13_desarrollo.csv"

START_DATE = "1999-01-01"
CARGA_DESDE = "1998-01-01"   # un ano antes, solo para calentar medias y volatilidad (revision)
DEV_END = "2021-04-30"
SEAL_START = "2021-05-01"
FULL_END = "2026-11-30"

SYMBOLS_CONFIG = {
    "EURUSD": {"type": "fx", "base": "EUR", "quote": "USD", "contract": 100000, "min_lot": 0.01},
    "GBPUSD": {"type": "fx", "base": "GBP", "quote": "USD", "contract": 100000, "min_lot": 0.01},
    "AUDUSD": {"type": "fx", "base": "AUD", "quote": "USD", "contract": 100000, "min_lot": 0.01},
    "NZDUSD": {"type": "fx", "base": "NZD", "quote": "USD", "contract": 100000, "min_lot": 0.01},
    "USDCAD": {"type": "fx", "base": "USD", "quote": "CAD", "contract": 100000, "min_lot": 0.01},
    "USDCHF": {"type": "fx", "base": "USD", "quote": "CHF", "contract": 100000, "min_lot": 0.01},
    "USDJPY": {"type": "fx", "base": "USD", "quote": "JPY", "contract": 100000, "min_lot": 0.01},
    "EURJPY": {"type": "fx", "base": "EUR", "quote": "JPY", "contract": 100000, "min_lot": 0.01},
    "EURGBP": {"type": "fx", "base": "EUR", "quote": "GBP", "contract": 100000, "min_lot": 0.01},
    "AUDJPY": {"type": "fx", "base": "AUD", "quote": "JPY", "contract": 100000, "min_lot": 0.01},
    "GBPJPY": {"type": "fx", "base": "GBP", "quote": "JPY", "contract": 100000, "min_lot": 0.01},
    "USDNOK": {"type": "fx", "base": "USD", "quote": "NOK", "contract": 100000, "min_lot": 0.01},
    "USDSEK": {"type": "fx", "base": "USD", "quote": "SEK", "contract": 100000, "min_lot": 0.01},
    "USDMXN": {"type": "fx", "base": "USD", "quote": "MXN", "contract": 100000, "min_lot": 0.01},
    "USDZAR": {"type": "fx", "base": "USD", "quote": "ZAR", "contract": 100000, "min_lot": 0.01},
    "USDTRY": {"type": "fx", "base": "USD", "quote": "TRY", "contract": 100000, "min_lot": 0.01},
    "USDPLN": {"type": "fx", "base": "USD", "quote": "PLN", "contract": 100000, "min_lot": 0.01},
    "XAUUSD": {"type": "metal", "base": "XAU", "quote": "USD", "contract": 100, "min_lot": 0.01},
    "XAGUSD": {"type": "metal", "base": "XAG", "quote": "USD", "contract": 5000, "min_lot": 0.01},
    "US500":  {"type": "index", "base": "US500", "quote": "USD", "contract": 1, "min_lot": 0.1},
    "US30":   {"type": "index", "base": "US30", "quote": "USD", "contract": 1, "min_lot": 0.1},
}

CURRENCY_TO_BIS = {
    "USD": "US", "EUR": "XM", "GBP": "GB", "JPY": "JP", "AUD": "AU",
    "CAD": "CA", "CHF": "CH", "NZD": "NZ", "NOK": "NO", "SEK": "SE",
    "MXN": "MX", "ZAR": "ZA", "TRY": "TR", "PLN": "PL",
}

TREND_WINDOWS = [63, 126, 252]
COMBO_WINDOWS = [21, 63, 126, 252]
VARIANTS = [
    "T63", "T126", "T252", "Tcombo",
    "C_signo", "C_top3",
    "M63", "M126", "M252", "Mcombo",
    "F63", "F126", "F252", "Fcombo"
]

# ============================================================
# CARGA DE DATOS
# ============================================================
def load_prices(zip_path: Path, symbols: List[str], start: str, end: str) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, float]]:
    close_dfs, spread_dfs, points = {}, {}, {}
    with zipfile.ZipFile(zip_path, 'r') as z:
        for sym in symbols:
            fname = f"{sym}_D1.csv"
            if fname not in z.namelist():
                continue
            with z.open(fname) as f:
                df = pd.read_csv(f, dtype=str, usecols=["time_servidor", "close", "spread"])
            if df.empty:
                continue
            df["time_servidor"] = pd.to_datetime(df["time_servidor"]).dt.normalize()
            df = df.set_index("time_servidor")
            decs = df["close"].str.split(".").str[1].str.len().fillna(0).astype(int)
            d = decs.max()
            points[sym] = 10.0 ** (-int(d)) if d > 0 else 1.0
            df["close"] = pd.to_numeric(df["close"])
            df["spread"] = pd.to_numeric(df["spread"])
            close_dfs[sym] = df["close"]
            spread_dfs[sym] = df["spread"]
    idx = pd.date_range(start, end, freq='B')
    close = pd.DataFrame(close_dfs).reindex(idx)
    spread = pd.DataFrame(spread_dfs).reindex(idx)
    return close, spread, points

def load_rates(rates_path: Path, start: str, end: str) -> pd.DataFrame:
    df = pd.read_csv(rates_path, index_col="TIME_PERIOD")
    df.index = pd.to_datetime(df.index) + pd.offsets.MonthEnd(0)
    needed = list(set(CURRENCY_TO_BIS.values()))
    df = df[[c for c in needed if c in df.columns]]
    df = df.shift(1)  # mes anterior
    idx = pd.date_range(start, end, freq='B')
    return df.reindex(idx).ffill()

# ============================================================
# BACKTEST POR VARIANTE
# ============================================================
def run_backtest(variant: str, close: pd.DataFrame, spread_price: pd.Series, points: Dict,
                 rates_daily: pd.DataFrame, config: Dict, cost_factor: float,
                 period_start: str, period_end: str) -> Dict:
    # Revision (Claude): se calcula SIEMPRE sobre toda la historia (las senales solo miran hacia atras) y al
    # final se recorta al periodo; asi el tramo sellado no pierde su primer ano esperando las medias.
    raw = close.copy()
    close_p = raw.ffill(limit=5)                       # feriados: el retorno se cuenta al dia siguiente
    spread_p = spread_price.reindex(close_p.columns).fillna(0)
    rates_p = rates_daily.copy()

    ret = close_p.pct_change(fill_method=None).fillna(0.0)
    # mercado activo: 260 dias de precio real y, si es forex, tasas de las dos monedas
    # revision: USDMXN y USDZAR tienen anos con 40 % de dias (2007-2012); un hueco largo seguido de un precio
    # se volvia un retorno de un dia enorme con volatilidad casi cero (peso al tope). Se exige precio real
    # en al menos 90 % de los ultimos 260 dias habiles y precio real el dia del rebalanceo.
    activo = (raw.notna().rolling(260, min_periods=260).mean() >= 0.90) & raw.notna()
    for sym, cfg in config.items():
        if sym in activo.columns and cfg["type"] == "fx":
            for c in (cfg["base"], cfg["quote"]):
                activo[sym] &= rates_p[CURRENCY_TO_BIS[c]].notna()
    activo &= close_p.notna()
    n_days = close_p.index.to_series().diff().dt.days.fillna(1)
    n_days = pd.Series(n_days.values, index=close_p.index)

    # Financiación diaria por símbolo y dirección
    fin_long = pd.DataFrame(0.0, index=close_p.index, columns=close_p.columns)
    fin_short = pd.DataFrame(0.0, index=close_p.index, columns=close_p.columns)
    us_rate = rates_p["US"] if "US" in rates_p else 0.0

    for sym, cfg in config.items():
        if sym not in close_p.columns: continue
        typ = cfg["type"]
        if typ == "fx":
            base, quote = cfg["base"], cfg["quote"]
            r_base = rates_p[CURRENCY_TO_BIS[base]] if CURRENCY_TO_BIS[base] in rates_p else 0.0
            r_quote = rates_p[CURRENCY_TO_BIS[quote]] if CURRENCY_TO_BIS[quote] in rates_p else 0.0
            fin_long[sym] = (r_base - r_quote - 1.0) / 100 / 365 * n_days
            fin_short[sym] = (r_quote - r_base - 1.0) / 100 / 365 * n_days
        elif typ == "metal":
            fin_long[sym] = -(us_rate + 1.5) / 100 / 365 * n_days
            fin_short[sym] = (us_rate - 1.5) / 100 / 365 * n_days
        elif typ == "index":
            fin_long[sym] = -(us_rate + 0.5) / 100 / 365 * n_days
            fin_short[sym] = (us_rate - 4.5) / 100 / 365 * n_days

    # Fechas de rebalanceo (último día hábil de mes en el índice)
    # Revision: resample('M') daba el fin de mes calendario y se perdian los meses que terminan en fin de semana
    rebal_dates = pd.DatetimeIndex(close_p.index.to_series().groupby(close_p.index.to_period("M")).max().values)

    # Señales de tendencia en rebalances
    trend_signals = {}
    for L in TREND_WINDOWS + [21]:
        mom = close_p / close_p.shift(L) - 1
        trend_signals[L] = np.sign(mom.loc[rebal_dates])
    combo_sum = sum(trend_signals[L] for L in COMBO_WINDOWS)
    trend_signals["combo"] = np.sign(combo_sum)

    # Carry signo (solo FX)
    carry_signo = pd.DataFrame(0.0, index=rebal_dates, columns=close_p.columns)
    fx_symbols = [s for s, c in config.items() if c["type"] == "fx" and s in close_p.columns]
    for sym in fx_symbols:
        base, quote = config[sym]["base"], config[sym]["quote"]
        r_base = rates_p.loc[rebal_dates, CURRENCY_TO_BIS[base]] if CURRENCY_TO_BIS[base] in rates_p else 0.0
        r_quote = rates_p.loc[rebal_dates, CURRENCY_TO_BIS[quote]] if CURRENCY_TO_BIS[quote] in rates_p else 0.0
        carry_signo[sym] = np.sign(r_base - r_quote)

    # Carry Top3
    carry_top3 = pd.DataFrame(0.0, index=rebal_dates, columns=close_p.columns)
    for dt in rebal_dates:
        active_fx = [s for s in fx_symbols if pd.notna(close_p.loc[dt, s]) and activo.loc[dt, s]]
        diffs = {}
        for s in active_fx:
            b, q = config[s]["base"], config[s]["quote"]
            rb = rates_p.loc[dt, CURRENCY_TO_BIS[b]] if CURRENCY_TO_BIS[b] in rates_p else 0.0
            rq = rates_p.loc[dt, CURRENCY_TO_BIS[q]] if CURRENCY_TO_BIS[q] in rates_p else 0.0
            diffs[s] = rb - rq
        if len(diffs) >= 6:
            sorted_syms = sorted(diffs, key=diffs.get, reverse=True)
            for s in sorted_syms[:3]: carry_top3.loc[dt, s] = 1.0
            for s in sorted_syms[-3:]: carry_top3.loc[dt, s] = -1.0

    # Construir señal de la variante en rebalances
    signal_rebal = pd.DataFrame(0.0, index=rebal_dates, columns=close_p.columns)
    if variant.startswith("T"):
        L = variant[1:] if variant[1:] != "combo" else "combo"
        L = int(L) if L != "combo" else "combo"
        signal_rebal = trend_signals[L]
    elif variant == "C_signo":
        signal_rebal = carry_signo
    elif variant == "C_top3":
        signal_rebal = carry_top3
    elif variant.startswith("M"):
        L = variant[1:] if variant[1:] != "combo" else "combo"
        L = int(L) if L != "combo" else "combo"
        trend = trend_signals[L]
        mix = trend.copy()
        for sym in close_p.columns:
            if config[sym]["type"] == "fx":
                mix[sym] = 0.5 * trend[sym] + 0.5 * carry_signo[sym]
            else:
                mix[sym] = trend[sym]
        signal_rebal = mix
    elif variant.startswith("F"):
        L = variant[1:] if variant[1:] != "combo" else "combo"
        L = int(L) if L != "combo" else "combo"
        trend = trend_signals[L]
        filt = trend.copy()
        for sym in close_p.columns:
            if config[sym]["type"] == "fx":
                c_sign = carry_signo[sym]
                t_sign = trend[sym]
                mask = (c_sign == 0) | (np.sign(t_sign) == np.sign(c_sign))
                filt[sym] = np.where(mask, t_sign, 0.0)
            else:
                filt[sym] = trend[sym]
        signal_rebal = filt

    # Volatilidad 60d en rebalances
    vol_60 = ret.rolling(60).std() * np.sqrt(252)
    vol_rebal = vol_60.loc[rebal_dates]

    # Pesos en rebalances
    weight_rebal = pd.DataFrame(0.0, index=rebal_dates, columns=close_p.columns)
    for dt in rebal_dates:
        sig = signal_rebal.loc[dt]
        vol = vol_rebal.loc[dt]
        price_valid = close_p.loc[dt].notna()
        vol_valid = vol.notna() & (vol > 0)
        sig = sig.fillna(0.0)
        active = price_valid & vol_valid & (sig != 0) & activo.loc[dt]
        N = active.sum()
        if N > 0:
            factor = 0.10 / np.sqrt(N)
            w = sig * factor / vol
            w = w.clip(-3, 3)
            weight_rebal.loc[dt, active] = w[active]

    # Expandir pesos a diario (rigen desde el día siguiente al rebalance)
    weight_daily = weight_rebal.reindex(close_p.index).ffill()
    w_prev = weight_daily.shift(1).fillna(0.0)

    # Financiación diaria según signo del peso previo
    fin_daily = pd.DataFrame(0.0, index=close_p.index, columns=close_p.columns)
    for sym in close_p.columns:
        wp = w_prev[sym]
        fin_daily[sym] = np.where(wp > 0, fin_long[sym], np.where(wp < 0, fin_short[sym], 0.0))

    # Retorno bruto (precio + financiación)
    gross_ret = (ret + fin_daily) * w_prev
    port_gross = gross_ret.sum(axis=1)

    # Costos de transacción (cambio de peso en rebalance, cobrado al día siguiente)
    half_spread_pct = (spread_p / 2) / close_p
    weight_change = (weight_daily - weight_daily.shift(1)).abs()
    cost_daily = (weight_change * half_spread_pct * cost_factor).sum(axis=1)

    # Retorno neto
    port_net = port_gross - cost_daily

    # Retorno solo precio (para sharpe bruto)
    port_price_only = (ret * w_prev).sum(axis=1)

    # Recorte al periodo pedido (revision: ver arriba)
    per = slice(period_start, period_end)
    rebal_dates = rebal_dates[(rebal_dates >= pd.Timestamp(period_start)) & (rebal_dates <= pd.Timestamp(period_end))]
    signal_rebal = signal_rebal.loc[rebal_dates]
    # Apuestas: rebalances con algun cambio de peso (las entradas del mismo dia cuentan como una)
    apuestas = (weight_rebal.loc[rebal_dates].diff().abs().sum(axis=1) > 0).sum()

    return {
        "net_ret": port_net.loc[per],
        "gross_ret": port_gross.loc[per],
        "price_ret": port_price_only.loc[per],
        "weights": weight_daily.loc[per],
        "signal_rebal": signal_rebal,
        "rebal_dates": rebal_dates,
        "close": close_p.loc[per],
        "spread_price": spread_p,
        "config": config,
        "apuestas": int(apuestas)
    }

# ============================================================
# EVALUACIÓN Y MÉTRICAS
# ============================================================
def evaluar(ret_diario: pd.Series, apuestas: int = 0) -> Dict:
    ret = ret_diario.dropna()
    if len(ret) < 2:
        return {}
    ann_ret = ret.mean() * 252
    ann_vol = ret.std() * np.sqrt(252)
    sharpe = ann_ret / ann_vol if ann_vol > 0 else 0
    years = len(ret) / 252
    t_stat = sharpe * np.sqrt(years) if years > 0 else 0
    cum = (1 + ret).cumprod()
    dd = (cum / cum.cummax() - 1).min()
    return {
        "retorno_anual": ann_ret,
        "vol_anual": ann_vol,
        "sharpe": sharpe,
        "t": t_stat,
        "max_caida": dd,
        "n_dias": len(ret),
        "apuestas": apuestas
    }

def sharpe_deflactado(sr_anual: float, n_variantes: int, sr_variantes_anuales: List[float],
                      n_obs_dias: int, asimetria: float, curtosis: float) -> float:
    sr_d = sr_anual / np.sqrt(252)
    sr_vars_d = np.array(sr_variantes_anuales) / np.sqrt(252)
    V = np.var(sr_vars_d, ddof=1)
    if V <= 0:
        return 1.0
    gamma = 0.5772156649
    N = n_variantes
    Z = NormalDist().inv_cdf
    try:
        term1 = (1 - gamma) * Z(1 - 1/N)
        term2 = gamma * Z(1 - 1/(N * np.e))
        SR0 = np.sqrt(V) * (term1 + term2)
    except Exception:
        return 0.0
    T = n_obs_dias
    denom = np.sqrt(max(1e-12, 1 - asimetria * sr_d + (curtosis - 1)/4 * sr_d**2))
    z_score = (sr_d - SR0) * np.sqrt(max(1, T - 1)) / denom
    return NormalDist().cdf(z_score)

# ============================================================
# CAPITAL MÍNIMO OPERABLE
# ============================================================
def calculate_min_capital(weights: pd.DataFrame, close: pd.DataFrame, config: Dict, rebal_dates: pd.DatetimeIndex) -> Tuple[float, float]:
    usd_pairs = {"EURUSD", "GBPUSD", "AUDUSD"}
    px_usd = {p: close[p] for p in usd_pairs if p in close.columns}

    max_cap_per_rebal = []
    for dt in rebal_dates:
        if dt not in weights.index:
            continue
        w = weights.loc[dt]
        open_pos = w[w != 0]
        if open_pos.empty:
            max_cap_per_rebal.append(0.0)
            continue
        caps = []
        for sym, weight in open_pos.items():
            if sym not in config: continue
            cfg = config[sym]
            lot_min = cfg["min_lot"]
            contract = cfg["contract"]
            typ = cfg["type"]
            price = close.loc[dt, sym] if sym in close.columns and dt in close.index else np.nan
            if np.isnan(price): continue

            price_usd = 1.0
            if typ == "fx":
                base, quote = cfg["base"], cfg["quote"]
                if base == "USD":
                    price_usd = 1.0
                elif quote == "USD":
                    price_usd = price
                else:
                    base_usd = f"{base}USD"
                    if base_usd in px_usd and dt in px_usd[base_usd].index:
                        price_usd = px_usd[base_usd].loc[dt]
                    else:
                        continue
            elif typ in ("metal", "index"):
                price_usd = price

            if np.isnan(price_usd): continue
            notional_usd = lot_min * contract * price_usd
            caps.append(notional_usd / abs(weight))
        max_cap_per_rebal.append(max(caps) if caps else 0.0)

    if not max_cap_per_rebal:
        return 0.0, 0.0
    return float(np.median(max_cap_per_rebal)), float(np.max(max_cap_per_rebal))

# ============================================================
# MAIN
# ============================================================
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--abrir-sellado", action="store_true")
    args = parser.parse_args()

    print("Cargando datos...")
    symbols = list(SYMBOLS_CONFIG.keys())
    close, spread_pts, points = load_prices(ZIP_PATH, symbols, START_DATE, FULL_END)
    rates = load_rates(RATES_PATH, START_DATE, FULL_END)
    spread_price = spread_pts.median() * pd.Series(points)
    spread_price = spread_price.reindex(close.columns).fillna(0)

    print("Ejecutando desarrollo...")
    dev_results = {}
    for var in VARIANTS:
        print(f"  {var}...", end=" ", flush=True)
        res = run_backtest(var, close, spread_price, points, rates, SYMBOLS_CONFIG, 1.0, START_DATE, DEV_END)
        dev_results[var] = res
        print("OK")

    # Evaluación desarrollo
    evals = {}
    for var, res in dev_results.items():
        ev = evaluar(res["net_ret"], res["apuestas"])
        ev_bruto = evaluar(res["price_ret"])
        # Costos x3
        res_c3 = run_backtest(var, close, spread_price, points, rates, SYMBOLS_CONFIG, 3.0, START_DATE, DEV_END)
        ev_c3 = evaluar(res_c3["net_ret"])
        # 4 tramos
        dates = res["net_ret"].index
        splits = np.array_split(dates, 4)
        tramos_pos = 0
        for seg in splits:
            if len(seg) > 10:
                seg_ret = res["net_ret"].loc[seg[0]:seg[-1]]
                if evaluar(seg_ret).get("sharpe", 0) > 0:
                    tramos_pos += 1
        # Vecinas
        vecinas_ok = True
        if var[0] in "TMF" and var[1:] in ("63", "126", "252", "combo"):    # revision: tambien M y F
            p = var[0]
            neigh = {"63": ["126"], "126": ["63", "252"], "252": ["126", "combo"], "combo": ["252"]}
            for n in [p + k for k in neigh[var[1:]]]:
                if n not in dev_results or evaluar(dev_results[n]["net_ret"]).get("sharpe", 0) <= 0:
                    vecinas_ok = False
                    break
        evals[var] = {
            "sharpe": ev.get("sharpe", 0),
            "sharpe_bruto": ev_bruto.get("sharpe", 0),
            "retorno_anual": ev.get("retorno_anual", 0),
            "max_caida": ev.get("max_caida", 0),
            "t": ev.get("t", 0),
            "apuestas": ev.get("apuestas", 0),
            "sharpe_c3": ev_c3.get("sharpe", 0),
            "tramos_pos": tramos_pos,
            "vecinas_ok": vecinas_ok,
            "n_dias": ev.get("n_dias", 0),
            "skew": res["net_ret"].skew(),
            "kurt": res["net_ret"].kurtosis() + 3.0,   # revision: pandas da curtosis en exceso; la formula usa la normal = 3
        }

    # DSR
    sr_list = [evals[v]["sharpe"] for v in VARIANTS]
    n_obs = evals[VARIANTS[0]]["n_dias"]
    for var in VARIANTS:
        e = evals[var]
        e["dsr"] = sharpe_deflactado(e["sharpe"], len(VARIANTS), sr_list, n_obs, e["skew"], e["kurt"])

    # Filtros
    pasa1 = {v: (evals[v]["sharpe"] >= 0.40 and evals[v]["dsr"] >= 0.95) for v in VARIANTS}
    pasa2 = {v: (evals[v]["sharpe_c3"] > 0 and evals[v]["tramos_pos"] >= 3 and evals[v]["vecinas_ok"]) for v in VARIANTS}
    candidates = [v for v in VARIANTS if pasa1[v] and pasa2[v]]
    best_var = max(candidates, key=lambda v: evals[v]["sharpe"]) if candidates else None

    # Tabla salida
    rows = []
    for v in VARIANTS:
        e = evals[v]
        rows.append([
            v, f"{e['sharpe']:.3f}", f"{e['sharpe_bruto']:.3f}", f"{e['retorno_anual']:.3f}",
            f"{e['max_caida']:.3f}", f"{e['t']:.2f}", f"{e['sharpe_c3']:.3f}",
            f"{e['tramos_pos']}/4", "SI" if e['vecinas_ok'] else "NO",
            f"{e['dsr']:.3f}", "SI" if pasa1[v] else "NO", "SI" if pasa2[v] else "NO"
        ])
    cols = ["Variante", "Sharpe", "Sharpe_Bruto", "Ret_Anual", "Max_DD", "t",
            "Sharpe_C3", "Tramos_Pos", "Vecinas_OK", "DSR", "Pasa1", "Pasa2"]
    df_out = pd.DataFrame(rows, columns=cols)
    print("\n=== DESARROLLO (1999-2021) ===")
    print(df_out.to_string(index=False))
    df_out.to_csv(OUT_CSV, index=False)
    print(f"Guardado en {OUT_CSV}")

    # Capital mínimo mejor variante desarrollo
    target_var = best_var if best_var else max(VARIANTS, key=lambda v: evals[v]["sharpe"])
    res_best = dev_results[target_var]
    med_cap, max_cap = calculate_min_capital(res_best["weights"], res_best["close"], SYMBOLS_CONFIG, res_best["rebal_dates"])
    print(f"\nMejor variante desarrollo: {target_var}")
    print(f"Capital Min Operable (Desarrollo): Mediana={med_cap:,.0f} USD, Max={max_cap:,.0f} USD")

    # Sellado
    if args.abrir_sellado and best_var:
        print(f"\n=== SELLADO (2021-2026) - {best_var} ===")
        res_seal = run_backtest(best_var, close, spread_price, points, rates, SYMBOLS_CONFIG, 1.0, SEAL_START, FULL_END)
        ev_seal = evaluar(res_seal["net_ret"], res_seal["apuestas"])
        print(f"Retorno Anual: {ev_seal.get('retorno_anual', 0):.3f}")
        print(f"Sharpe: {ev_seal.get('sharpe', 0):.3f}")
        print(f"Max Caida: {ev_seal.get('max_caida', 0):.3f}")
        verdict = "PASA" if (ev_seal.get('retorno_anual', 0) > 0 and ev_seal.get('sharpe', 0) >= 0.30) else "NO PASA"
        print(f"Veredicto: {verdict}")
        med_cap_s, max_cap_s = calculate_min_capital(res_seal["weights"], res_seal["close"], SYMBOLS_CONFIG, res_seal["rebal_dates"])
        print(f"Capital Min Operable (Sellado): Mediana={med_cap_s:,.0f} USD, Max={max_cap_s:,.0f} USD")
    elif args.abrir_sellado:
        print("\nNo hay variante ganadora para evaluar en sellado.")

if __name__ == "__main__":
    main()