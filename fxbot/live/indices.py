"""Compra de caidas en indices de EE. UU. (la candidata de la ronda 3).

Una vez al dia, a las 15:55 de Nueva York (5 minutos antes del cierre de la bolsa):
  * Si no hay posicion: comprar si el indice esta sobre su media de 200 dias y el RSI de 2 dias
    esta bajo 10 (caida fuerte de dos o tres dias).
  * Si hay posicion: venderla si el precio supera su media de 5 dias (el rebote).
Las medias y el RSI usan los cierres de dias anteriores mas el precio de este momento, igual que
en el laboratorio (`fxbot.daily.rsi2_pullback`); hay una prueba que comprueba que deciden igual.

Agregados para operar en vivo:
  * Stop de emergencia guardado en el broker, por defecto 10 % bajo la entrada. En el
    laboratorio (460 operaciones, 2005-2026) se habria activado 8 veces y bajo el resultado medio
    de +0,41 % a +0,36 % por operacion, a cambio de que ninguna pierda mas del 10 %.
  * Tamano: un porcentaje del capital en valor de la posicion (por defecto 50 %).
  * Salida de seguridad a los 28 dias (en 21 anos ninguna operacion duro tanto).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..daily import rsi
from .engine import clock
from .journal import Journal

NAME = "caidas_indices"
CHECK_S = (1375, 1380)              # 15:55-15:59 NY en el reloj de sesion
MAX_DAYS = 28


def decide(closes: pd.Series | np.ndarray, price_now: float, in_position: bool,
           threshold: float = 10.0, exit_n: int = 5, trend_n: int = 200) -> str | None:
    """'comprar', 'vender' o None. `closes`: cierres de los dias anteriores, en orden."""
    P = np.append(np.asarray(closes, dtype=float), float(price_now))
    if len(P) < trend_n + 5 or not np.all(np.isfinite(P[-trend_n:])):
        return None
    if in_position:
        return "vender" if P[-1] > P[-exit_n:].mean() else None
    r = float(rsi(pd.Series(P), 2).iloc[-1])
    return "comprar" if (r < threshold and P[-1] > P[-trend_n:].mean()) else None


class IndexDips:
    def __init__(self, broker, journal: Journal, pairs: list[str], exposure_pct: float = 50.0,
                 stop_pct: float = 10.0, notify=None):
        self.broker, self.journal, self.pairs = broker, journal, list(pairs)
        self.exposure_pct, self.stop_pct = float(exposure_pct), float(stop_pct)
        self.notify = notify or (lambda title, text: None)     # alerta al celular (ntfy), si esta configurada
        self._done: set[int] = set()

    def _size(self, pair: str, price: float) -> float:
        """Lotes para la exposicion pedida. 0 si ni el lote minimo cabe (parche 0.4.2: antes se forzaba el
        lote minimo y con ~925 USD el 50 % pedido se volvia ~80 %)."""
        spec = self.broker.spec(pair)
        money = self.broker.equity() * self.exposure_pct / 100.0
        lots = money / (price * spec.money_per_price_unit)
        lots = np.floor(lots / spec.lot_step + 1e-9) * spec.lot_step
        if lots + 1e-9 < spec.min_lot:
            return 0.0
        return float(round(min(lots, spec.max_lot), 2))

    def step(self, now) -> None:
        """Se revisa de 15:55 a 15:58 NY. Si falta el precio, hay un error o el broker rechaza la orden, se
        reintenta el minuto siguiente; en el ultimo minuto queda anotado el motivo y llega una alerta."""
        s_now, day = clock(now)
        if not (CHECK_S[0] <= s_now < CHECK_S[1]) or day in self._done:
            return
        ny = pd.Timestamp(now).tz_localize("UTC").tz_convert("America/New_York")
        if ny.dayofweek >= 5:
            return
        mark = (ny.normalize() + pd.Timedelta(hours=15, minutes=55)).tz_convert("UTC").tz_localize(None)
        last = s_now >= CHECK_S[1] - 1
        for pair in self.pairs:
            if self.journal.seen(NAME, pair, mark):
                continue
            try:
                self._one(pair, mark, day, last)
            except Exception as exc:                           # un error no debe perder la senal del dia
                self._fallo(pair, mark, last, f"error: {exc!r}")
        if last or all(self.journal.seen(NAME, p, mark) for p in self.pairs):
            self._done.add(day)

    def _fallo(self, pair: str, mark, last: bool, why: str, **kw) -> None:
        if not last:
            self.journal.event(mark, "aviso", f"{NAME} {pair}: {why}; se reintenta el minuto siguiente")
            return
        estado = "rechazada" if kw.get("sl") is not None else "omitida"
        self.journal.add_signal(mark, pair, NAME, kw.pop("side", 0), estado, why, **kw)
        self.notify(f"fxbot: compra de caidas {estado}", f"{pair}: {why}")

    def _one(self, pair: str, mark, day: int, last: bool = True) -> None:
        q = self.broker.quote(pair)
        closes = self.broker.daily_closes(pair)
        if q is None or len(closes) < 205:
            self._fallo(pair, mark, last, "sin precio" if q is None else
                        f"sin historia diaria suficiente ({len(closes)} dias)")
            return
        price = (q.bid + q.ask) / 2.0
        mine = [p for p in self.broker.positions() if p.pair == pair and p.tag == NAME]
        old = [p for p in mine if (np.datetime64(mark, "ns") - np.datetime64(p.t_in, "ns")) > np.timedelta64(MAX_DAYS, "D")]
        for p in old:                                          # salida de seguridad
            tr = self.broker.close(p.ticket, "time")
            if tr is not None:
                self.journal.close_trade(tr)
        mine = [p for p in mine if p not in old]
        action = decide(closes.to_numpy(), price, bool(mine))
        meta = {"precio": price, "dias_historia": int(len(closes))}
        if action == "vender":
            for p in mine:
                tr = self.broker.close(p.ticket, "regla")
                if tr is not None:
                    self.journal.close_trade(tr)
            self.journal.add_signal(mark, pair, NAME, -1, "tomada", "rebote: cierre de la compra", entry=price, meta=meta)
        elif action == "comprar":
            volume = self._size(pair, q.ask)
            if volume <= 0:
                spec = self.broker.spec(pair)
                minimo = q.ask * spec.money_per_price_unit * spec.min_lot
                tope = self.broker.equity() * self.exposure_pct / 100.0
                self.journal.add_signal(mark, pair, NAME, 1, "omitida",
                                        f"el lote minimo vale {minimo:,.0f} y la exposicion maxima es {tope:,.0f}",
                                        entry=q.ask, meta=meta)
                self.notify("fxbot: compra de caidas omitida", f"{pair}: senal de compra, pero el lote minimo "
                            f"({minimo:,.0f}) supera la exposicion maxima ({tope:,.0f})")
                return
            sl = q.ask * (1.0 - self.stop_pct / 100.0)
            tp = q.ask * 3.0                                   # sin objetivo real: sale por la regla
            pos = self.broker.market_order(pair, +1, volume, sl, tp, NAME)
            if pos is None:
                why = getattr(self.broker, "last_reject", "") or "el broker no aceptó la orden"
                self._fallo(pair, mark, last, str(why), side=1, entry=q.ask, sl=sl, meta=meta)
                return
            self.journal.add_signal(mark, pair, NAME, 1, "tomada", "caída fuerte con tendencia alcista",
                                    entry=pos.entry, sl=pos.sl, meta=meta)
            self.journal.open_trade(pos, NAME, risk=pos.entry - pos.sl, plan_day=day, plan_s_exit=0,
                                    meta={"indice": pair, **meta})
        else:
            self.journal.add_signal(mark, pair, NAME, 0, "sin señal",
                                    "con posición, sin rebote todavía" if mine else "sin caída fuerte o sin tendencia",
                                    entry=price, meta=meta)
