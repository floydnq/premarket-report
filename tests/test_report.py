"""Offline tests on synthetic 5-minute bars (no network)."""
from datetime import date, datetime, time

import pandas as pd
import pytest

from premarket import bias, render, sessions, stats
from premarket.main import next_session
from zoneinfo import ZoneInfo

ET = "America/New_York"


def make_bars(spec):
    """spec: list of (date, start 'HH:MM', end 'HH:MM', price_fn(i) -> close)."""
    rows = []
    for d, start, end, fn in spec:
        idx = pd.date_range(f"{d} {start}", f"{d} {end}", freq="5min", tz=ET, inclusive="left")
        for i, ts in enumerate(idx):
            c = fn(i)
            rows.append((ts, c, c + 1, c - 1, c, 100))
    df = pd.DataFrame(rows, columns=["ts", "Open", "High", "Low", "Close", "Volume"]).set_index("ts")
    return df


D1, D2, D3 = date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)


@pytest.fixture
def df():
    flat = lambda v: (lambda i: v)
    return make_bars([
        (D1, "09:30", "16:00", lambda i: 100 + i * 0.1),     # day 1 RTH: 100 -> ~107.7
        (D1, "18:00", "23:59", flat(105)),
        (D2, "00:00", "09:30", flat(106)),                   # overnight 104-107
        (D2, "09:30", "16:00", lambda i: 106 + i),           # day 2 trends up hard
        (D2, "18:00", "23:59", flat(190)),
        (D3, "00:00", "09:30", lambda i: 190 + i * 0.1),
    ])


def test_rth_days(df):
    assert sessions.rth_days(df) == [D1, D2]


def test_levels(df):
    lv = sessions.levels(df, D3)
    assert lv["prev_day"] == D2
    assert lv["pdh"] == 106 + 77 + 1          # last bar close 183, high +1
    assert lv["pdl"] == 105                   # first bar 106, low -1
    assert lv["on_open"] == 190
    assert lv["price"] == pytest.approx(190 + 113 * 0.1)


def test_day_stats_first15_and_on_high_first(df):
    s = stats.day_stats(df, D2, D1)
    assert s["first15_dir"] == "up"           # 106 -> 108 at 9:45
    assert s["first15_pts"] == 2
    assert s["held_1030"] is True
    assert s["on_first"] == "high"            # ON high 107, RTH rallies through it
    assert s["pdh_taken"] is True and s["pdl_taken"] is False


def test_summary_low_sample_flag(df):
    summ = stats.summarize(stats.history(df, D3))
    assert summ["n"] == 1
    assert summ["first15_up"]["pct"] == 100 and summ["first15_up"]["low_sample"]


def test_gap_stats():
    idx = pd.date_range("2026-01-01", periods=4, freq="D")
    d = pd.DataFrame({"Open": [100, 101, 99, 103], "High": [101, 102, 100.5, 104],
                      "Low": [99, 100.2, 98, 102], "Close": [100, 101, 100, 103]}, index=idx)
    g = stats.gap_stats(d)
    b = {x["label"]: x for x in g["buckets"]}
    # day2 +1.0% (low 100.2 never reaches 100), day3 -1.98% (high 100.5 never reaches 101),
    # day4 +3.0% (low 102 never reaches 100): three >1% gaps, none filled
    assert b[">1%"]["n"] == 3
    assert b[">1%"]["pct"] == 0


def test_bias_rules():
    lv = {"price": 120, "pdh": 110, "pdl": 100, "pdc": 109, "on_open": 115}
    b = bias.compute(lv)
    assert b["score"] == 4 and b["tone"] == "long"
    lv = {"price": 104, "pdh": 110, "pdl": 100, "pdc": 105, "on_open": 104}
    assert bias.compute(lv)["tone"] == "neutral"


def test_smt_divergence():
    nq = {"onh": 111, "pdh": 110, "onl": 101, "pdl": 100, "price": 105, "on_open": 104}
    es = {"onh": 109, "pdh": 110, "onl": 101, "pdl": 100, "price": 105, "on_open": 104}
    notes = bias.smt(nq, es)
    assert any("bearish divergence" in n for n in notes)


def test_next_session_rolls_after_close():
    tz = ZoneInfo(ET)
    assert next_session(datetime(2026, 12, 14, 8, 0, tzinfo=tz)) == date(2026, 12, 14)
    assert next_session(datetime(2026, 12, 14, 20, 0, tzinfo=tz)) == date(2026, 12, 15)
    assert next_session(datetime(2026, 12, 18, 20, 0, tzinfo=tz)) == date(2026, 12, 21)  # Fri -> Mon
    assert next_session(datetime(2026, 12, 24, 20, 0, tzinfo=tz)) == date(2026, 12, 28)  # skips Christmas


def test_render_escapes_and_shows_banner():
    ctx = {"date": D3, "generated": datetime(2026, 12, 11, 8, 15), "recent_n": 10, "as_of": "x",
           "instruments": [{"name": "NQ", "err": "<boom>"}], "news_err": "down"}
    html = render.page(ctx)
    assert "DATA UNAVAILABLE" in html and "&lt;boom&gt;" in html and "<boom>" not in html
