"""Estrategias candidatas. Cada una es una HIPOTESIS con reglas fijadas de antemano.

Todas devuelven una lista de `Order`; ninguna mira datos posteriores al momento de la senal.
Los parametros por defecto se escribieron antes de ver resultados y no se ajustaron despues.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .events import M5, Bars5
from .sessions import ASIA, FLAT, LONDON, NY_AM
from .sim import Market, Order, _first_true, to_ns

TEN_MIN = np.timedelta64(10, "m")


def _exit_idx(mk: Market, day: int, s_exit: int) -> int:
    i = mk.first_idx_in_day(day, s_exit)
    return i if i is not None else mk.day_start[int(day)][1] - 1


# --------------------------------------------------------------------------------------
# S1. Barrida de liquidez y reversion (la idea del video)
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class SweepReversal:
    """Tras barrer un nivel y cerrar de vuelta adentro, operar la reversion.

    Stop: mas alla del extremo de la barrida. Objetivo: rr veces el riesgo. Salida 16:00 NY.
    """
    name: str = "barrida_reversion"
    window: tuple[int, int] = (LONDON[0], NY_AM[1])    # 02:00-11:00 NY
    last_entry: int = 1140                             # no entrar despues de 12:00 NY
    rr: float = 2.0
    buffer_pips: float = 1.0
    min_risk_pips: float = 5.0
    max_risk_pips: float = 40.0

    @property
    def live_window(self) -> tuple[int, int]:
        """Tramo del reloj de sesion en el que esta estrategia puede abrir operaciones."""
        return (self.window[0], self.last_entry)

    def orders(self, mk: Market, touches: pd.DataFrame) -> list[Order]:
        out = []
        sw = touches[(touches["kind"] == "sweep")
                     & (touches["s_touch"] >= self.window[0]) & (touches["s_touch"] < self.window[1])]
        for ev in sw.itertuples(index=False):
            t_known = to_ns(ev.t_known)
            i = mk.idx_at_or_after(t_known)
            if i >= len(mk.t) or mk.day[i] != ev.day or mk.s[i] >= self.last_entry:
                continue
            if mk.t[i] - t_known > TEN_MIN:
                continue
            side = -ev.side          # se opera contra la ruptura
            sl = ev.extreme + ev.side * (self.buffer_pips * mk.pip + mk.hs[i])
            est_entry = mk.o[i] + side * mk.hs[i]
            risk = side * (est_entry - sl) / mk.pip
            if not (self.min_risk_pips <= risk <= self.max_risk_pips):
                continue
            out.append(Order(side=side, i_entry=i, i_exit=_exit_idx(mk, ev.day, FLAT), sl=sl,
                             rr=self.rr, tag=self.name,
                             meta={"level": ev.level, "level_price": ev.price,
                                   "extreme": ev.extreme, "s_entry": int(mk.s[i]), "s_exit": FLAT}))
        return out


# --------------------------------------------------------------------------------------
# S2. Ruptura del rango asiatico en Londres
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class LondonBreakout:
    """Ordenes stop a ambos lados del rango asiatico; se toma la primera que se dispare.

    Stop: mitad del rango. Objetivo: rr veces el riesgo (aprox. un rango completo). Salida 16:00 NY.
    """
    name: str = "ruptura_londres"
    window: tuple[int, int] = LONDON
    rr: float = 2.0
    buffer_pips: float = 1.0
    min_range_pips: float = 10.0

    def orders(self, mk: Market, levels: pd.DataFrame) -> list[Order]:
        out = []
        for d, lv in levels.iterrows():
            if not lv["valid"]:
                continue
            ah, al = lv["asia_high"], lv["asia_low"]
            if not (np.isfinite(ah) and np.isfinite(al)) or (ah - al) / mk.pip < self.min_range_pips:
                continue
            a = mk.first_idx_in_day(d, self.window[0])
            b = mk.first_idx_in_day(d, self.window[1])
            if a is None:
                continue
            b = b if b is not None else mk.day_start[int(d)][1]
            if b - a < 30:
                continue
            buy_lvl = ah + self.buffer_pips * mk.pip + mk.hs[a]
            sell_lvl = al - self.buffer_pips * mk.pip - mk.hs[a]
            kb = _first_true((mk.h[a:b] + mk.hs[a:b]) >= buy_lvl)
            ks = _first_true((mk.l[a:b] - mk.hs[a:b]) <= sell_lvl)
            if kb == ks:             # ninguna, o las dos en el mismo minuto (ambiguo)
                continue
            side, k, lvl = (+1, kb, buy_lvl) if kb < ks else (-1, ks, sell_lvl)
            out.append(Order(side=side, i_entry=a + k, i_exit=_exit_idx(mk, d, FLAT),
                             sl=(ah + al) / 2.0, rr=self.rr, stop_level=lvl, tag=self.name,
                             meta={"level": "asia_high" if side > 0 else "asia_low",
                                   "range_pips": (ah - al) / mk.pip, "s_entry": int(mk.s[a + k])}))
        return out


# --------------------------------------------------------------------------------------
# S3. Reversion a la media en la sesion asiatica
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class AsiaMeanReversion:
    """Cuando un cierre de 5 min sale de la banda (media +- k desviaciones), apostar al regreso.

    Objetivo: la media en el momento de la senal. Stop: sl_mult veces la distancia al objetivo.
    Es el perfil de 'gana seguido, gana poco'.
    """
    name: str = "reversion_asia"
    window: tuple[int, int] = (180, ASIA[1])     # 20:00-02:00 NY
    s_exit: int = 600                            # 03:00 NY
    n: int = 20
    k: float = 2.0
    sl_mult: float = 1.5
    min_tp_pips: float = 4.0

    @property
    def live_window(self) -> tuple[int, int]:
        return self.window

    def orders(self, mk: Market, b5: Bars5) -> list[Order]:
        # Media y desviacion calculadas ventana por ventana: el resultado no depende de donde
        # empiece la serie, asi el bot en vivo (que ve 5 dias) decide igual que el simulador.
        ma = np.full(len(b5.c), np.nan)
        sd = np.full(len(b5.c), np.nan)
        if len(b5.c) >= self.n:
            win = np.lib.stride_tricks.sliding_window_view(b5.c, self.n)
            ma[self.n - 1:] = win.mean(axis=1)
            sd[self.n - 1:] = win.std(axis=1)
        z = (b5.c - ma) / np.where(sd > 0, sd, np.nan)
        cand = np.flatnonzero((np.abs(z) >= self.k) & (b5.s >= self.window[0]) & (b5.s < self.window[1]))
        out = []
        for j in cand:
            t_known = b5.t[j] + M5
            i = mk.idx_at_or_after(t_known)
            d = int(b5.day[j])
            if i >= len(mk.t) or mk.day[i] != d or mk.s[i] >= self.window[1]:
                continue
            if mk.t[i] - t_known > TEN_MIN:
                continue
            side = -1 if z[j] > 0 else +1
            est_entry = mk.o[i] + side * mk.hs[i]
            tp_dist = side * (ma[j] - est_entry)
            if tp_dist / mk.pip < self.min_tp_pips:
                continue
            out.append(Order(side=side, i_entry=i, i_exit=_exit_idx(mk, d, self.s_exit),
                             tp=float(ma[j]), sl_dist=self.sl_mult * tp_dist, tag=self.name,
                             meta={"level": "banda", "z": float(z[j]), "s_entry": int(mk.s[i]),
                                   "s_exit": self.s_exit}))
        return out


# --------------------------------------------------------------------------------------
# S4. Deriva horaria (estacionalidad intradia), con reaprendizaje anual
# --------------------------------------------------------------------------------------
def hourly_table(mk: Market, levels: pd.DataFrame) -> pd.DataFrame:
    """Retorno en pips de cada bloque de una hora (0 = 17:00 NY) por dia completo de trading."""
    rows = []
    for d in levels.index[levels["full"].to_numpy()]:
        i0, i1 = mk.day_start[int(d)]
        s = mk.s[i0:i1]
        cut = i0 + np.searchsorted(s, np.arange(0, 1441, 60), side="left")
        cut = np.minimum(cut, i1 - 1)
        px = mk.o[cut]
        px[-1] = mk.c[i1 - 1]
        ret = np.diff(px) / mk.pip
        ok = np.diff(cut) >= 20          # al menos 20 minutos con datos en el bloque
        ret[~ok] = np.nan
        rows.append(ret)
    return pd.DataFrame(rows, index=levels.index[levels["full"].to_numpy()], columns=range(24))


@dataclass(frozen=True)
class HourlyDrift:
    """Opera las horas del dia que historicamente han tenido deriva, reaprendiendo cada ano.

    Para cada ano Y se miran SOLO los `train_years` anteriores: se toman los bloques de una hora
    cuyo retorno medio tiene |t| >= t_min, se unen los bloques contiguos del mismo signo y se
    opera cada tramo si su ganancia esperada supera `cost_mult` veces el costo. No hay objetivo:
    se entra al inicio del tramo y se sale al final. El stop es de emergencia (k_sl desviaciones).
    """
    name: str = "deriva_horaria"
    train_years: int = 5
    t_min: float = 2.5
    cost_mult: float = 2.0
    k_sl: float = 3.0

    def plan_for_year(self, mk: Market, tab: pd.DataFrame, year: int) -> list[dict]:
        yrs = (pd.Timestamp("1970-01-01") + pd.to_timedelta(tab.index.to_numpy(), unit="D")).year
        tr = tab[(yrs >= year - self.train_years) & (yrs < year)]
        if len(tr) < 200 * self.train_years:
            return []
        mu, sd, n = tr.mean(), tr.std(ddof=1), tr.count()
        t = mu / (sd / np.sqrt(n))
        sign = np.where(t.abs() >= self.t_min, np.sign(mu), 0).astype(int)
        plan, h = [], 0
        while h < 24:
            if sign[h] == 0:
                h += 1
                continue
            e = h
            while e + 1 < 24 and sign[e + 1] == sign[h]:
                e += 1
            seg = tr.loc[:, h:e].sum(axis=1, min_count=e - h + 1).dropna()
            s_in, s_out = h * 60, (e + 1) * 60
            ref = np.array([s_in, min(s_out, 1439)])
            cost = float(mk.cost.half_spread(ref).sum() / mk.pip + 2 * mk.cost.slip_entry_pips)
            if len(seg) > 100 and abs(seg.mean()) >= self.cost_mult * cost:
                plan.append({"s_in": s_in, "s_out": s_out, "side": int(sign[h]),
                             "exp_pips": float(seg.mean()), "sd_pips": float(seg.std(ddof=1)),
                             "cost_pips": cost})
            h = e + 1
        return plan

    def orders(self, mk: Market, levels: pd.DataFrame) -> list[Order]:
        tab = hourly_table(mk, levels)
        days = levels.index.to_numpy()
        yrs = (pd.Timestamp("1970-01-01") + pd.to_timedelta(days, unit="D")).year
        out = []
        self_plans = {}
        for year in sorted(set(yrs)):
            plan = self.plan_for_year(mk, tab, int(year))
            self_plans[int(year)] = plan
            if not plan:
                continue
            for d in days[yrs == year]:
                i0, i1 = mk.day_start[int(d)]
                for seg in plan:
                    a = mk.first_idx_in_day(d, seg["s_in"])
                    if a is None or mk.s[a] >= seg["s_in"] + 10:
                        continue
                    b = mk.first_idx_in_day(d, seg["s_out"]) if seg["s_out"] < 1440 else i1 - 1
                    b = b if b is not None else i1 - 1
                    if b - a < 20:
                        continue
                    out.append(Order(side=seg["side"], i_entry=a, i_exit=b,
                                     sl_dist=self.k_sl * seg["sd_pips"] * mk.pip,
                                     tp_dist=10 * seg["sd_pips"] * mk.pip, tag=self.name,
                                     meta={"level": f"h{seg['s_in'] // 60:02d}-{seg['s_out'] // 60:02d}",
                                           "s_entry": int(mk.s[a])}))
        object.__setattr__(self, "_plans", self_plans)
        return out
