import pandas as pd

from fxbot.sessions import session_clock


def clock(ts: str):
    s, d = session_clock(pd.DatetimeIndex([pd.Timestamp(ts, tz="UTC")]))
    return int(s[0]), int(d[0])


def test_rollover_is_zero_in_summer_and_winter():
    assert clock("2019-07-01 21:00")[0] == 0      # 17:00 NY con horario de verano (UTC-4)
    assert clock("2019-01-07 22:00")[0] == 0      # 17:00 NY en invierno (UTC-5)


def test_clock_marks():
    assert clock("2019-07-02 06:00")[0] == 540    # 02:00 NY
    assert clock("2019-07-02 20:00")[0] == 1380   # 16:00 NY
    assert clock("2019-01-08 07:00")[0] == 540    # 02:00 NY en invierno


def test_trading_day_starts_at_17_ny():
    before = clock("2019-07-01 20:59")[1]
    after = clock("2019-07-01 21:00")[1]
    assert after == before + 1


def test_sunday_evening_belongs_to_monday():
    sunday_open = clock("2019-07-07 21:05")[1]     # domingo 17:05 NY
    monday_noon = clock("2019-07-08 16:00")[1]     # lunes 12:00 NY
    assert sunday_open == monday_noon
