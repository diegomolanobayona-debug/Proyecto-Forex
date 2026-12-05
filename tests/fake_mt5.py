"""Doble de pruebas de la libreria MetaTrader5: imita lo justo para probar el conector sin Windows."""
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd


class FakeMT5:
    TIMEFRAME_M1 = 1
    TIMEFRAME_H1 = 16385
    POSITION_TYPE_BUY, POSITION_TYPE_SELL = 0, 1
    ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1
    ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN = 0, 1, 2
    ORDER_TIME_GTC = 0
    DEAL_ENTRY_IN, DEAL_ENTRY_OUT, DEAL_ENTRY_OUT_BY = 0, 1, 3
    DEAL_REASON_EXPERT, DEAL_REASON_SL, DEAL_REASON_TP = 3, 4, 5
    TRADE_ACTION_DEAL = 1
    ACCOUNT_TRADE_MODE_DEMO, ACCOUNT_TRADE_MODE_REAL = 0, 2
    ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2
    TRADE_RETCODE_DONE, TRADE_RETCODE_INVALID_FILL = 10009, 10030

    def __init__(self, m1_utc: pd.DataFrame, now_utc: str, server_hours: float = 2.0, symbol="EURUSD",
                 trade_mode=0, accept_filling=1, drop_sl=False, spread_points=10):
        self.m1, self.server_s = m1_utc, int(server_hours * 3600)
        self.symbol, self.trade_mode, self.accept_filling, self.drop_sl = symbol, trade_mode, accept_filling, drop_sl
        self.point, self.spread_points = 1e-5, spread_points
        self.now = pd.Timestamp(now_utc, tz="UTC")
        self.requests, self._pos, self._deals, self._ticket = [], {}, {}, 1000

    # reloj de prueba
    def clock(self):
        return self.now.to_pydatetime()

    def tick_minutes(self, n=1):
        self.now += pd.Timedelta(minutes=n)

    def _mid(self):
        df = self.m1[self.m1.index <= self.now]
        return float(df["open"].iloc[-1])

    # conexion y cuenta
    def initialize(self, *a, **k): return True
    def shutdown(self): pass
    def last_error(self): return (1, "ok")
    def account_info(self):
        return NS(login=123, server="Demo-Server", currency="USD", equity=1000.0, trade_mode=self.trade_mode,
                  margin_mode=2)
    def terminal_info(self): return NS(trade_allowed=True, connected=True)

    # simbolos y precios
    def symbol_info(self, name):
        if name != self.symbol:
            return None
        return NS(name=name, visible=True, point=self.point, digits=5, volume_min=0.01, volume_step=0.01,
                  volume_max=100.0, trade_tick_value=1.0, trade_tick_size=1e-5, filling_mode=1, trade_stops_level=0)
    def symbols_get(self, group=""): return [NS(name=self.symbol)]
    def symbol_select(self, name, enable=True): return True
    def symbol_info_tick(self, name):
        mid, half = self._mid(), self.spread_points * self.point / 2
        return NS(bid=mid - half, ask=mid + half, time=int(self.now.timestamp()) + self.server_s)

    def copy_rates_from_pos(self, name, tf, start, count):
        df = self.m1[self.m1.index <= self.now]
        if tf == self.TIMEFRAME_H1:
            df = df.resample("60min", label="left", closed="left").agg(
                {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        df = df.iloc[-count:]
        half = self.spread_points * self.point / 2
        out = np.zeros(len(df), dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"),
                                        ("close", "f8"), ("tick_volume", "u8"), ("spread", "i4"),
                                        ("real_volume", "u8")])
        secs = (df.index - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)
        out["time"] = np.asarray(secs, dtype="int64") + self.server_s
        for c in ("open", "high", "low", "close"):
            out[c] = df[c].to_numpy() - half                  # MetaTrader entrega precio de venta (bid)
        out["tick_volume"], out["spread"] = 10, self.spread_points
        return out

    # ordenes
    def order_send(self, req):
        self.requests.append(dict(req))
        if req["type_filling"] != self.accept_filling:
            return NS(retcode=self.TRADE_RETCODE_INVALID_FILL, comment="Unsupported filling mode", order=0)
        t = int(self.now.timestamp()) + self.server_s
        if "position" in req:
            self._close(req["position"], req["price"], self.DEAL_REASON_EXPERT)
            return NS(retcode=self.TRADE_RETCODE_DONE, comment="done", order=0)
        self._ticket += 1
        self._pos[self._ticket] = NS(ticket=self._ticket, symbol=req["symbol"], type=req["type"],
                                     volume=req["volume"], price_open=req["price"],
                                     sl=0.0 if self.drop_sl else req["sl"], tp=req["tp"], time=t,
                                     magic=req["magic"], comment=req["comment"])
        self._deals[self._ticket] = [NS(entry=self.DEAL_ENTRY_IN, price=req["price"], profit=0.0, swap=0.0,
                                        commission=-0.07, time=t, reason=self.DEAL_REASON_EXPERT)]
        return NS(retcode=self.TRADE_RETCODE_DONE, comment="done", order=self._ticket)

    def _close(self, ticket, price, reason):
        p = self._pos.pop(ticket)
        side = 1 if p.type == 0 else -1
        profit = side * (price - p.price_open) * 100_000 * p.volume
        self._deals[ticket].append(NS(entry=self.DEAL_ENTRY_OUT, price=price, profit=profit, swap=0.0,
                                      commission=-0.07, time=int(self.now.timestamp()) + self.server_s,
                                      reason=reason))

    def server_hits_stop(self, ticket):
        self._close(ticket, self._pos[ticket].sl, self.DEAL_REASON_SL)

    def positions_get(self, symbol=None, ticket=None, group=None):
        ps = list(self._pos.values())
        if ticket is not None:
            ps = [p for p in ps if p.ticket == ticket]
        if symbol is not None:
            ps = [p for p in ps if p.symbol == symbol]
        return tuple(ps)

    def history_deals_get(self, position=None, **k):
        return tuple(self._deals.get(position, []))
