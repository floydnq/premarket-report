"""Historical opening statistics.

Per RTH day:
  first15_dir  : sign of (09:45 price - 09:30 open)  -> "up"/"down"/"flat"
  held_1030    : did 10:30 price stay on the same side of the 09:30 open?
  range15      : high-low of 09:30-09:45, in points
  on_first     : which overnight extreme RTH took first: "high"/"low"/"neither"
                 (a single 5m bar taking both is "both" and excluded from rates)
  pdh_taken / pdl_taken : did RTH trade through prior-day high / low
Gap stats come from ETF daily bars (true RTH open vs prior close).
"""
from datetime import time

import pandas as pd

from . import sessions

LOW_SAMPLE = 10  # rates based on fewer cases than this get flagged


def _bar(rth_bars, t):
    """Bar starting at time t, or None."""
    b = rth_bars[rth_bars.index.time == t]
    return b.iloc[0] if not b.empty else None


def day_stats(df, d, prev):
    r = sessions.rth(df, d)
    p = sessions.rth(df, prev)
    on = sessions.overnight(df, d, prev)
    o = float(r["Open"].iloc[0])
    b940 = _bar(r, time(9, 40))   # covers 09:40-09:45 -> close = 09:45 price
    b1025 = _bar(r, time(10, 25))  # close = 10:30 price
    if b940 is None or b1025 is None or on.empty:
        return None
    first = r[r.index.time < time(9, 45)]
    move = float(b940["Close"]) - o
    direction = "up" if move > 0 else "down" if move < 0 else "flat"
    p1030 = float(b1025["Close"])
    held = (direction == "up" and p1030 > o) or (direction == "down" and p1030 < o)

    onh, onl = float(on["High"].max()), float(on["Low"].min())
    on_first = "neither"
    for _, bar in r.iterrows():
        hi, lo = bar["High"] > onh, bar["Low"] < onl
        if hi and lo:
            on_first = "both"
            break
        if hi:
            on_first = "high"
            break
        if lo:
            on_first = "low"
            break
    return {
        "date": d,
        "first15_dir": direction,
        "first15_pts": move,
        "held_1030": held if direction != "flat" else None,
        "range15": float(first["High"].max() - first["Low"].min()),
        "on_first": on_first,
        "pdh_taken": bool(r["High"].max() > p["High"].max()),
        "pdl_taken": bool(r["Low"].min() < p["Low"].min()),
        "close_up": bool(r["Close"].iloc[-1] > o),
    }


def history(df, today):
    """List of per-day stats for all complete RTH days before `today`."""
    days = [d for d in sessions.rth_days(df) if d < today]
    out = []
    for prev, d in zip(days, days[1:]):
        s = day_stats(df, d, prev)
        if s:
            out.append(s)
    return out


def _rate(hits, n):
    return {"pct": (100.0 * hits / n) if n else None, "n": n,
            "low_sample": n < LOW_SAMPLE}


def summarize(rows):
    n = len(rows)
    dirs = [r for r in rows if r["first15_dir"] != "flat"]
    held = [r for r in dirs if r["held_1030"] is not None]
    on = [r for r in rows if r["on_first"] in ("high", "low", "neither")]
    return {
        "n": n,
        "first15_up": _rate(sum(r["first15_dir"] == "up" for r in dirs), len(dirs)),
        "held_1030": _rate(sum(r["held_1030"] for r in held), len(held)),
        "avg_range15": (sum(r["range15"] for r in rows) / n) if n else None,
        "on_high_first": _rate(sum(r["on_first"] == "high" for r in on), len(on)),
        "on_low_first": _rate(sum(r["on_first"] == "low" for r in on), len(on)),
        "on_neither": _rate(sum(r["on_first"] == "neither" for r in on), len(on)),
        "pdh_taken": _rate(sum(r["pdh_taken"] for r in rows), n),
        "pdl_taken": _rate(sum(r["pdl_taken"] for r in rows), n),
        "close_up": _rate(sum(r["close_up"] for r in rows), n),
    }


GAP_BUCKETS = [(0.0, 0.25), (0.25, 0.5), (0.5, 1.0), (1.0, 99.0)]


def bucket_label(lo, hi):
    return f">{lo:g}%" if hi >= 99 else f"{lo:g}-{hi:g}%"


def gap_stats(daily_df, sessions_back=250):
    """Same-day gap fill rate by absolute gap size, from ETF daily bars."""
    d = daily_df.tail(sessions_back + 1).copy()
    d["prev_close"] = d["Close"].shift(1)
    d = d.dropna()
    d["gap_pct"] = 100 * (d["Open"] / d["prev_close"] - 1)
    up = d["gap_pct"] > 0
    d["filled"] = (up & (d["Low"] <= d["prev_close"])) | (~up & (d["High"] >= d["prev_close"]))
    out = []
    for lo, hi in GAP_BUCKETS:
        sel = d[(d["gap_pct"].abs() >= lo) & (d["gap_pct"].abs() < hi)]
        out.append({"lo": lo, "hi": hi, "label": bucket_label(lo, hi),
                    **_rate(int(sel["filled"].sum()), len(sel))})
    return {"buckets": out, "sessions": len(d)}


def find_bucket(gap_pct):
    a = abs(gap_pct)
    for lo, hi in GAP_BUCKETS:
        if lo <= a < hi:
            return bucket_label(lo, hi)
    return None
