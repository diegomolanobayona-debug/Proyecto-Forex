"""Ronda 2: buscador de hipotesis de sesion y de dias.

La ronda 1 mostro que en operaciones de minutos el spread se come la ventaja. Aqui cada
operacion dura una sesion completa o varios dias, asi el mismo spread se reparte en mas
recorrido. No hay objetivos ni stops: se entra y se sale a horas fijas.

Protocolo para no enganarse:
  * DESCUBRIMIENTO (hasta 2013): se prueban todas las hipotesis. El sentido de cada una
    (continuar o devolverse) se aprende aqui y queda congelado.
  * CONFIRMACION (2014 en adelante): solo se abre para las que pasan descubrimiento, una vez.
  * Lo que venga despues de mayo de 2020 no se ha tocado: es la prueba final.

Unidad: R = el movimiento tipico de un dia de ese instrumento (volatilidad diaria reciente).

    python -m fxbot.screen --data <carpeta_parquet> --out <carpeta_salida>
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import asset_class, half_spread_at, slippage_at, swap_per_night
from .data import load_parquet
from .sessions import session_clock

MARK_STEP = 30
N_MARKS = 1440 // MARK_STEP
SPLIT_YEAR = 2014            # confirmacion = desde este ano
T_DISCOVERY = 3.0            # umbral exigente: se prueban ~30 hipotesis a la vez
T_CONFIRM = 2.0
MIN_SHARE = 0.6              # fraccion de instrumentos que deben dar positivo

FX_REAL = ["EUR_USD", "GBP_USD", "AUD_USD", "USD_CAD", "EUR_JPY", "AUD_JPY", "XAU_USD"]
FX_CROSSES = {              # nombre: (numerador, denominador | None, multiplicador | None)
    "EUR_GBP": ("EUR_USD", "GBP_USD", None), "EUR_AUD": ("EUR_USD", "AUD_USD", None),
    "GBP_AUD": ("GBP_USD", "AUD_USD", None), "EUR_CAD": ("EUR_USD", None, "USD_CAD"),
    "GBP_CAD": ("GBP_USD", None, "USD_CAD"), "AUD_CAD": ("AUD_USD", None, "USD_CAD"),
}
INDICES = ["SPX500_USD", "NAS100_USD"]


def k(hhmm: str) -> int:
    """Indice de la marca de 30 min para una hora de Nueva York 'HH:MM'."""
    h, m = hhmm.split(":")
    return ((int(h) * 60 + int(m) - 17 * 60) % 1440) // MARK_STEP


K19, K02, K07, K0930, K10, K11, K15, K1530, K16 = (k(x) for x in
                                                   ("19:00", "02:00", "07:00", "09:30", "10:00", "11:00",
                                                    "15:00", "15:30", "16:00"))


# --------------------------------------------------------------------------------------
# Tabla diaria: precio en cada marca de 30 minutos
# --------------------------------------------------------------------------------------
def mark_prices(m1: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (dias, P) con P[d, j] = apertura del primer minuto en o despues de la marca j.

    Queda NaN si no hay dato dentro de los 10 minutos siguientes a la marca.
    """
    s, day = session_clock(m1.index)
    o = m1["open"].to_numpy()
    cuts = np.flatnonzero(np.diff(day)) + 1
    starts = np.concatenate(([0], cuts))
    ends = np.concatenate((cuts, [len(day)]))
    marks = np.arange(N_MARKS) * MARK_STEP
    P = np.full((len(starts), N_MARKS), np.nan)
    for r, (a, b) in enumerate(zip(starts, ends)):
        idx = a + np.searchsorted(s[a:b], marks, side="left")
        ok = idx < b
        ok[ok] &= s[idx[ok]] < marks[ok] + 10
        P[r, ok] = o[idx[ok]]
    return day[starts].astype(np.int64), P


