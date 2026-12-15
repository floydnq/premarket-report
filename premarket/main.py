"""Entry point: python3 -m premarket.main [--force] [--out docs]

Without --force it only runs on NYSE trading days between 07:45 and 09:25 ET
and skips if today's report already exists (the GitHub cron fires twice a day
to survive daylight-saving changes; the second run is a no-op).
"""
import argparse
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import holidays

from . import bias, chart, data, news, render, sessions, stats

ET = ZoneInfo("America/New_York")
RECENT_N = 10
INSTRUMENTS = [("NQ", "NQ=F", "QQQ"), ("ES", "ES=F", "SPY")]


def is_trading_day(d):
    return d.weekday() < 5 and d not in holidays.NYSE(years=d.year)


def next_session(now):
    """Session this report is for: today if before 16:00 on a trading day, else next."""
    d = now.date()
    if now.time() >= time(16, 0) or not is_trading_day(d):
        d += timedelta(days=1)
        while not is_trading_day(d):
            d += timedelta(days=1)
    return d


def early_close(d):
    thanksgiving = [k for k, v in holidays.NYSE(years=d.year).items() if "Thanksgiving" in v]
    if thanksgiving and d == thanksgiving[0] + timedelta(days=1):
        return True
    return (d.month, d.day) in ((12, 24), (7, 3))


def build_instrument(name, sym, etf, today):
    inst = {"name": name, "etf": etf}
    try:
        df = data.intraday(sym)
        lv = sessions.levels(df, today)
        if lv["onh"] is None:
            raise ValueError("no overnight bars yet")
        rows = stats.history(df, today)
        inst.update(lv=lv, bias=bias.compute(lv),
                    recent=stats.summarize(rows[-RECENT_N:]), all=stats.summarize(rows))
        inst["today_gap_pct"] = 100 * (lv["price"] / lv["pdc"] - 1)
        inst["today_bucket"] = stats.find_bucket(inst["today_gap_pct"])
    except (data.DataError, ValueError, KeyError, IndexError) as e:
        inst["err"] = str(e)
        print(f"[{name}] ERROR: {e}", file=sys.stderr)
    try:
        inst["gap"] = stats.gap_stats(data.daily(etf))
    except data.DataError as e:
        inst["gap_err"] = str(e)
        print(f"[{name}] gap ERROR: {e}", file=sys.stderr)
    return inst


def build(today, now):
    insts = [build_instrument(n, s, e, today) for n, s, e in INSTRUMENTS]
    ok = [i for i in insts if not i.get("err")]
    ctx = {"date": today, "generated": now, "recent_n": RECENT_N, "instruments": insts,
           "banners": [], "as_of": "n/a"}
    if ok:
        ctx["as_of"] = ok[0]["lv"]["as_of"].strftime("%-I:%M %p ET %a")
    if early_close(today):
        ctx["banners"].append("Early close today (1:00 PM ET) - thin liquidity, stats less reliable.")
    if len(ok) == 2:
        ctx["smt"] = bias.smt(ok[0]["lv"], ok[1]["lv"])
    nq = next((i for i in ok if i["name"] == "NQ"), None)
    if nq:
        ctx["chart"] = chart.overnight_svg(nq["lv"]["overnight_bars"], nq["lv"], "NQ overnight")
    try:
        ctx["news"] = news.today_events(news.fetch(), today)
    except news.NewsError as e:
        ctx["news_err"] = str(e)
        print(f"news ERROR: {e}", file=sys.stderr)
    return ctx, len(ok)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="ignore time window / already-run checks")
    ap.add_argument("--out", default="docs")
    args = ap.parse_args(argv)

    now = datetime.now(ET)
    today = next_session(now)
    out = Path(args.out)
    arch = out / "archive"
    stamp = out / ".morning_run"
    if not args.force:
        if not is_trading_day(now.date()):
            print(f"{now.date()} is not a trading day - skipping")
            return 0
        if not time(7, 45) <= now.time() <= time(9, 25):
            print(f"{now:%H:%M} ET is outside the 07:45-09:25 window - skipping")
            return 0
        # Only the scheduled morning run writes this stamp, so a manual/evening
        # test run never blocks the real 8am report.
        if stamp.exists() and stamp.read_text().strip() == str(today):
            print(f"morning report for {today} already done - skipping")
            return 0

    ctx, n_ok = build(today, now)
    arch.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render.page(ctx))
    ctx["archive_href"] = "./"
    (arch / f"{today}.html").write_text(render.page(ctx))
    dates = [p.stem for p in arch.glob("*.html") if p.stem != "index"]
    (arch / "index.html").write_text(render.archive_index(dates))
    if not args.force:
        stamp.write_text(str(today))
    print(f"wrote report for {today} ({n_ok}/{len(INSTRUMENTS)} instruments ok)")
    # Exit non-zero if every instrument failed so GitHub emails you about it;
    # the page with the DATA UNAVAILABLE banner is still published.
    return 0 if n_ok else 1


if __name__ == "__main__":
    sys.exit(main())
