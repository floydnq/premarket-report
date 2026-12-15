"""USD economic calendar for today from the free ForexFactory weekly feed."""
import json
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

FEED = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
ET = ZoneInfo("America/New_York")


class NewsError(Exception):
    pass


def fetch(retries=3):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(FEED, headers={"User-Agent": "premarket-report"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except Exception as e:
            last = repr(e)
            time.sleep(10 * (attempt + 1))
    raise NewsError(last)


def today_events(feed, today):
    """USD High/Medium impact events on `today` (ET), sorted by time."""
    out = []
    for ev in feed:
        if ev.get("country") != "USD" or ev.get("impact") not in ("High", "Medium"):
            continue
        try:
            when = datetime.fromisoformat(ev["date"]).astimezone(ET)
        except (KeyError, ValueError):
            continue
        if when.date() != today:
            continue
        out.append({
            "time": when,
            "title": ev.get("title", ""),
            "impact": ev["impact"],
            "forecast": ev.get("forecast", ""),
            "previous": ev.get("previous", ""),
            # flag anything landing in the NY AM window 08:30-10:30
            "in_window": (8, 30) <= (when.hour, when.minute) <= (10, 30),
        })
    return sorted(out, key=lambda e: e["time"])