@dataclass
class Inst:
    name: str
    days: np.ndarray
    P: np.ndarray
    klass: str = ""
    HS: np.ndarray = field(default=None, repr=False)
    SL: np.ndarray = field(default=None, repr=False)
    sigma: np.ndarray = field(default=None, repr=False)
    year: np.ndarray = field(default=None, repr=False)
    swap_long: np.ndarray = field(default=None, repr=False)
    swap_short: np.ndarray = field(default=None, repr=False)

    def finalize(self, cost_factor: float = 1.0, venue: str = "cfd") -> "Inst":
        self.klass = asset_class(self.name)
        s_marks = (np.arange(N_MARKS) * MARK_STEP)[None, :] * np.ones((len(self.days), 1))
        self.HS = half_spread_at(self.name, s_marks, self.P, cost_factor, venue)
        self.SL = slippage_at(self.name, self.P, venue) * (1.0 if cost_factor > 0 else 0.0)
        c = pd.Series(self.P[:, K16])
        # volatilidad diaria conocida ANTES de que empiece el dia: usa cierres hasta el dia anterior
        self.sigma = (1.25 * c.diff().abs().rolling(20, min_periods=15).mean().shift(1)).to_numpy()
        self.year = (pd.Timestamp("1970-01-01") + pd.to_timedelta(self.days, unit="D")).year.to_numpy()
        ref = c.ffill().to_numpy()
        self.swap_long, self.swap_short = swap_per_night(self.name, self.year, ref, venue)
        if cost_factor == 0:
            self.swap_long, self.swap_short = self.swap_long * 0, self.swap_short * 0
        return self


_RAW_CACHE: dict = {}


def load_universe(data_dir: Path, cost_factor: float = 1.0, end: str | None = None,
                  venue: str = "cfd") -> dict[str, list[Inst]]:
    raw = {}
    for name in FX_REAL + INDICES:
        path = data_dir / f"{name}_M1.parquet"
        if path.exists():
            key = (str(path), end)
            if key not in _RAW_CACHE:
                _RAW_CACHE[key] = mark_prices(load_parquet(path, end=end))
            raw[name] = _RAW_CACHE[key]
    fx = [Inst(n, *raw[n]) for n in FX_REAL if n in raw]
    for name, (num, den, mul) in FX_CROSSES.items():
        other = den or mul
        if num not in raw or other not in raw:
            continue
        d1, p1 = raw[num]
        d2, p2 = raw[other]
        common, i1, i2 = np.intersect1d(d1, d2, return_indices=True)
        fx.append(Inst(name, common, p1[i1] / p2[i2] if den else p1[i1] * p2[i2]))
    idx = [Inst(n, *raw[n]) for n in INDICES if n in raw]
    return {"fx": [i.finalize(cost_factor, venue) for i in fx],
            "indices": [i.finalize(cost_factor, venue) for i in idx]}


# --------------------------------------------------------------------------------------
# Operaciones de entrada y salida a hora fija
# --------------------------------------------------------------------------------------
def _frame(inst: Inst, rows_in, k_in, rows_out, k_out, sraw) -> pd.DataFrame:
    """Operaciones candidatas: movimiento bruto, costos por lado y volatilidad de referencia."""
    rows_in, rows_out = np.asarray(rows_in), np.asarray(rows_out)
    n = len(inst.days)
    ok = (rows_in >= 0) & (rows_out < n) & (rows_in < n) & (rows_out >= 0)
    rows_in, rows_out, sraw = rows_in[ok], rows_out[ok], np.asarray(sraw, dtype=float)[ok]
    pin, pout = inst.P[rows_in, k_in], inst.P[rows_out, k_out]
    tc = inst.HS[rows_in, k_in] + inst.HS[rows_out, k_out] + inst.SL[rows_in, k_in] + inst.SL[rows_out, k_out]
    nights = (inst.days[rows_out] - inst.days[rows_in]).clip(min=0)
    sig = inst.sigma[rows_in]
    df = pd.DataFrame({
        "day": inst.days[rows_in], "sraw": np.sign(sraw), "move": pout - pin, "pin": pin,
        "cost_long": tc + nights * inst.swap_long[rows_in],
        "cost_short": tc + nights * inst.swap_short[rows_in], "sigma": sig,
    })
    good = np.isfinite(df["move"]) & np.isfinite(df["sigma"]) & (df["sigma"] > 0) & (df["sraw"] != 0) \
        & np.isfinite(df["cost_long"])
    return df[good.to_numpy()].reset_index(drop=True)


def _big(x: np.ndarray) -> np.ndarray:
    """Marca los dias en que |x| supera su desviacion tipica de los 60 dias anteriores."""
    sd = pd.Series(x).rolling(60, min_periods=30).std().shift(1).to_numpy()
    return np.abs(x) >= sd


