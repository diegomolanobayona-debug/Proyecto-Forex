"""Reloj de sesion de forex.

El dia de trading empieza a las 17:00 de Nueva York (cierre/rollover). Todo se mide en
"minutos desde las 17:00 NY" (s), calculado con la hora local real de Nueva York, asi el
horario de verano queda bien resuelto sin tablas a mano.

    s =    0 -> 17:00 NY (rollover, spreads anchos)
    s =  120 -> 19:00 NY (arranca Asia)
    s =  540 -> 02:00 NY (pre-Londres / Frankfurt)
    s =  840 -> 07:00 NY (arranca la manana de Nueva York)
    s = 1380 -> 16:00 NY (se cierra todo)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

NY_TZ = "America/New_York"

ROLLOVER = (0, 60)       # 17:00-18:00 NY
ASIA = (120, 540)        # 19:00-02:00 NY
LONDON = (540, 780)      # 02:00-06:00 NY  (07:00-11:00 Londres)
NY_AM = (840, 1080)      # 07:00-11:00 NY
FLAT = 1380              # 16:00 NY


def session_clock(index_utc: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """Devuelve (s, day) para cada marca de tiempo.

    s:   minutos desde las 17:00 NY, 0..1439
    day: id entero del dia de trading (dias desde 1970 de la fecha NY en la que TERMINA la sesion)
    """
    ny = index_utc.tz_convert(NY_TZ)
    minute = ny.hour.to_numpy() * 60 + ny.minute.to_numpy()
    s = (minute - 17 * 60) % 1440
    wall = ny.tz_localize(None).normalize()
    ordinal = ((wall - pd.Timestamp("1970-01-01")) // pd.Timedelta(days=1)).to_numpy()
    day = ordinal + (minute >= 17 * 60)
    return s.astype(np.int32), day.astype(np.int64)


def day_to_date(day: int) -> pd.Timestamp:
    return pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(day))


def in_window(s: np.ndarray, window: tuple[int, int]) -> np.ndarray:
    return (s >= window[0]) & (s < window[1])
