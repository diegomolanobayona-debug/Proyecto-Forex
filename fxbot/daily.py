"""Ronda 3: reglas de dias y semanas en 24 mercados.

Por que: en movimientos de minutos y horas el costo de operar se come la ventaja (rondas 1 y 2,
y los pares). Una operacion que dura dias busca un movimiento 10 a 50 veces mas grande y paga el
mismo spread, asi que el costo pesa mucho menos.

Como se mide:
  * Un precio por dia y por mercado: el de las 11:00 de Nueva York (hora con casi todo abierto).
  * La decision se toma con los precios hasta ese momento y se ejecuta ahi mismo, pagando medio
    spread mas deslizamiento. La posicion gana o pierde hasta las 11:00 del dia siguiente.
  * Tamano por riesgo: cada mercado apunta a la misma volatilidad (10 % anual), para que el gas
    natural no pese 20 veces mas que un bono.
  * Costos: spread y deslizamiento en cada cambio de posicion, y financiacion por cada noche.
  * Cartera: promedio simple de todos los mercados de la regla.

Reglas: sacadas de estudios publicados, con sus parametros de libro. No se buscan parametros.

Protocolo (fijado antes de correr):
  * Descubrimiento 2005-2013: pasa la regla cuya cartera tenga t neto >= 2,0 y al menos 60 % de
    sus mercados en positivo.
  * Confirmacion 2014 - mayo 2020: solo se abre para las que pasan; confirma con t neto >= 1,65.
  El liston es mas bajo que en la ronda 2 (t 3,0 y 2,0) porque aqui son 9 reglas publicadas y
  fijas, no 32 hipotesis buscadas. Lo que pase es candidata a practica en demo, no una prueba.

    python -m fxbot.daily --data /ruta/fxdata --out resultados/diario.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import RATES
from .data import load_parquet
from .sessions import session_clock

MARK_S = 1080                     # 11:00 NY en el reloj de sesion (minutos desde las 17:00)
TARGET_DAILY = 0.10 / np.sqrt(252)
DISCOVERY_END = "2014-01-01"

# clase, costo de ida y vuelta en pb (spread + 2 deslizamientos), tope de apalancamiento
UNIVERSE = {
    "EUR_USD": ("fx", 1.0, 4), "GBP_USD": ("fx", 1.2, 4), "AUD_USD": ("fx", 2.0, 4), "USD_CAD": ("fx", 1.7, 4),
    "EUR_JPY": ("fx", 1.5, 4), "AUD_JPY": ("fx", 2.6, 4),
    "XAU_USD": ("metal", 2.0, 3),
    "SPX500_USD": ("index", 1.5, 3), "NAS100_USD": ("index", 1.5, 3), "US2000_USD": ("index", 3.0, 3),
    "UK100_GBP": ("index", 2.0, 3), "FR40_EUR": ("index", 2.5, 3), "NL25_EUR": ("index", 3.0, 3),
    "JP225_USD": ("index", 2.5, 3),      # AU200_AUD fuera: solo 78 % de los dias tienen precio a las 11:00 NY
    "WTICO_USD": ("energy", 6.0, 2), "NATGAS_USD": ("energy", 30.0, 1.5),
    "CORN_USD": ("agri", 40.0, 2), "WHEAT_USD": ("agri", 35.0, 2), "SOYBN_USD": ("agri", 25.0, 2),
    "SUGAR_USD": ("agri", 40.0, 2),
    "USB02Y_USD": ("bond", 2.5, 8), "USB10Y_USD": ("bond", 3.0, 6), "DE10YB_EUR": ("bond", 2.5, 6),
    "UK10YB_GBP": ("bond", 3.5, 6),
}
DIV = {"SPX500_USD": 2.0, "NAS100_USD": 1.0, "US2000_USD": 1.3, "UK100_GBP": 3.5, "FR40_EUR": 3.0,
       "NL25_EUR": 3.0, "JP225_USD": 1.8}
INDEX_CCY = {"JP225_USD": "JPY"}                 # el resto usa la moneda del nombre
ASSUMED_COST = {"energy", "agri", "bond"}        # spreads y financiacion supuestos, sin medir


# ------------------------------------------------------------------ datos
def daily_marks(m1: pd.DataFrame, tol: int = 30) -> pd.Series:
    """Precio de las 11:00 NY de cada dia (apertura del primer minuto entre 11:00 y 11:30)."""
    s, _ = session_clock(m1.index)
    ok = (s >= MARK_S) & (s < MARK_S + tol)
    sub = m1.loc[ok, "open"]
    dates = sub.index.tz_convert("America/New_York").tz_localize(None).normalize()
    out = sub.groupby(dates).first()
    out.index.name = "date"
    return out.astype(float)


def load_marks(data_dir: Path, cache: Path | None = None) -> pd.DataFrame:
    if cache is not None and cache.exists():
        return pd.read_parquet(cache)
    cols = {}
    for name in UNIVERSE:
        p = data_dir / f"{name}_M1.parquet"
        if p.exists():
            cols[name] = daily_marks(load_parquet(p))
    df = pd.DataFrame(cols).sort_index()
    df = df[df.index.dayofweek < 5]
    if cache is not None:
        df.to_parquet(cache)
    return df


# Tasa del dolar despues de 2020, aproximada de memoria (para la prueba final con fondos)
USD_AFTER_2020 = {2021: 0.1, 2022: 1.9, 2023: 5.2, 2024: 5.2, 2025: 4.2, 2026: 3.7}


def _rate(ccy: str, years: np.ndarray) -> np.ndarray:
    out = []
    for v in years:
        v = int(v)
        if ccy == "USD" and v in USD_AFTER_2020:
            out.append(USD_AFTER_2020[v])
        else:
            out.append(RATES[ccy][min(max(v, 2005), 2020)])
    return np.array(out)


def financing(name: str, years: np.ndarray, venue: str = "cfd") -> tuple[np.ndarray, np.ndarray]:
    """Costo por noche (largo, corto) como fraccion del valor de la posicion. Negativo = abono.

    venue "cfd": con el recargo del broker minorista. venue "futuros": sin recargo (el costo de
    llevar la posicion es solo la diferencia de tasas; en bonos y materias primas va en el precio).
    """
    klass = UNIVERSE[name][0]
    cfd = venue == "cfd"
    rate = lambda ccy: _rate(ccy, years)                                # noqa: E731
    if klass == "fx":
        base, quote = name.split("_")
        m = 1.0 if cfd else 0.0
        lo, sh = rate(quote) - rate(base) + m, rate(base) - rate(quote) + m
    elif klass == "metal":
        m = 1.5 if cfd else 0.0
        lo, sh = rate("USD") + m, m - rate("USD")
    elif klass == "index":
        m = 2.5 if cfd else 0.0
        r = rate(INDEX_CCY.get(name, name.split("_")[1]))
        lo, sh = r + m - DIV[name], m - r + DIV[name]
    else:                                   # materias primas y bonos: solo el recargo (supuesto)
        lo = sh = np.full(len(years), 2.5 if cfd else 0.0)
    return lo / 100 / 365, sh / 100 / 365


# ------------------------------------------------------------------ reglas (senal entre -1 y 1)
def tsmom(P: pd.Series, L: int) -> pd.Series:
    return np.sign(P / P.shift(L) - 1.0)


def tsmom_combo(P: pd.Series) -> pd.Series:
    return sum(tsmom(P, L) for L in (21, 63, 126, 252)) / 4.0


def sma_cross(P: pd.Series, fast: int = 50, slow: int = 200) -> pd.Series:
    return np.sign(P.rolling(fast).mean() - P.rolling(slow).mean())


def donchian(P: pd.Series, n_in: int = 55, n_out: int = 20) -> pd.Series:
    hi_in, lo_in = P.rolling(n_in).max().shift(1).to_numpy(), P.rolling(n_in).min().shift(1).to_numpy()
    hi_out, lo_out = P.rolling(n_out).max().shift(1).to_numpy(), P.rolling(n_out).min().shift(1).to_numpy()
    p, out, pos = P.to_numpy(), np.zeros(len(P)), 0
    for i in range(len(p)):
        if np.isnan(hi_in[i]):
            continue
        if pos == 1 and p[i] < lo_out[i]:
            pos = 0
        elif pos == -1 and p[i] > hi_out[i]:
            pos = 0
        if pos == 0:
            pos = 1 if p[i] > hi_in[i] else -1 if p[i] < lo_in[i] else 0
        out[i] = pos
    return pd.Series(out, index=P.index)


def rsi(P: pd.Series, n: int = 2) -> pd.Series:
    d = P.diff()
    up, dn = d.clip(lower=0), (-d).clip(lower=0)
    au, ad = up.ewm(alpha=1 / n, adjust=False).mean(), dn.ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + au / ad.replace(0, np.nan))


def rsi2_pullback(P: pd.Series, threshold: float = 10.0, exit_n: int = 5, trend_n: int = 200) -> pd.Series:
    """Connors: con tendencia alcista (sobre la media de 200), comprar la caida fuerte (RSI de 2
    dias bajo 10) y salir cuando el precio supera su media de 5 dias. Solo compras."""
    r, s200, s5 = rsi(P, 2).to_numpy(), P.rolling(trend_n).mean().to_numpy(), P.rolling(exit_n).mean().to_numpy()
    p, out, pos = P.to_numpy(), np.zeros(len(P)), 0
    for i in range(len(p)):
        if np.isnan(s200[i]):
            continue
        if pos == 1 and p[i] > s5[i]:
            pos = 0
        elif pos == 0 and r[i] < threshold and p[i] > s200[i]:
            pos = 1
        out[i] = pos
    return pd.Series(out, index=P.index)


def reversal5(P: pd.Series, enter: float = 1.5, max_hold: int = 10) -> pd.Series:
    """Tras un movimiento de 5 dias mayor a 1,5 desviaciones, apostar a que se devuelve.
    Sale cuando el movimiento de 5 dias cruza cero o a los 10 dias."""
    ret = P.pct_change()
    sig = ret.ewm(span=60, min_periods=40).std()
    z = ((P / P.shift(5) - 1.0) / (sig * np.sqrt(5))).to_numpy()
    out, pos, held = np.zeros(len(P)), 0, 0
    for i in range(len(z)):
        if np.isnan(z[i]):
            continue
        if pos != 0:
            held += 1
            if (pos == 1 and z[i] >= 0) or (pos == -1 and z[i] <= 0) or held >= max_hold:
                pos = 0
        if pos == 0 and abs(z[i]) > enter:
            pos, held = (-1 if z[i] > 0 else 1), 0
        out[i] = pos
    return pd.Series(out, index=P.index)


def turn_of_month(P: pd.Series) -> pd.Series:
    """Comprado desde el penultimo dia habil del mes hasta el tercer dia habil del mes siguiente."""
    idx = P.index
    ym = idx.year * 12 + idx.month
    pos_in_month = pd.Series(1, index=idx).groupby(ym).cumsum().to_numpy()         # 1 = primer dia habil
    from_end = pd.Series(1, index=idx)[::-1].groupby(ym[::-1]).cumsum()[::-1].to_numpy()   # 1 = ultimo
    hold = (from_end <= 2) | (pos_in_month <= 2)       # posicion tomada en estas marcas: dias -2,-1,+1,+2
    return pd.Series(hold.astype(float), index=idx)


def same_month(P: pd.Series, min_years: int = 3) -> pd.Series:
    """Estacionalidad: en cada mes, ir en la direccion en que ese mismo mes rindio en promedio
    en los anos anteriores (solo anos ya pasados)."""
    idx = P.index
    month_end = P.groupby([idx.year, idx.month]).last()
    mret = month_end.pct_change()
    mret.index.names = ["y", "m"]
    table = mret.unstack("m")                                   # filas = ano, columnas = mes
    prior_mean = table.expanding(min_periods=min_years).mean().shift(1)
    sig_month = np.sign(prior_mean).stack(future_stack=True)
    # la senal del mes (y, m) se decide en la ultima marca del mes anterior
    nxt = (idx.year * 12 + idx.month - 1 + 1)
    key = pd.MultiIndex.from_arrays([nxt // 12, nxt % 12 + 1])
    last_of_month = pd.Series(idx.year * 12 + idx.month, index=idx).diff(-1).fillna(0).ne(0).to_numpy()
    target = sig_month.reindex(key).to_numpy()
    out = np.full(len(idx), np.nan)
    out[last_of_month] = np.nan_to_num(target[last_of_month].astype(float))    # sin historia: fuera
    return pd.Series(out, index=idx).ffill().fillna(0.0)


ALL = list(UNIVERSE)
INDICES = [k for k, v in UNIVERSE.items() if v[0] == "index"]
RULES = [
    {"id": "T1", "nombre": "Tendencia de 12 meses", "familia": "tendencia", "universo": ALL, "fn": lambda P: tsmom(P, 252),
     "fuente": "Moskowitz, Ooi y Pedersen (2012), Time series momentum"},
    {"id": "T2", "nombre": "Tendencia de 3 meses", "familia": "tendencia", "universo": ALL, "fn": lambda P: tsmom(P, 63),
     "fuente": "igual, horizonte corto"},
    {"id": "T3", "nombre": "Tendencia combinada (1, 3, 6 y 12 meses)", "familia": "tendencia", "universo": ALL,
     "fn": tsmom_combo, "fuente": "Hurst, Ooi y Pedersen (2017), A century of evidence on trend-following"},
    {"id": "T4", "nombre": "Ruptura de canal 55/20 (tortugas)", "familia": "tendencia", "universo": ALL,
     "fn": donchian, "fuente": "reglas de las Tortugas (Dennis y Eckhardt)"},
    {"id": "T5", "nombre": "Cruce de medias 50/200", "familia": "tendencia", "universo": ALL, "fn": sma_cross,
     "fuente": "regla clasica de cruce de medias"},
    {"id": "M1", "nombre": "Compra de caidas con RSI de 2 dias (indices)", "familia": "reversion", "universo": INDICES,
     "fn": rsi2_pullback, "fuente": "Connors y Alvarez (2009), Short term trading strategies that work"},
    {"id": "M2", "nombre": "Reversion de 5 dias", "familia": "reversion", "universo": ALL, "fn": reversal5,
     "fuente": "reversion de corto plazo (Jegadeesh 1990; Lehmann 1990), adaptada"},
    {"id": "S1", "nombre": "Cambio de mes (indices)", "familia": "calendario", "universo": INDICES, "fn": turn_of_month,
     "fuente": "Ariel (1987); Lakonishok y Smidt (1988)"},
    {"id": "S2", "nombre": "Estacionalidad del mismo mes", "familia": "calendario", "universo": ALL, "fn": same_month,
     "fuente": "Keloharju, Linnainmaa y Nyberg (2016), Return seasonalities"},
]
BENCH = {"id": "B0", "nombre": "Referencia: comprado siempre en todo", "familia": "referencia", "universo": ALL,
         "fn": lambda P: pd.Series(1.0, index=P.index), "fuente": "comparacion"}


# ------------------------------------------------------------------ simulacion de un mercado
def run_instrument(name: str, P: pd.Series, signal: pd.Series, cost_factor: float = 1.0,
                   rebalance_band: float = 0.25, venue: str = "cfd") -> pd.DataFrame:
    """PyG diario (fraccion del capital asignado a este mercado), bruto y neto."""
    P = P.dropna()
    signal = signal.reindex(P.index).fillna(0.0).to_numpy()
    ret = P.pct_change().to_numpy()
    sigma = P.pct_change().ewm(span=60, min_periods=40).std().to_numpy()
    cap = UNIVERSE[name][2]
    one_way = UNIVERSE[name][1] / 2.0 * 1e-4 * cost_factor
    fin_long, fin_short = financing(name, P.index.year.to_numpy(), venue)
    nights = np.concatenate([[1], np.diff(P.index.values).astype("timedelta64[D]").astype(int)])
    n = len(P)
    pos = np.zeros(n)
    w_used = 0.0
    for i in range(n):
        if not np.isfinite(sigma[i]) or sigma[i] <= 0:
            continue
        w = min(TARGET_DAILY / sigma[i], cap)
        prev = pos[i - 1] if i else 0.0
        target_sign = signal[i]
        if target_sign == 0:
            pos[i], w_used = 0.0, 0.0
            continue
        same_dir = prev != 0 and np.sign(prev) == np.sign(target_sign) and w_used > 0
        if same_dir and abs(w / w_used - 1.0) < rebalance_band and abs(abs(prev) / w_used - abs(target_sign)) < 1e-9:
            pos[i] = prev                                    # no se reajusta por cambios chicos de volatilidad
        else:
            w_used = w
            pos[i] = target_sign * w
    prev_pos = np.concatenate([[0.0], pos[:-1]])
    gross = prev_pos * np.nan_to_num(ret)
    trade_cost = np.abs(pos - prev_pos) * one_way            # se paga al operar en la marca i
    fin = np.where(prev_pos > 0, prev_pos * fin_long, -prev_pos * fin_short) * nights * (1.0 if cost_factor > 0 else 0.0)
    net = gross - fin - trade_cost
    return pd.DataFrame({"gross": gross, "net": net, "pos": pos, "turn": np.abs(pos - prev_pos)}, index=P.index)


def stats(x: pd.Series) -> dict:
    x = x.dropna()
    if len(x) < 60 or x.std() == 0:
        return {"dias": int(len(x))}
    sd = x.std(ddof=1)
    k = TARGET_DAILY / sd                                    # reescalado a 10 % de volatilidad anual
    cum = (x * k).cumsum().to_numpy()
    dd = float((np.maximum.accumulate(np.concatenate([[0.0], cum])) [1:] - cum).max())
    return {"dias": int(len(x)), "sharpe": float(x.mean() / sd * np.sqrt(252)),
            "t": float(x.mean() / sd * np.sqrt(len(x))),
            "retorno_anual_al_10pct_vol": float(x.mean() / sd * np.sqrt(252) * 0.10),
            "caida_max_al_10pct_vol": dd}


def run_rule(rule: dict, marks: pd.DataFrame, cost_factor: float = 1.0, start=None, end=None,
             venue: str = "cfd") -> dict:
    per = {}
    for name in rule["universo"]:
        if name not in marks:
            continue
        P = marks[name].dropna()
        per[name] = run_instrument(name, P, rule["fn"](P), cost_factor, venue=venue)
    net = pd.DataFrame({k: v["net"] for k, v in per.items()})
    gross = pd.DataFrame({k: v["gross"] for k, v in per.items()})
    turn = pd.DataFrame({k: v["turn"] for k, v in per.items()})
    pos = pd.DataFrame({k: v["pos"] for k, v in per.items()})
    sl = slice(start, end)
    net, gross, turn, pos = net.loc[sl], gross.loc[sl], turn.loc[sl], pos.loc[sl]
    port_net, port_gross = net.mean(axis=1), gross.mean(axis=1)
    inst = {k: stats(net[k]) for k in net}
    pos_share = float(np.mean([v.get("sharpe", 0) > 0 for v in inst.values()]))
    years = max(1e-9, len(net) / 252)
    trades_year = float(((turn > 0) & (pos != 0)).sum().sum() / years / max(1, net.shape[1]))
    return {"neto": stats(port_net), "bruto": stats(port_gross), "mercados": net.shape[1],
            "mercados_positivos": pos_share, "cambios_por_ano_por_mercado": trades_year,
            "tiempo_en_mercado": float((pos != 0).mean().mean()),
            "por_mercado": {k: {"sharpe": v.get("sharpe"), "t": v.get("t")} for k, v in inst.items()},
            "_serie": port_net}


def evaluate(marks: pd.DataFrame, rules=RULES) -> dict:
    out = {"protocolo": __doc__.split("Protocolo")[1].split("python -m")[0].strip(),
           "mercados": list(marks.columns), "desde": str(marks.index[0].date()), "hasta": str(marks.index[-1].date()),
           "costos_supuestos": sorted(k for k, v in UNIVERSE.items() if v[0] in ASSUMED_COST),
           "reglas": []}
    last_disc = str((pd.Timestamp(DISCOVERY_END) - pd.Timedelta(days=1)).date())
    for rule in list(rules) + [BENCH]:
        d = run_rule(rule, marks, end=last_disc)
        d.pop("_serie")
        res = {k: rule[k] for k in ("id", "nombre", "familia", "fuente")}
        res["descubrimiento"] = d
        passed = (rule["id"] != "B0" and d["neto"].get("t", -9) >= 2.0 and d["mercados_positivos"] >= 0.6)
        res["pasa_descubrimiento"] = bool(passed)
        if passed or rule["id"] == "B0":
            c = run_rule(rule, marks, start=DISCOVERY_END)
            c.pop("_serie")
            res["confirmacion"] = c
            res["confirma"] = bool(passed and c["neto"].get("t", -9) >= 1.65)
            c2 = run_rule(rule, marks, cost_factor=2.0)
            res["todo_el_periodo_costos_x2"] = c2["neto"]
            full = run_rule(rule, marks)
            res["todo_el_periodo"] = {"neto": full["neto"], "bruto": full["bruto"]}
        out["reglas"].append(res)
        n, b = d["neto"], d["bruto"]
        print(f"{rule['id']} {rule['nombre'][:42]:42s} bruto S {b.get('sharpe', float('nan')):+.2f} | neto S "
              f"{n.get('sharpe', float('nan')):+.2f} t {n.get('t', float('nan')):+.2f} | mercados + "
              f"{d['mercados_positivos']:.0%} | {'PASA' if passed else 'no pasa'}"
              + (f" -> confirmacion S {res['confirmacion']['neto'].get('sharpe', float('nan')):+.2f} "
                 f"t {res['confirmacion']['neto'].get('t', float('nan')):+.2f}" if "confirmacion" in res else ""),
              flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="diario.json")
    ap.add_argument("--cache", default=None)
    a = ap.parse_args()
    marks = load_marks(Path(a.data), Path(a.cache) if a.cache else None)
    res = evaluate(marks)
    Path(a.out).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