def session_hyp(inst: Inst, pred, trade, big: bool) -> pd.DataFrame:
    """pred = (off_a, k_a, off_b, k_b); trade = (off_in, k_in, off_out, k_out), filas relativas al dia i."""
    n = len(inst.days)
    i = np.arange(n)

    def px(off, kk):
        r = i + off
        out = np.full(n, np.nan)
        m = (r >= 0) & (r < n)
        out[m] = inst.P[r[m], kk]
        return out

    x = (px(pred[2], pred[3]) - px(pred[0], pred[1])) / inst.sigma
    keep = np.isfinite(x)
    if big:
        keep &= _big(x)
    rows = i[keep]
    return _frame(inst, rows + trade[0], trade[1], rows + trade[2], trade[3], x[keep])


def always_hyp(inst: Inst, trade) -> pd.DataFrame:
    i = np.arange(len(inst.days))
    return _frame(inst, i + trade[0], trade[1], i + trade[2], trade[3], np.ones(len(i)))


def weekly_hyp(inst: Inst) -> pd.DataFrame:
    """Retorno de los 5 dias previos -> mantener toda la semana siguiente."""
    dates = pd.Timestamp("1970-01-01") + pd.to_timedelta(inst.days, unit="D")
    iso = dates.isocalendar()
    wk = (iso["year"].to_numpy().astype(np.int64) * 100 + iso["week"].to_numpy().astype(np.int64))
    first = np.flatnonzero(np.diff(wk, prepend=wk[0] - 1) != 0)
    last = np.concatenate((first[1:] - 1, [len(wk) - 1]))
    c = inst.P[:, K16]
    dec = first - 1
    ok = dec >= 5
    first, last, dec = first[ok], last[ok], dec[ok]
    x = (c[dec] - c[dec - 5]) / inst.sigma[first]
    keep = np.isfinite(x) & (last > first)
    return _frame(inst, first[keep], K19, last[keep], K16, x[keep])


def _daily_position_frame(inst: Inst, pos_raw: np.ndarray) -> pd.DataFrame:
    """Estrategias siempre dentro del mercado: tenencia de 19:00 a 19:00 del dia siguiente.

    El costo de girar la posicion se carga el dia del giro; la financiacion, cada noche.
    """
    n = len(inst.days)
    p19 = inst.P[:, K19]
    move = np.full(n, np.nan)
    move[:-1] = p19[1:] - p19[:-1]
    nights = np.zeros(n)
    nights[:-1] = np.diff(inst.days)
    prev = np.concatenate(([0.0], pos_raw[:-1]))
    prev = np.where(np.isfinite(prev), prev, 0.0)
    turn = np.abs(np.nan_to_num(pos_raw) - prev) * (inst.HS[:, K19] + inst.SL[:, K19])
    df = pd.DataFrame({"day": inst.days, "sraw": pos_raw, "move": move, "pin": p19,
                       "cost_long": turn + nights * inst.swap_long,
                       "cost_short": turn + nights * inst.swap_short, "sigma": inst.sigma})
    good = np.isfinite(df["move"]) & np.isfinite(df["sigma"]) & (df["sigma"] > 0) & np.isfinite(df["sraw"]) \
        & (df["sraw"] != 0) & np.isfinite(df["cost_long"])
    return df[good.to_numpy()].reset_index(drop=True)


def trend_hyp(inst: Inst, lookback: int) -> pd.DataFrame:
    c = pd.Series(inst.P[:, K16]).ffill()
    pos = np.sign((c.shift(1) - c.shift(1 + lookback)).to_numpy())   # usa cierres hasta el dia anterior
    return _daily_position_frame(inst, pos)


def band_hyp(inst: Inst, n: int, kband: float, max_hold: int = 10) -> pd.DataFrame:
    """Banda diaria: al salir de media +- k desviaciones, apostar al regreso hasta cruzar la media."""
    c = pd.Series(inst.P[:, K16]).ffill()
    z = ((c - c.rolling(n).mean()) / c.rolling(n).std(ddof=0)).to_numpy()
    pos = np.zeros(len(z))
    cur, held = 0.0, 0
    for i in range(1, len(z)):
        zi = z[i - 1]                       # decision con el cierre del dia anterior
        if cur != 0:
            held += 1
            if not np.isfinite(zi) or zi * -cur <= 0 or held >= max_hold:
                cur, held = 0.0, 0
        if cur == 0 and np.isfinite(zi) and abs(zi) >= kband:
            cur, held = -np.sign(zi), 0
        pos[i] = cur
    return _daily_position_frame(inst, pos)


