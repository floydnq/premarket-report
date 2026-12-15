"""Session slicing and key levels from 5-minute ET bars.

Session definitions (all America/New_York):
  RTH       09:30-16:00
  Overnight prior day 18:00 -> 09:30 (Globex)
  Asia      20:00-00:00
  London    02:00-05:00
Bars are labelled by their START time, so a 09:30 bar covers 09:30-09:35.
"""
from datetime import date, datetime, time, timedelta

import pandas as pd


def _between(df, start, end):
    """Bars whose start time is in [start, end)."""
    return df[(df.index >= start) & (df.index < end)]


def _at(d, t, tz):
    return pd.Timestamp(datetime.combine(d, t)).tz_localize(tz)


def rth(df, d):
    tz = df.index.tz
    return _between(df, _at(d, time(9, 30), tz), _at(d, time(16, 0), tz))


def rth_days(df):
    """Sorted list of dates that have a (near) full RTH session in the data."""
    days = sorted(set(df.index.date))
    return [d for d in days if len(rth(df, d)) >= 70]  # 78 bars in a full day


def overnight(df, d, prev_day):
    """Globex session: prev trading day 18:00 -> d 09:30."""
    tz = df.index.tz
    return _between(df, _at(prev_day, time(18, 0), tz), _at(d, time(9, 30), tz))


def asia(df, d, prev_day):
    tz = df.index.tz
    return _between(df, _at(prev_day, time(20, 0), tz), _at(d, time(0, 0), tz))


def london(df, d):
    tz = df.index.tz
    return _between(df, _at(d, time(2, 0), tz), _at(d, time(5, 0), tz))


def _hl(bars):
    if bars.empty:
        return None, None
    return float(bars["High"].max()), float(bars["Low"].min())


def prior_week(df, d):
    """High/low of the previous Mon-Fri calendar week (full ETH)."""
    monday = d - timedelta(days=d.weekday())
    prev_mon = monday - timedelta(days=7)
    tz = df.index.tz
    bars = _between(df, _at(prev_mon - timedelta(days=1), time(18, 0), tz),
                    _at(monday - timedelta(days=2), time(17, 0), tz))
    return _hl(bars)


def levels(df, today):
    """Key levels for `today` (the session about to open).

    Returns dict; raises ValueError if there's no prior RTH day in data.
    """
    days = [x for x in rth_days(df) if x < today]
    if not days:
        raise ValueError("no prior RTH session in data")
    prev = days[-1]
    p = rth(df, prev)
    on = overnight(df, today, prev)
    pdh, pdl = float(p["High"].max()), float(p["Low"].min())
    onh, onl = _hl(on)
    ah, al = _hl(asia(df, today, prev))
    lh, ll = _hl(london(df, today))
    pwh, pwl = prior_week(df, today)
    last = df[df.index < _at(today, time(9, 30), df.index.tz)]
    return {
        "prev_day": prev,
        "pdh": pdh, "pdl": pdl,
        "pdo": float(p["Open"].iloc[0]),
        "pdc": float(p["Close"].iloc[-1]),
        "onh": onh, "onl": onl,
        "on_open": float(on["Open"].iloc[0]) if not on.empty else None,
        "asia_h": ah, "asia_l": al,
        "london_h": lh, "london_l": ll,
        "pwh": pwh, "pwl": pwl,
        "price": float(last["Close"].iloc[-1]),
        "as_of": last.index[-1],
        "overnight_bars": on,
    }
