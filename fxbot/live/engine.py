"""Motor del bot: cada minuto mira el mercado y decide, con las MISMAS reglas del laboratorio.

No hay una segunda copia de las estrategias: el motor llama a `fxbot.strategies` sobre las
velas que le da el broker y solo actua sobre la senal cuya entrada es justo este minuto.
Por eso lo que opera en vivo es lo mismo que se probo en el simulador (y hay una prueba
automatica que lo comprueba).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from ..costs import CostModel
from ..events import Bars5, day_levels, find_touches
from ..sessions import session_clock
from ..sim import Market, Order, order_levels
from ..strategies import AsiaMeanReversion, SweepReversal
from .broker import Broker
from .journal import Journal, contexts
from .news import Calendar

STRATEGIES = {"barrida_reversion": SweepReversal, "reversion_asia": AsiaMeanReversion}


@dataclass
class EngineConfig:
    pairs: list[str]
    strategies: list[str] = field(default_factory=lambda: ["barrida_reversion", "reversion_asia"])
    risk_pct: float = 0.5                 # % del capital que se arriesga por operacion
    allow_min_lot: bool = True            # si el tamano calculado es menor al minimo, usar el minimo
    buffer_bars: int = 7200               # ~5 dias de velas de 1 minuto
    max_spread_mult: float = 2.5          # no entrar si el spread real supera N veces el normal
    use_real_spread: bool = True          # False en la repeticion historica
    news_before_min: int = 30
    news_after_min: int = 30
    auto_pause: bool = True               # dejar de operar los contextos que pierden de forma repetida
    brakes: str = "registrar"             # "registrar": solo anota; "frenar": deja de abrir
    daily_loss_r: float = 3.0
    max_losing_streak: int = 6
    max_drawdown_r: float = 15.0


def clock(now) -> tuple[int, int]:
    ts = pd.Timestamp(now)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    s, day = session_clock(pd.DatetimeIndex([ts]))
    return int(s[0]), int(day[0])


class Engine:
    def __init__(self, broker: Broker, journal: Journal, cfg: EngineConfig,
                 calendar: Calendar | None = None,
                 on_day_end: Callable[[int], None] | None = None):
        if not broker.is_demo():
            raise RuntimeError("El bot solo opera en cuentas demo.")
        self.broker, self.journal, self.cfg = broker, journal, cfg
        self.calendar = calendar
        self.on_day_end = on_day_end
        self.strats = [STRATEGIES[n]() for n in cfg.strategies]
        self._day: int | None = None
        self._brakes: list[str] = []
        self._brake_kinds: list[str] = []
        self._brakes_logged: set = set()

    # ------------------------------------------------------------------ ciclo de cada minuto
    def step(self) -> None:
        now = self.broker.now()
        s_now, day_now = clock(now)

        changed = self._record_closed()
        if self._day is not None and day_now != self._day and self.on_day_end:
            try:
                self.on_day_end(self._day)
            except Exception as exc:              # el resumen no debe frenar las operaciones
                self.journal.event(now, "error en el resumen diario", repr(exc))
                print("error en el resumen diario (el bot sigue operando):", exc)
        changed = changed or day_now != self._day
        self._day = day_now

        # 1) salidas por hora limite (antes de pensar en entradas nuevas)
        for pos in self.broker.positions():
            plan = self.journal.plan(pos.ticket)
            if plan is None or plan["strategy"] not in self.cfg.strategies:
                continue                              # otras estrategias (indices) manejan su propia salida
            if day_now > plan["plan_day"] or (day_now == plan["plan_day"] and s_now >= plan["plan_s_exit"]):
                tr = self.broker.close(pos.ticket, "time")
                if tr is not None:
                    self.journal.close_trade(tr)
                    changed = True
        changed = self._record_closed() or changed
        if changed:                                   # los frenos solo cambian cuando se cierra algo
            self._brakes = self._brake_state(day_now)
            self._check_brakes(now, day_now)

        # 2) entradas: las senales nacen al cerrar una vela de 5 minutos, asi que solo se mira la
        #    primera vela de 1 minuto que abre en cada tramo de 5 (o despues, si hubo un hueco)
        active = [st for st in self.strats if st.live_window[0] - 5 <= s_now <= st.live_window[1] + 15]
        if not active:
            return
        now_ns = np.datetime64(pd.Timestamp(now).to_datetime64(), "ns")
        boundary = now_ns - (now_ns.astype("int64") % (5 * 60 * 10**9)).astype("timedelta64[ns]")
        for pair in self.cfg.pairs:
            last2 = self.broker.bars(pair, 2)
            if len(last2) == 0:
                continue
            t2 = last2.index.tz_convert("UTC").tz_localize(None).to_numpy().astype("datetime64[ns]")
            if t2[-1] != now_ns or (len(t2) > 1 and t2[-2] >= boundary):
                continue
            self._scan(pair, active, now, s_now, day_now)

    def _scan(self, pair: str, active: list, now, s_now: int, day_now: int) -> None:
        bars = self.broker.bars(pair, self.cfg.buffer_bars)
        if len(bars) < 1500:
            return
        last_ts = bars.index[-1].tz_convert("UTC").tz_localize(None).to_datetime64()
        if last_ts != np.datetime64(pd.Timestamp(now).to_datetime64(), "ns"):
            return                                      # no hay vela nueva de este par en este minuto
        quote = self.broker.quote(pair)
        if quote is None:
            return
        mk = Market.from_frame(pair, bars, CostModel(pair))
        if self.cfg.use_real_spread:
            mk.hs[-1] = (quote.ask - quote.bid) / 2.0
        b5 = Bars5.from_m1(bars)
        touches = None
        last = len(mk.t) - 1
        for st in active:
            if isinstance(st, SweepReversal):
                if touches is None:
                    touches = find_touches(mk, b5, day_levels(mk))
                orders = st.orders(mk, touches) if len(touches) else []
            else:
                orders = st.orders(mk, b5)
            for od in orders:
                if od.i_entry == last:
                    self._consider(pair, st, od, mk, quote, now, s_now, day_now)

    # ------------------------------------------------------------------ decision sobre una senal
    def _consider(self, pair, st, od: Order, mk: Market, quote, now, s_now: int, day_now: int) -> None:
        if self.journal.seen(st.name, pair, now):
            return
        slip = mk.cost.slip_entry_pips * mk.pip
        fill_est = quote.ask + slip if od.side > 0 else quote.bid - slip
        spread_pips = (quote.ask - quote.bid) / mk.pip
        base = dict(ts=now, pair=pair, strategy=st.name, side=od.side, entry=fill_est,
                    spread_pips=spread_pips, meta=od.meta)
        levels = order_levels(od, fill_est)
        if levels is None:
            self.journal.add_signal(decision="descartada", reason="niveles inválidos", **base)
            return
        sl, tp, risk = levels
        base.update(sl=sl, tp=tp, risk_pips=risk / mk.pip)

        normal = 2.0 * float(mk.cost.half_spread(np.array([s_now]))[0]) / mk.pip
        reason = None
        if any(p.pair == pair and p.tag == st.name for p in self.broker.positions()):
            reason = "ya hay una operación abierta de esta estrategia"
        elif normal > 0 and spread_pips > self.cfg.max_spread_mult * normal:
            reason = f"spread alto ({spread_pips:.1f} pips)"
        elif self.calendar is not None and (ev := self.calendar.blocking(
                pair, now, self.cfg.news_before_min, self.cfg.news_after_min)) is not None:
            reason = f"noticia de alto impacto: {ev.currency} {ev.title}"
        elif self.cfg.brakes == "frenar" and self._brakes:
            reason = f"freno activo: {self._brakes[0]}"
        elif self.cfg.auto_pause and (hit := [c for c in contexts(st.name, pair, od.meta)
                                               if c in self.journal.paused()]):
            reason = f"contexto en pausa: {hit[0]}"
        volume = self._size(pair, risk)
        if reason is None and volume is None:
            reason = "el tamaño mínimo arriesga más de lo permitido"
        if reason is not None:
            self.journal.add_signal(decision="omitida", reason=reason, **base)
            return

        pos = self.broker.market_order(pair, od.side, volume, sl, tp, st.name)
        if pos is None:
            why = getattr(self.broker, "last_reject", "") or "el broker no aceptó la orden"
            self.journal.add_signal(decision="rechazada", reason=str(why), **base)
            return
        self.journal.add_signal(decision="tomada", **base)
        self.journal.open_trade(pos, st.name, risk=od.side * (pos.entry - pos.sl), plan_day=day_now,
                                plan_s_exit=int(od.meta.get("s_exit", 1380)), meta=od.meta)

    def _size(self, pair: str, risk_price: float) -> float | None:
        spec = self.broker.spec(pair)
        money = self.broker.equity() * self.cfg.risk_pct / 100.0
        lots = money / (risk_price * spec.money_per_price_unit)
        lots = np.floor(lots / spec.lot_step + 1e-9) * spec.lot_step
        if lots < spec.min_lot:
            if not self.cfg.allow_min_lot:
                return None
            lots = spec.min_lot
        return float(round(min(lots, spec.max_lot), 2))

    # ------------------------------------------------------------------ registro y frenos
    def _record_closed(self) -> bool:
        closed = self.broker.pop_closed()
        for tr in closed:
            self.journal.close_trade(tr)
        return bool(closed)

    def _brake_state(self, day_now: int) -> list[str]:
        """Frenos que estarian activos ahora, medidos en R."""
        df = self.journal.trades("WHERE t_out IS NOT NULL AND r IS NOT NULL")
        self._brake_kinds = []
        if df.empty:
            return []
        out = []
        today = df[df["plan_day"] == day_now]["r"].sum()
        if today <= -self.cfg.daily_loss_r:
            self._brake_kinds.append("dia")
            out.append(f"pérdida del día de {today:.1f} R")
        streak = 0
        for v in df["r"].to_numpy()[::-1]:
            if v < 0:
                streak += 1
            else:
                break
        if streak >= self.cfg.max_losing_streak:
            self._brake_kinds.append("racha")
            out.append(f"{streak} pérdidas seguidas")
        cum = df["r"].cumsum().to_numpy()
        dd = float(np.maximum.accumulate(np.concatenate(([0.0], cum)))[-1] - cum[-1])
        if dd >= self.cfg.max_drawdown_r:
            self._brake_kinds.append("caida")
            out.append(f"caída acumulada de {dd:.1f} R")
        return out

    def _check_brakes(self, now, day_now: int) -> None:
        for kind, msg in zip(self._brake_kinds, self._brakes):
            key = (day_now, kind)
            if key in self._brakes_logged:
                continue
            self._brakes_logged.add(key)
            verb = "freno activado" if self.cfg.brakes == "frenar" else "freno que se habría activado"
            self.journal.event(now, verb, msg)