# --------------------------------------------------------------------------------------
# Catalogo de hipotesis (fijado antes de correr nada)
# --------------------------------------------------------------------------------------
def catalog() -> list[dict]:
    H = []

    def add(uid, universe, family, title, idea, fn):
        H.append({"id": uid, "universe": universe, "family": family, "title": title, "idea": idea, "fn": fn})

    sess = [
        ("C1", "Asia → Londres", "Lo que hizo Asia (19:00–02:00) predice Londres (02:00–07:00)",
         (0, K19, 0, K02), (0, K02, 0, K07)),
        ("C2", "Londres → mañana de NY", "Lo que hizo Londres (02:00–07:00) predice la mañana de NY (07:00–11:00)",
         (0, K02, 0, K07), (0, K07, 0, K11)),
        ("C3", "Mañana → tarde de NY", "El movimiento hasta el fix de Londres (02:00–11:00) predice la tarde (11:00–16:00)",
         (0, K02, 0, K11), (0, K11, 0, K16)),
        ("C4", "Día → última hora", "El movimiento del día (19:00–15:00) predice la última hora (15:00–16:00)",
         (0, K19, 0, K15), (0, K15, 0, K16)),
        ("C5", "NY → Asia siguiente", "La sesión de NY (07:00–16:00) predice la Asia que sigue (19:00–02:00)",
         (0, K07, 0, K16), (1, K19, 1, K02)),
        ("C6", "Día → día siguiente", "El cambio de un día predice el día siguiente (19:00–16:00)",
         (-1, K16, 0, K16), (1, K19, 1, K16)),
    ]
    for uid, title, idea, pred, trade in sess:
        add(uid + "a", "fx", "Sesión a sesión", title, idea,
            lambda inst, pred=pred, trade=trade: session_hyp(inst, pred, trade, False))
        add(uid + "b", "fx", "Sesión a sesión", title + " (solo movimientos grandes)", idea,
            lambda inst, pred=pred, trade=trade: session_hyp(inst, pred, trade, True))
    add("B1", "fx", "Varios días", "3 días → día siguiente", "El cambio de 3 días predice el día siguiente",
        lambda inst: session_hyp(inst, (-3, K16, 0, K16), (1, K19, 1, K16), False))
    add("B2", "fx", "Varios días", "5 días → día siguiente", "El cambio de 5 días predice el día siguiente",
        lambda inst: session_hyp(inst, (-5, K16, 0, K16), (1, K19, 1, K16), False))
    add("B3", "fx", "Varios días", "Semana → semana siguiente", "El cambio de una semana predice la siguiente",
        weekly_hyp)
    for L in (20, 60, 250):
        add(f"A{L}", "fx", "Tendencia", f"Tendencia de {L} días", f"Seguir (o contrariar) el cambio de los últimos {L} días, siempre dentro del mercado",
            lambda inst, L=L: trend_hyp(inst, L))
    add("E20", "fx", "Banda diaria", "Banda de 20 días, 2 desviaciones", "Al salirse de la banda diaria, apostar al regreso a la media",
        lambda inst: band_hyp(inst, 20, 2.0))
    add("E60", "fx", "Banda diaria", "Banda de 60 días, 1,5 desviaciones", "Al salirse de la banda diaria, apostar al regreso a la media",
        lambda inst: band_hyp(inst, 60, 1.5))

    add("I1", "indices", "Índices intradía", "Día → última media hora", "El movimiento desde el cierre anterior hasta las 15:30 predice la última media hora",
        lambda inst: session_hyp(inst, (-1, K16, 0, K1530), (0, K1530, 0, K16), False))
    add("I2", "indices", "Índices intradía", "Primera media hora → última", "El movimiento desde el cierre anterior hasta las 10:00 predice la última media hora",
        lambda inst: session_hyp(inst, (-1, K16, 0, K10), (0, K1530, 0, K16), False))
    add("I7", "indices", "Índices intradía", "Primera media hora → resto del día", "El movimiento hasta las 10:00 predice de 10:00 a 15:30",
        lambda inst: session_hyp(inst, (-1, K16, 0, K10), (0, K10, 0, K1530), False))
    add("I3", "indices", "Índices día y noche", "La noche (16:00 → 09:30)", "Mantener el índice solo de noche",
        lambda inst: always_hyp(inst, (0, K16, 1, K0930)))
    add("I4", "indices", "Índices día y noche", "El día (09:30 → 16:00)", "Mantener el índice solo en la sesión regular",
        lambda inst: always_hyp(inst, (0, K0930, 0, K16)))
    add("I5a", "indices", "Índices varios días", "Día → día siguiente (cierre a cierre)", "El cambio de un día predice el siguiente",
        lambda inst: session_hyp(inst, (-1, K16, 0, K16), (0, K16, 1, K16), False))
    add("I5b", "indices", "Índices varios días", "Día → día siguiente (solo movimientos grandes)", "El cambio de un día predice el siguiente",
        lambda inst: session_hyp(inst, (-1, K16, 0, K16), (0, K16, 1, K16), True))
    add("I6a", "indices", "Índices intradía", "Hueco de apertura → sesión", "El hueco entre el cierre y la apertura predice la sesión (09:30–16:00)",
        lambda inst: session_hyp(inst, (-1, K16, 0, K0930), (0, K0930, 0, K16), False))
    add("I6b", "indices", "Índices intradía", "Hueco de apertura → sesión (solo huecos grandes)", "El hueco entre el cierre y la apertura predice la sesión (09:30–16:00)",
        lambda inst: session_hyp(inst, (-1, K16, 0, K0930), (0, K0930, 0, K16), True))
    for L in (60, 200):
        add(f"IA{L}", "indices", "Índices tendencia", f"Tendencia de {L} días", f"Seguir (o contrariar) el cambio de los últimos {L} días",
            lambda inst, L=L: trend_hyp(inst, L))
    add("IE20", "indices", "Índices banda", "Banda de 20 días, 2 desviaciones", "Al salirse de la banda diaria, apostar al regreso",
        lambda inst: band_hyp(inst, 20, 2.0))
    return H


