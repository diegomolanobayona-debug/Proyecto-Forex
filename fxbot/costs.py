"""Modelo de costos: spread por par y por hora, mas deslizamiento.

Los datos traen precio medio, asi que bid = medio - spread/2 y ask = medio + spread/2.
Los spreads base son promedios publicados para cuentas minoristas sin comision
(EUR/USD ~0,9 pips); `factor` permite estresar el resultado (0,5x, 1x, 1,5x).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

PIP = {"EUR_USD": 1e-4, "GBP_USD": 1e-4, "AUD_USD": 1e-4, "USD_CAD": 1e-4, "USD_JPY": 1e-2,
       "EUR_JPY": 1e-2, "AUD_JPY": 1e-2,
       "EUR_GBP": 1e-4, "EUR_AUD": 1e-4, "EUR_CAD": 1e-4, "GBP_AUD": 1e-4, "GBP_CAD": 1e-4, "AUD_CAD": 1e-4,
       "XAU_USD": 0.1,
       "SPX500_USD": 1.0, "NAS100_USD": 1.0}   # indices: 1 punto

# spread tipico en horas liquidas, en pips (cuentas minoristas sin comision)
BASE_SPREAD_PIPS = {"EUR_USD": 0.9, "GBP_USD": 1.5, "AUD_USD": 1.4, "USD_CAD": 1.8, "USD_JPY": 1.2,
                    "EUR_JPY": 1.8, "AUD_JPY": 2.0,
                    "EUR_GBP": 1.5, "EUR_AUD": 2.5, "EUR_CAD": 2.5, "GBP_AUD": 3.5, "GBP_CAD": 3.5,
                    "AUD_CAD": 2.2,
                    "XAU_USD": 3.0}   # oro: 1 "pip" = 0,10 USD; spread de 0,30 USD

# multiplicador por tramo del reloj de sesion (minutos desde 17:00 NY)
SESSION_MULT = [
    (0, 60, 3.5),       # 17-18 NY: rollover
    (60, 120, 1.8),     # 18-19 NY
    (120, 540, 1.3),    # Asia
    (540, 1380, 1.0),   # Londres y Nueva York
    (1380, 1440, 1.6),  # 16-17 NY: pre-cierre
]

# Oro e indices: el precio cambio mucho entre 2005 y 2020, asi que el spread va en puntos
# basicos del precio (1 pb = 0,01%), calibrado al costo relativo de hoy y redondeado hacia arriba.
BASE_SPREAD_BPS = {"XAU_USD": 1.5, "SPX500_USD": 1.0, "NAS100_USD": 1.0}
SLIP_BPS = 0.25            # deslizamiento por lado para oro e indices

INDEX_SESSION_MULT = [
    (0, 60, 4.0),        # 17-18 NY: cerrado o casi
    (60, 990, 2.0),      # 18:00-09:30 NY: fuera de la sesion de la bolsa
    (990, 1380, 1.0),    # 09:30-16:00 NY: sesion regular
    (1380, 1440, 1.6),   # 16-17 NY
]

# Financiacion nocturna. Tasas de politica aproximadas, promedio anual en %, escritas de memoria:
# sirven para un modelo de costos, no para contabilidad. `SWAP_MARKUP` es el recargo anual del
# broker por lado.
RATES = {
    "USD": {2005: 3.2, 2006: 5.0, 2007: 5.0, 2008: 1.9, 2009: 0.2, 2010: 0.2, 2011: 0.1, 2012: 0.1,
            2013: 0.1, 2014: 0.1, 2015: 0.1, 2016: 0.4, 2017: 1.0, 2018: 1.8, 2019: 2.2, 2020: 0.6},
    "EUR": {2005: 2.1, 2006: 2.8, 2007: 3.9, 2008: 3.9, 2009: 0.7, 2010: 0.4, 2011: 0.9, 2012: 0.2,
            2013: 0.1, 2014: 0.1, 2015: -0.1, 2016: -0.3, 2017: -0.4, 2018: -0.4, 2019: -0.4, 2020: -0.5},
    "GBP": {2005: 4.7, 2006: 4.7, 2007: 5.5, 2008: 4.7, 2009: 0.6, 2010: 0.5, 2011: 0.5, 2012: 0.5,
            2013: 0.5, 2014: 0.5, 2015: 0.5, 2016: 0.4, 2017: 0.3, 2018: 0.6, 2019: 0.75, 2020: 0.3},
    "AUD": {2005: 5.5, 2006: 5.8, 2007: 6.4, 2008: 6.7, 2009: 3.3, 2010: 4.35, 2011: 4.7, 2012: 3.7,
            2013: 2.75, 2014: 2.5, 2015: 2.1, 2016: 1.7, 2017: 1.5, 2018: 1.5, 2019: 1.2, 2020: 0.4},
    "CAD": {2005: 2.7, 2006: 4.0, 2007: 4.35, 2008: 3.0, 2009: 0.4, 2010: 0.6, 2011: 1.0, 2012: 1.0,
            2013: 1.0, 2014: 1.0, 2015: 0.65, 2016: 0.5, 2017: 0.7, 2018: 1.4, 2019: 1.75, 2020: 0.7},
    "JPY": {y: (0.4 if y in (2007, 2008) else 0.0) for y in range(2005, 2021)},
    "XAU": {y: 0.0 for y in range(2005, 2021)},
}
SWAP_MARKUP = {"fx": 1.0, "metal": 1.5, "index": 2.5}     # % anual por lado


def asset_class(name: str) -> str:
    if name in BASE_SPREAD_BPS:
        return "metal" if name.startswith("XAU") else "index"
    return "fx"


# Indices: rendimiento por dividendos aproximado (% anual). En un CFD de indice al contado el
# largo paga tasa + recargo y recibe los dividendos; en un futuro no hay recargo.
DIV_YIELD = {"SPX500_USD": 2.0, "NAS100_USD": 1.0}

# Sede de bajo costo para indices: futuros micro (MES, MNQ). Spread de 1 tick mas comision
# ~0,6 pb ida y vuelta; 0,2 pb de deslizamiento por lado. Sin recargo de financiacion.
FUTURES_SPREAD_BPS = 0.6
FUTURES_SLIP_BPS = 0.2


def half_spread_at(name: str, s: np.ndarray, price: np.ndarray, factor: float = 1.0,
                   venue: str = "cfd") -> np.ndarray:
    """Medio spread en unidades de precio a una hora de sesion `s` (minutos desde 17:00 NY)."""
    s = np.asarray(s)
    cls = asset_class(name)
    if venue == "futures" and cls == "index":
        return 0.5 * FUTURES_SPREAD_BPS * 1e-4 * np.asarray(price, dtype=float) * factor
    mult = np.ones(s.shape, dtype=np.float64)
    table = INDEX_SESSION_MULT if cls == "index" else SESSION_MULT
    for lo, hi, m in table:
        mult[(s >= lo) & (s < hi)] = m
    if name in BASE_SPREAD_BPS:
        return 0.5 * BASE_SPREAD_BPS[name] * 1e-4 * np.asarray(price) * factor * mult
    return 0.5 * BASE_SPREAD_PIPS[name] * PIP[name] * factor * mult * np.ones_like(np.asarray(price, dtype=float))


def slippage_at(name: str, price: np.ndarray, venue: str = "cfd") -> np.ndarray:
    """Deslizamiento por lado en unidades de precio."""
    if name in BASE_SPREAD_BPS:
        bps = FUTURES_SLIP_BPS if (venue == "futures" and asset_class(name) == "index") else SLIP_BPS
        return bps * 1e-4 * np.asarray(price, dtype=float)
    return 0.1 * PIP[name] * np.ones_like(np.asarray(price, dtype=float))


def swap_per_night(name: str, year: np.ndarray, price: np.ndarray,
                   venue: str = "cfd") -> tuple[np.ndarray, np.ndarray]:
    """Costo por noche (largo, corto) en unidades de precio. Negativo = abono."""
    year = np.clip(np.asarray(year), 2005, 2020)
    cls = asset_class(name)
    m = SWAP_MARKUP[cls]
    price = np.asarray(price, dtype=float)
    if cls == "index":
        r = np.array([RATES["USD"][int(y)] for y in year])
        d = DIV_YIELD.get(name, 0.0)
        if venue == "futures":            # el costo de llevar el futuro: tasa menos dividendos
            long_pct, short_pct = r - d, d - r
        else:                             # CFD al contado: recargo por lado, dividendos al largo
            long_pct, short_pct = r + m - d, m - r + d
        return long_pct / 100.0 / 360.0 * price, short_pct / 100.0 / 360.0 * price
    base, quote = name.split("_")
    r_base = np.array([RATES[base][int(y)] for y in year])
    r_quote = np.array([RATES[quote][int(y)] for y in year])
    long_cost = (r_quote - r_base + m) / 100.0 / 360.0 * price
    short_cost = (r_base - r_quote + m) / 100.0 / 360.0 * price
    return long_cost, short_cost


@dataclass(frozen=True)
class CostModel:
    pair: str
    factor: float = 1.0            # estres sobre el spread
    slip_entry_pips: float = 0.1   # entradas a mercado y por stop
    slip_stop_pips: float = 0.2    # salidas por stop-loss

    @property
    def pip(self) -> float:
        return PIP[self.pair]

    def half_spread(self, s: np.ndarray) -> np.ndarray:
        """Medio spread en unidades de precio para cada minuto (s = reloj de sesion)."""
        mult = np.ones(len(s), dtype=np.float64)
        for lo, hi, m in SESSION_MULT:
            mult[(s >= lo) & (s < hi)] = m
        return 0.5 * BASE_SPREAD_PIPS[self.pair] * self.factor * mult * self.pip
