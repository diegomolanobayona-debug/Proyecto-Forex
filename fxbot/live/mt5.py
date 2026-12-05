"""Conexion con MetaTrader 5. Solo cuentas demo.

El bot se pega a un MetaTrader 5 que ya esta abierto y con la sesion iniciada en la cuenta
demo: no guarda ni pide usuario o contrasena. Antes de cada orden vuelve a comprobar que la
cuenta sea demo; si no lo es, no envia nada.

Dos cosas que hay que saber de MetaTrader:
  * Las velas vienen en la hora del servidor del broker (no en UTC) y a precio de venta (bid).
    Aqui se pasan a UTC y a precio medio, que es como se probaron las reglas.
  * Cada orden lleva su stop y su objetivo. Quedan guardados en el servidor del broker, asi
    que siguen ahi aunque el computador se apague.

Este modulo no se pudo probar contra un MetaTrader real desde donde se escribio (solo corre en
Windows). Esta probado con un doble de pruebas; por eso lo primero que se corre es `--check`,
que solo lee y no envia ordenes.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ..costs import PIP
from .broker import ClosedTrade, Position, Quote, SymbolSpec

MAGIC = 20261114            # numero con el que el bot marca sus propias operaciones
NY_PLUS_7 = "NY+7"          # horario tipico de los brokers: medianoche del servidor = 17:00 Nueva York
INDEX_SYMBOLS = {           # nombres usuales de los indices en los brokers, en orden de preferencia
    "SPX500_USD": ["US500", "SPX500", "US500Cash", "SP500", "US500.cash"],
    "NAS100_USD": ["USTEC", "NAS100", "US100", "USTECH100", "US100.cash"],
}


class NotDemoError(RuntimeError):
    pass


def server_to_utc(epoch_s: np.ndarray, rule) -> pd.DatetimeIndex:
    """Convierte horas del servidor (segundos, como si fueran UTC) a UTC real."""
    naive = pd.to_datetime(np.asarray(epoch_s, dtype="int64"), unit="s")
    if rule == NY_PLUS_7:
        ny = (naive - pd.Timedelta(hours=7)).tz_localize("America/New_York", ambiguous=True,
                                                         nonexistent="shift_forward")
        return ny.tz_convert("UTC")
    return (naive - pd.Timedelta(hours=float(rule))).tz_localize("UTC")


class MT5Broker:
    def __init__(self, mt5=None, symbols: dict[str, str] | None = None, server_offset="auto",
                 deviation_points: int = 20, clock=None):
        if mt5 is None:
            import MetaTrader5 as mt5        # solo existe en Windows
        self.mt5 = mt5
        self._symbols = dict(symbols or {})
        self._offset_cfg = server_offset
        self._rule = None if server_offset == "auto" else server_offset
        self._deviation = deviation_points
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._known: dict[int, Position] = {}
        self._closed: list[ClosedTrade] = []
        self._specs: dict[str, SymbolSpec] = {}
        self.last_reject = ""

    # ------------------------------------------------------------------ conexion
    def connect(self, path: str | None = None) -> None:
        ok = self.mt5.initialize(path) if path else self.mt5.initialize()
        if not ok:
            raise RuntimeError(f"No se pudo conectar con MetaTrader 5: {self.mt5.last_error()}. "
                               "Abre MetaTrader 5 e inicia sesion en la cuenta demo antes de correr el bot.")
        if self.mt5.account_info() is None:
            raise RuntimeError("MetaTrader 5 esta abierto pero sin una cuenta con sesion iniciada.")
        if not self.is_demo():
            raise NotDemoError("La cuenta abierta en MetaTrader 5 no es demo. El bot no opera cuentas reales.")

    def shutdown(self) -> None:
        self.mt5.shutdown()

    def alive(self) -> bool:
        """True si el terminal responde, tiene la cuenta abierta y esta conectado al servidor."""
        try:
            acc, term = self.mt5.account_info(), self.mt5.terminal_info()
        except Exception:
            return False
        return acc is not None and term is not None and bool(getattr(term, "connected", True))

    def reconnect(self, path: str | None = None) -> bool:
        """Cierra y vuelve a abrir la conexion con el terminal. False si todavia no se puede.
        Si la cuenta que aparece no es demo, sigue dando NotDemoError (el bot se detiene)."""
        try:
            self.mt5.shutdown()
        except Exception:
            pass
        try:
            self.connect(path)
        except NotDemoError:
            raise
        except Exception:
            return False
        return self.alive()

    def is_demo(self) -> bool:
        """True si es demo. Sin conexion no se sabe: da ConnectionError (antes decia "no es demo")."""
        acc = self.mt5.account_info()
        if acc is None:
            raise ConnectionError("MetaTrader 5 no responde: no se puede confirmar que la cuenta sea demo "
                                  f"({self.mt5.last_error()})")
        return acc.trade_mode == self.mt5.ACCOUNT_TRADE_MODE_DEMO

    def algo_trading_allowed(self) -> bool:
        info = self.mt5.terminal_info()
        return bool(info is not None and info.trade_allowed)

    def account_summary(self) -> dict:
        acc = self.mt5.account_info()
        hedging = getattr(acc, "margin_mode", None) == getattr(self.mt5, "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING", 2)
        return {"cuenta": acc.login, "servidor": acc.server, "moneda": acc.currency,
                "capital": acc.equity, "demo": self.is_demo(), "trading_algoritmico": self.algo_trading_allowed(),
                "cuenta_tipo_hedge": hedging}

    # ------------------------------------------------------------------ simbolos
    def symbol(self, pair: str) -> str:
        """Nombre del par en este broker (algunos le ponen sufijos: EURUSD.m, EURUSDm...)."""
        if pair in self._symbols:
            return self._symbols[pair]
        base = pair.replace("_", "")
        name = base if self.mt5.symbol_info(base) is not None else None
        for cand in INDEX_SYMBOLS.get(pair, []):
            if name is None and self.mt5.symbol_info(cand) is not None:
                name = cand
        if name is None:
            cands = [s.name for s in (self.mt5.symbols_get(group=f"*{base}*") or [])]
            if not cands:
                raise RuntimeError(f"El broker no tiene un simbolo para {pair}. Ponlo a mano en la configuracion.")
            name = min(cands, key=len)
        info = self.mt5.symbol_info(name)
        if not info.visible:
            self.mt5.symbol_select(name, True)
        self._symbols[pair] = name
        return name

    def _pair(self, symbol: str) -> str | None:
        for pair, sym in self._symbols.items():
            if sym == symbol:
                return pair
        return None

    def spec(self, pair: str) -> SymbolSpec:
        if pair not in self._specs:
            info = self.mt5.symbol_info(self.symbol(pair))
            per_unit = info.trade_tick_value / info.trade_tick_size if info.trade_tick_size else 100_000.0
            self._specs[pair] = SymbolSpec(pair=pair, pip=PIP[pair], min_lot=info.volume_min,
                                           lot_step=info.volume_step, max_lot=info.volume_max,
                                           money_per_price_unit=per_unit)
        return self._specs[pair]

    # ------------------------------------------------------------------ reloj
    def now(self) -> np.datetime64:
        """El minuto actual en UTC (segun el reloj del computador)."""
        return np.datetime64(pd.Timestamp(self._clock()).tz_convert("UTC").tz_localize(None).floor("min"), "ns")

    def detect_offset(self, pair: str):
        """Averigua el horario del servidor comparando la hora del ultimo precio con la hora real.

        Solo sirve con el mercado abierto (precio recien llegado). Devuelve None si no se puede.
        """
        if self._offset_cfg != "auto":
            return self._rule
        tick = self.mt5.symbol_info_tick(self.symbol(pair))
        if tick is None:
            return self._rule
        utc_now = pd.Timestamp(self._clock()).tz_convert("UTC")
        diff_h = (tick.time - utc_now.timestamp()) / 3600.0
        half_hours = round(diff_h * 2) / 2
        if abs(diff_h - half_hours) > 0.1 or abs(half_hours) > 14:
            return self._rule                       # precio viejo (mercado cerrado): no se puede saber
        ny_h = utc_now.tz_convert("America/New_York").utcoffset().total_seconds() / 3600.0
        self._rule = NY_PLUS_7 if half_hours == ny_h + 7 else half_hours
        return self._rule

    def _utc(self, epoch_s) -> pd.DatetimeIndex:
        if self._rule is None:
            raise RuntimeError("Todavia no se conoce el horario del servidor (mercado cerrado). "
                               "Espera a que abra o fija 'desfase_servidor_horas' en la configuracion.")
        return server_to_utc(np.atleast_1d(epoch_s), self._rule)

    # ------------------------------------------------------------------ datos
    def bars(self, pair: str, n: int) -> pd.DataFrame:
        if self._rule is None and self.detect_offset(pair) is None:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        sym = self.symbol(pair)
        rates = self.mt5.copy_rates_from_pos(sym, self.mt5.TIMEFRAME_M1, 0, int(n))
        if rates is None or len(rates) == 0:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        idx = self._utc(rates["time"])
        point = self.mt5.symbol_info(sym).point
        half = rates["spread"].astype(float) * point / 2.0          # de precio de venta a precio medio
        df = pd.DataFrame({"open": rates["open"] + half, "high": rates["high"] + half,
                           "low": rates["low"] + half, "close": rates["close"] + half,
                           "volume": rates["tick_volume"].astype(float)}, index=idx)
        df = df[~df.index.duplicated(keep="last")].sort_index()
        now = pd.Timestamp(self.now()).tz_localize("UTC")
        df = df[df.index <= now]
        if len(df) and df.index[-1] == now:
            # la vela que se esta formando: el bot solo usa su apertura, igual que en el simulador
            op = df["open"].iloc[-1]
            df.iloc[-1, df.columns.get_indexer(["high", "low", "close"])] = op
        return df

    def fresh(self, pair: str) -> bool:
        """True si ya existe la vela de 1 minuto del minuto actual (ya llego el primer precio)."""
        if self._rule is None:
            return False
        rates = self.mt5.copy_rates_from_pos(self.symbol(pair), self.mt5.TIMEFRAME_M1, 0, 1)
        if rates is None or len(rates) == 0:
            return False
        return self._utc(rates["time"][-1:])[0] == pd.Timestamp(self.now()).tz_localize("UTC")

    def daily_closes(self, pair: str, n_days: int = 300) -> pd.Series:
        """Cierre de la bolsa de Nueva York (16:00) de cada dia anterior a hoy, a precio medio.

        Se toma el cierre de la vela de 1 hora que empieza a las 15:00 NY. Indice: fecha de NY.
        """
        empty = pd.Series(dtype=float)
        if self._rule is None and self.detect_offset(pair) is None:
            return empty
        sym = self.symbol(pair)
        rates = self.mt5.copy_rates_from_pos(sym, self.mt5.TIMEFRAME_H1, 0, int(n_days * 24 + 72))
        if rates is None or len(rates) == 0:
            return empty
        idx = self._utc(rates["time"]).tz_convert("America/New_York")
        point = self.mt5.symbol_info(sym).point
        mid = rates["close"] + rates["spread"].astype(float) * point / 2.0
        s = pd.Series(mid, index=idx)
        s = s[s.index.hour == 15]
        dates = s.index.tz_localize(None).normalize()
        s = pd.Series(s.to_numpy(), index=dates)
        today = pd.Timestamp(self.now()).tz_localize("UTC").tz_convert("America/New_York").tz_localize(None).normalize()
        s = s[s.index < today]
        return s.groupby(level=0).last()

    def quote(self, pair: str) -> Quote | None:
        tick = self.mt5.symbol_info_tick(self.symbol(pair))
        if tick is None or tick.bid <= 0 or tick.ask <= 0:
            return None
        return Quote(bid=float(tick.bid), ask=float(tick.ask))

    def equity(self) -> float:
        acc = self.mt5.account_info()
        if acc is None:          # terminal cerrado o desconectado (error del 4 dic 2026)
            raise ConnectionError("MetaTrader 5 no responde: no hay informacion de la cuenta "
                                  f"({self.mt5.last_error()})")
        return float(acc.equity)

    # ------------------------------------------------------------------ posiciones
    def _to_position(self, p) -> Position | None:
        pair = self._pair(p.symbol)
        if pair is None or p.magic != MAGIC:
            return None
        side = 1 if p.type == self.mt5.POSITION_TYPE_BUY else -1
        t_in = self._utc(p.time)[0].tz_localize(None).to_datetime64()
        return Position(int(p.ticket), pair, side, float(p.volume), float(p.price_open), float(p.sl),
                        float(p.tp), t_in, p.comment or "")

    def positions(self) -> list[Position]:
        out = []
        for p in self.mt5.positions_get() or []:
            pos = self._to_position(p)
            if pos is not None:
                out.append(pos)
                self._known[pos.ticket] = pos
        return out

    def adopt(self, tickets: list[int]) -> None:
        """Al reiniciar: retoma operaciones que el bot dejo abiertas (las saca de la bitacora)."""
        open_now = {p.ticket: p for p in self.positions()}
        for t in tickets:
            if t not in open_now and t not in self._known:
                self._known[t] = Position(int(t), "", 0, 0.0, 0.0, 0.0, 0.0, self.now(), "")

    def _filling(self, sym: str) -> list[int]:
        flags = getattr(self.mt5.symbol_info(sym), "filling_mode", 0)
        fok, ioc, ret = self.mt5.ORDER_FILLING_FOK, self.mt5.ORDER_FILLING_IOC, self.mt5.ORDER_FILLING_RETURN
        first = fok if flags & 1 else ioc if flags & 2 else ret
        return [first] + [m for m in (fok, ioc, ret) if m != first]

    def _send(self, request: dict, sym: str):
        """Envia probando los modos de llenado que acepta el broker."""
        result = None
        for mode in self._filling(sym):
            request["type_filling"] = mode
            result = self.mt5.order_send(request)
            if result is None or result.retcode != self.mt5.TRADE_RETCODE_INVALID_FILL:
                break
        return result

    def market_order(self, pair, side, volume, sl, tp, tag) -> Position | None:
        if not self.is_demo():
            raise NotDemoError("La cuenta dejo de ser demo. No se envia la orden.")
        sym = self.symbol(pair)
        info, tick = self.mt5.symbol_info(sym), self.mt5.symbol_info_tick(sym)
        if info is None or tick is None:
            return None
        request = {
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": sym, "volume": float(volume),
            "type": self.mt5.ORDER_TYPE_BUY if side > 0 else self.mt5.ORDER_TYPE_SELL,
            "price": float(tick.ask if side > 0 else tick.bid),
            "sl": round(float(sl), info.digits), "tp": round(float(tp), info.digits),
            "deviation": self._deviation, "magic": MAGIC, "comment": tag[:25],
            "type_time": self.mt5.ORDER_TIME_GTC,
        }
        self.last_reject = ""
        result = self._send(request, sym)
        if result is None or result.retcode != self.mt5.TRADE_RETCODE_DONE:
            self.last_reject = (f"el broker rechazó la orden: {getattr(result, 'retcode', None)} "
                                f"{getattr(result, 'comment', self.mt5.last_error())}")
            return None
        for _ in range(10):                                     # la posicion puede tardar un instante en aparecer
            mine = [p for p in (self.mt5.positions_get(symbol=sym) or [])
                    if p.magic == MAGIC and (p.ticket == result.order or p.comment == tag[:25])]
            if mine:
                break
            time.sleep(0.2)
        else:
            return None
        pos = self._to_position(max(mine, key=lambda p: p.time))
        if pos is None:
            return None
        if pos.sl == 0.0:                                       # nunca dejar una operacion sin stop
            self.close(pos.ticket, "manual")
            self.last_reject = "el broker abrio la operacion sin stop; se cerro de inmediato"
            return None
        self._known[pos.ticket] = pos
        return pos

    def close(self, ticket: int, reason: str = "time") -> ClosedTrade | None:
        if not self.is_demo():
            raise NotDemoError("La cuenta dejo de ser demo. No se envia la orden.")
        found = self.mt5.positions_get(ticket=int(ticket)) or []
        if not found:
            return None
        p = found[0]
        tick = self.mt5.symbol_info_tick(p.symbol)
        if tick is None:
            return None
        buy = p.type == self.mt5.POSITION_TYPE_BUY
        request = {
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": p.symbol, "volume": float(p.volume),
            "type": self.mt5.ORDER_TYPE_SELL if buy else self.mt5.ORDER_TYPE_BUY,
            "position": int(ticket), "price": float(tick.bid if buy else tick.ask),
            "deviation": self._deviation, "magic": MAGIC, "comment": reason[:25],
            "type_time": self.mt5.ORDER_TIME_GTC,
        }
        result = self._send(request, p.symbol)
        if result is None or result.retcode != self.mt5.TRADE_RETCODE_DONE:
            return None
        pos = self._known.pop(int(ticket), None) or self._to_position(p)
        return self._closed_from_history(pos, default_reason=reason, force_reason=reason)

    def _closed_from_history(self, pos: Position, default_reason: str, force_reason: str | None = None):
        deals = []
        for _ in range(10):
            deals = [d for d in (self.mt5.history_deals_get(position=int(pos.ticket)) or [])
                     if d.entry in (self.mt5.DEAL_ENTRY_OUT, self.mt5.DEAL_ENTRY_OUT_BY)]
            if deals:
                break
            time.sleep(0.2)
        if not deals:
            return None
        d = deals[-1]
        all_deals = self.mt5.history_deals_get(position=int(pos.ticket)) or []
        money = float(sum(x.profit + x.swap + x.commission for x in all_deals))
        reason = force_reason or {self.mt5.DEAL_REASON_SL: "sl", self.mt5.DEAL_REASON_TP: "tp"}.get(
            d.reason, default_reason)
        t_out = self._utc(d.time)[0].tz_localize(None).to_datetime64()
        return ClosedTrade(pos.ticket, pos.pair, pos.side, pos.volume, pos.entry, float(d.price), pos.t_in,
                           t_out, money, reason, pos.tag)

    def pop_closed(self) -> list[ClosedTrade]:
        """Operaciones que el broker cerro por su cuenta (stop u objetivo) desde la ultima revision."""
        open_now = {int(p.ticket) for p in (self.mt5.positions_get() or [])}
        for ticket in [t for t in self._known if t not in open_now]:
            tr = self._closed_from_history(self._known[ticket], default_reason="manual")
            if tr is not None:
                self._closed.append(tr)
                del self._known[ticket]
        out, self._closed = self._closed, []
        return out