# --------------------------------------------------------------------------------------
# Evaluacion
# --------------------------------------------------------------------------------------
def net_r(df: pd.DataFrame, direction: int) -> np.ndarray:
    side = direction * df["sraw"].to_numpy()
    cost = np.where(side > 0, df["cost_long"].to_numpy(), df["cost_short"].to_numpy())
    return (side * df["move"].to_numpy() - cost) / df["sigma"].to_numpy()


def gross_r(df: pd.DataFrame) -> np.ndarray:
    return df["sraw"].to_numpy() * df["move"].to_numpy() / df["sigma"].to_numpy()


def _year(day: np.ndarray) -> np.ndarray:
    return (pd.Timestamp("1970-01-01") + pd.to_timedelta(np.asarray(day), unit="D")).year.to_numpy()


def pooled(frames: dict[str, pd.DataFrame], values: dict[str, np.ndarray]) -> pd.Series:
    """Serie diaria: promedio entre instrumentos de lo ganado ese dia (cartera de pesos iguales)."""
    parts = [pd.Series(values[n], index=frames[n]["day"].to_numpy()) for n in frames if len(frames[n])]
    if not parts:
        return pd.Series(dtype=float)
    return pd.concat(parts).groupby(level=0).mean().sort_index()


def stats(series: pd.Series) -> dict:
    n = int(len(series))
    if n < 30:
        return {"n": n, "mean": None, "t": None, "sharpe": None}
    mu, sd = float(series.mean()), float(series.std(ddof=1))
    years = max((series.index[-1] - series.index[0]) / 365.25, 0.5)
    return {"n": n, "mean": mu, "t": mu / (sd / np.sqrt(n)) if sd > 0 else None,
            "sharpe": mu / sd * np.sqrt(n / years) if sd > 0 else None, "per_year": n / years}


def evaluate(hyp: dict, insts: list[Inst]) -> dict:
    frames = {i.name: hyp["fn"](i) for i in insts}
    disc = {n: f[_year(f["day"]) < SPLIT_YEAR] for n, f in frames.items()}
    # 1) el sentido se aprende en descubrimiento, antes de costos, y queda congelado
    g = pooled(disc, {n: gross_r(f) for n, f in disc.items()})
    direction = 1 if (len(g) == 0 or g.mean() >= 0) else -1
    net = {n: net_r(f, direction) for n, f in disc.items()}
    sd = stats(pooled(disc, net))
    share = float(np.mean([v.mean() > 0 for v in net.values() if len(v) >= 30])) if net else 0.0
    sd.update({"share_positive": share, "gross_mean": float(direction * g.mean()) if len(g) else None,
               "gross_t": abs(stats(g)["t"]) if len(g) >= 30 and stats(g)["t"] is not None else None})
    passed = bool(sd["t"] is not None and sd["t"] >= T_DISCOVERY and share >= MIN_SHARE)
    out = {"id": hyp["id"], "universe": hyp["universe"], "family": hyp["family"], "title": hyp["title"],
           "idea": hyp["idea"], "direction": direction, "instruments": [i.name for i in insts],
           "discovery": sd, "passed_discovery": passed, "confirmation": None, "status": "descartada"}
    if passed:
        # 2) solo ahora se abre el periodo de confirmacion, con el sentido ya fijo
        conf = {n: f[_year(f["day"]) >= SPLIT_YEAR] for n, f in frames.items()}
        cnet = {n: net_r(f, direction) for n, f in conf.items()}
        sc = stats(pooled(conf, cnet))
        cshare = float(np.mean([v.mean() > 0 for v in cnet.values() if len(v) >= 30]))
        sc["share_positive"] = cshare
        ok = bool(sc["t"] is not None and sc["t"] >= T_CONFIRM and cshare > 0.5)
        out["confirmation"] = sc
        out["status"] = "confirmada" if ok else "no confirmada"
        allnet = {n: net_r(f, direction) for n, f in frames.items()}
        ser = pooled(frames, allnet)
        cum = ser.cumsum()
        step = max(1, len(cum) // 400)
        out["curve"] = {"t": [str((pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(d))).date())
                              for d in cum.index[::step]],
                        "cum": cum.to_numpy()[::step].round(3).tolist()}
        out["by_instrument"] = [
            {"name": n, "discovery": float(net[n].mean()) if len(net[n]) else None,
             "confirmation": float(cnet[n].mean()) if len(cnet[n]) else None,
             "n": int(len(allnet[n]))} for n in frames]
        yrs = _year(ser.index.to_numpy())
        out["by_year"] = [{"year": int(y), "total": float(ser[yrs == y].sum()), "n": int((yrs == y).sum())}
                          for y in sorted(set(yrs))]
    return out


# --------------------------------------------------------------------------------------
# Replica de efectos publicados
# --------------------------------------------------------------------------------------
# Estas tres hipotesis no salen de buscar en los datos: estan documentadas en articulos
# academicos con otras muestras. Por eso se revisan aparte, con el sentido fijado por el
# articulo, en los dos periodos y con dos modelos de costo (CFD minorista y futuros micro).
REPLICATION = {
    "I1": "Baltussen, Da, Lammers y Martens (2021), Journal of Financial Economics",
    "I2": "Gao, Han, Li y Zhou (2018), Journal of Financial Economics",
    "I3": "Lou, Polk y Skouras (2019), Journal of Financial Economics, entre otros",
}
VENUES = {"cfd": "CFD minorista", "futures": "Futuros micro"}


def _bps(df: pd.DataFrame, net: bool) -> np.ndarray:
    side = df["sraw"].to_numpy()
    cost = np.where(side > 0, df["cost_long"].to_numpy(), df["cost_short"].to_numpy()) if net else 0.0
    return (side * df["move"].to_numpy() - cost) / df["pin"].to_numpy() * 1e4


def replication(data_dir: Path) -> list[dict]:
    byid = {h["id"]: h for h in catalog()}
    out = []
    for hid, source in REPLICATION.items():
        h = byid[hid]
        entry = {"id": hid, "title": h["title"], "idea": h["idea"], "source": source, "venues": {}}
        for venue, vname in VENUES.items():
            insts = load_universe(data_dir, venue=venue)["indices"]
            frames = {i.name: h["fn"](i) for i in insts}
            res = {"name": vname, "periods": {}}
            for label, mask in (("descubrimiento", lambda y: y < SPLIT_YEAR),
                                ("confirmacion", lambda y: y >= SPLIT_YEAR)):
                sub = {n: f[mask(_year(f["day"]))] for n, f in frames.items()}
                gross = stats(pooled(sub, {n: _bps(f, False) for n, f in sub.items()}))
                net = stats(pooled(sub, {n: _bps(f, True) for n, f in sub.items()}))
                per_inst = {n: float(_bps(f, True).mean()) for n, f in sub.items() if len(f)}
                res["periods"][label] = {
                    "n": net["n"], "per_year": net.get("per_year"),
                    "gross_bps": gross["mean"], "gross_t": gross["t"],
                    "net_bps": net["mean"], "net_t": net["t"], "sharpe": net["sharpe"],
                    "annual_pct": None if net["mean"] is None else net["mean"] * net["per_year"] / 100.0,
                    "by_instrument_bps": per_inst,
                }
            ok = all(pr["net_t"] is not None and pr["net_t"] >= T_CONFIRM
                     and all(v > 0 for v in pr["by_instrument_bps"].values())
                     for pr in res["periods"].values())
            res["replicates"] = bool(ok)
            ser = pooled(frames, {n: _bps(f, True) for n, f in frames.items()})
            yrs = _year(ser.index.to_numpy())
            res["by_year"] = [{"year": int(y), "total_bps": float(ser[yrs == y].sum()),
                               "n": int((yrs == y).sum())} for y in sorted(set(yrs))]
            cum = ser.cumsum()
            step = max(1, len(cum) // 400)
            res["curve"] = {"t": [str((pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(d))).date())
                                  for d in cum.index[::step]],
                            "cum": (cum.to_numpy()[::step] / 100.0).round(3).tolist()}
            entry["venues"][venue] = res
        out.append(entry)
    return out


def run(data_dir: Path, out_dir: Path) -> dict:
    uni = load_universe(data_dir)
    hyps = catalog()
    results = [evaluate(h, uni[h["universe"]]) for h in hyps]
    survivors = [r for r in results if r["passed_discovery"]]
    if survivors:
        # estres de costos para las que pasaron descubrimiento
        for factor, key in ((1.5, "cost_x1_5"), (2.0, "cost_x2")):
            u2 = load_universe(data_dir, cost_factor=factor)
            byid = {h["id"]: h for h in hyps}
            for r in survivors:
                frames = {i.name: byid[r["id"]]["fn"](i) for i in u2[r["universe"]]}
                conf = {n: f[_year(f["day"]) >= SPLIT_YEAR] for n, f in frames.items()}
                r[key] = stats(pooled(conf, {n: net_r(f, r["direction"]) for n, f in conf.items()}))
    first = min(int(i.days[0]) for u in uni.values() for i in u)
    last = max(int(i.days[-1]) for u in uni.values() for i in u)
    out = {
        "protocol": {"split_year": SPLIT_YEAR, "t_discovery": T_DISCOVERY, "t_confirm": T_CONFIRM,
                     "min_share": MIN_SHARE, "n_hypotheses": len(results),
                     "data_start": str((pd.Timestamp("1970-01-01") + pd.Timedelta(days=first)).date()),
                     "data_end": str((pd.Timestamp("1970-01-01") + pd.Timedelta(days=last)).date())},
        "universes": {key: [i.name for i in v] for key, v in uni.items()},
        "hypotheses": results,
        "replication": replication(data_dir),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "screen.json").write_text(json.dumps(out, ensure_ascii=False, default=float))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    res = run(a.data, a.out)
    for r in res["hypotheses"]:
        d = r["discovery"]
        line = f"{r['id']:6s} {r['status']:14s} desc t={d['t'] if d['t'] is None else round(d['t'], 2)}"
        if r["confirmation"]:
            line += f"  conf t={round(r['confirmation']['t'], 2)}"
        print(line, "|", r["title"])
    for r in res["replication"]:
        for v in r["venues"].values():
            d, c = v["periods"]["descubrimiento"], v["periods"]["confirmacion"]
            print(f"{r['id']:4s} {v['name']:14s} desc neto {d['net_bps']:+.2f} pb (t={d['net_t']:.2f})  "
                  f"conf neto {c['net_bps']:+.2f} pb (t={c['net_t']:.2f})  "
                  f"{'REPLICA' if v['replicates'] else 'no replica'} | {r['title']}")


if __name__ == "__main__":
    main()
