"""HTML rendering of the report. All dynamic text goes through escape()."""
from html import escape

CSS = """
:root{--bg:#0b0f14;--card:#121821;--fg:#e5e7eb;--muted:#8b95a5;--line:#1f2937;
--long:#16a34a;--short:#dc2626;--neutral:#ca8a04;--warn:#f59e0b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
main{max-width:860px;margin:0 auto;padding:16px;padding-top:max(16px,env(safe-area-inset-top))}
h1{font-size:20px;margin:4px 0}h2{font-size:15px;text-transform:uppercase;
letter-spacing:.06em;color:var(--muted);margin:22px 0 8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:8px 0}
.muted{color:var(--muted)}.small{font-size:12.5px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px}
.bias{border-left:5px solid var(--neutral)}.bias.long{border-color:var(--long)}.bias.short{border-color:var(--short)}
.bias .label{font-size:22px;font-weight:700}.long .label{color:var(--long)}.short .label{color:var(--short)}
.neutral .label{color:var(--neutral)}ul{margin:6px 0;padding-left:18px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{padding:5px 6px;border-bottom:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left}th{color:var(--muted);font-weight:500;font-size:12.5px}
.up{color:var(--long)}.down{color:var(--short)}.hl{background:#1e293b}
.banner{background:#450a0a;border:1px solid var(--short);color:#fecaca;padding:10px 14px;border-radius:8px;margin:8px 0}
.warn{background:#422006;border:1px solid var(--warn);color:#fde68a;padding:10px 14px;border-radius:8px;margin:8px 0}
.flag{color:var(--warn);font-size:11px}.chart{width:100%;height:auto;color:var(--fg)}
.high{color:var(--short);font-weight:600}.med{color:var(--warn)}
"""


def _f(v, nd=2):
    return "-" if v is None else f"{v:,.{nd}f}"


def _pct(r):
    if r is None or r["pct"] is None:
        return "-"
    flag = " <span class='flag'>low n</span>" if r["low_sample"] else ""
    return f"{r['pct']:.0f}% <span class='muted small'>({r['n']})</span>{flag}"


def _bias_card(inst):
    if inst.get("err"):
        return f"<div class='card'><b>{escape(inst['name'])}</b><div class='banner'>DATA UNAVAILABLE: {escape(inst['err'])}</div></div>"
    b = inst["bias"]
    reasons = "".join(f"<li>{escape(r)}</li>" for r in b["reasons"])
    return (f"<div class='card bias {b['tone']}'><div class='muted small'>{escape(inst['name'])} "
            f"&middot; {_f(inst['lv']['price'])}</div><div class='label'>{escape(b['label'])}</div>"
            f"<div class='muted small'>score {b['score']:+d}</div><ul>{reasons}</ul></div>")


def _news(ctx):
    if ctx.get("news_err"):
        return f"<div class='banner'>NEWS DATA UNAVAILABLE: {escape(ctx['news_err'])} - check ForexFactory manually.</div>"
    ev = ctx["news"]
    if not ev:
        return "<div class='card muted'>No high/medium-impact USD news today.</div>"
    warn = ""
    hot = [e for e in ev if e["in_window"] and e["impact"] == "High"]
    if hot:
        names = ", ".join(f"{e['time']:%-I:%M} {e['title']}" for e in hot)
        warn = f"<div class='warn'>High-impact news inside 8:30-10:30: {escape(names)}. Expect a volatility spike - consider waiting for the release before entering.</div>"
    rows = "".join(
        f"<tr><td>{e['time']:%-I:%M %p}</td><td style='text-align:left' class='{'high' if e['impact']=='High' else 'med'}'>"
        f"{escape(e['title'])}</td><td>{escape(e['forecast'] or '-')}</td><td>{escape(e['previous'] or '-')}</td></tr>"
        for e in ev)
    return (warn + "<div class='card'><table><tr><th>ET</th><th style='text-align:left'>Event</th>"
            f"<th>Fcst</th><th>Prev</th></tr>{rows}</table></div>")


def _levels(insts):
    ok = [i for i in insts if not i.get("err")]
    if not ok:
        return ""
    keys = [("Prior week high", "pwh"), ("Prior day high", "pdh"), ("Overnight high", "onh"),
            ("London high", "london_h"), ("Asia high", "asia_h"), ("Prior day close", "pdc"),
            ("Asia low", "asia_l"), ("London low", "london_l"), ("Overnight low", "onl"),
            ("Prior day low", "pdl"), ("Prior week low", "pwl")]
    head = "".join(f"<th>{escape(i['name'])}</th><th>dist</th>" for i in ok)
    body = ""
    for label, k in keys:
        cells = ""
        for i in ok:
            v, p = i["lv"].get(k), i["lv"]["price"]
            d = None if v is None else v - p
            cls = "" if d is None else ("up" if d > 0 else "down")
            cells += f"<td>{_f(v)}</td><td class='{cls}'>{'-' if d is None else f'{d:+,.0f}'}</td>"
        body += f"<tr><td>{label}</td>{cells}</tr>"
    price_row = "".join(f"<td><b>{_f(i['lv']['price'])}</b></td><td></td>" for i in ok)
    return (f"<div class='card'><table><tr><th>Level</th>{head}</tr>"
            f"<tr class='hl'><td><b>Current price</b></td>{price_row}</tr>{body}</table>"
            "<div class='muted small'>dist = level minus current price, in points (green = above you, red = below).</div></div>")


def _stats(insts, recent_n):
    ok = [i for i in insts if not i.get("err")]
    if not ok:
        return ""
    rows = [("1st 15m closed UP (9:30-9:45)", "first15_up"),
            ("1st 15m direction held to 10:30", "held_1030"),
            ("Overnight HIGH taken first", "on_high_first"),
            ("Overnight LOW taken first", "on_low_first"),
            ("Neither ON extreme taken", "on_neither"),
            ("Prior-day high taken in RTH", "pdh_taken"),
            ("Prior-day low taken in RTH", "pdl_taken"),
            ("RTH closed above its open", "close_up")]
    head = "".join(f"<th>{escape(i['name'])} last {recent_n}</th><th>{escape(i['name'])} all</th>" for i in ok)
    body = ""
    for label, k in rows:
        cells = "".join(f"<td>{_pct(i['recent'][k])}</td><td>{_pct(i['all'][k])}</td>" for i in ok)
        body += f"<tr><td>{label}</td>{cells}</tr>"
    rng = "".join(f"<td>{_f(i['recent']['avg_range15'], 0)}</td><td>{_f(i['all']['avg_range15'], 0)}</td>" for i in ok)
    body += f"<tr><td>Avg 1st-15m range (pts)</td>{rng}</tr>"
    n_all = ", ".join(f"{i['name']} {i['all']['n']}" for i in ok)
    return (f"<div class='card'><table><tr><th>Stat</th>{head}</tr>{body}</table>"
            f"<div class='muted small'>(n) = sample size. 'all' = every session in the free 5-min data ({escape(n_all)} sessions). "
            "Last-10 shows the current regime, not a statistical edge.</div></div>")


def _gaps(insts):
    out = ""
    for i in insts:
        g = i.get("gap")
        if i.get("gap_err"):
            out += f"<div class='banner'>{escape(i['name'])} gap data unavailable: {escape(i['gap_err'])}</div>"
            continue
        if not g:
            continue
        cur = i.get("today_bucket")
        rows = "".join(
            f"<tr class='{'hl' if b['label'] == cur else ''}'><td>{b['label']}</td><td>{_pct(b)}</td></tr>"
            for b in g["buckets"])
        gp = i.get("today_gap_pct")
        now = "" if gp is None else f"Est. gap today: <b class='{'up' if gp > 0 else 'down'}'>{gp:+.2f}%</b> (highlighted). "
        out += (f"<div class='card'><b>{escape(i['name'])}</b> <span class='muted small'>(via {escape(i['etf'])}, "
                f"{g['sessions']} sessions)</span><table><tr><th>Gap size</th><th>Filled same day</th></tr>{rows}</table>"
                f"<div class='muted small'>{now}Gap = RTH open vs prior RTH close.</div></div>")
    return f"<div class='grid'>{out}</div>" if out else ""


def page(ctx):
    insts = ctx["instruments"]
    smt = "".join(f"<li>{escape(n)}</li>" for n in ctx.get("smt") or [])
    smt_html = f"<div class='card'><ul>{smt}</ul></div>" if smt else ""
    banners = "".join(f"<div class='warn'>{escape(b)}</div>" for b in ctx.get("banners", []))
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<link rel="apple-touch-icon" href="/premarket-report/apple-touch-icon.png">
<link rel="manifest" href="/premarket-report/manifest.json">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Pre-Market">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="theme-color" content="#0b0f14">
<title>Pre-Market {ctx['date']:%a %b %-d}</title><style>{CSS}</style></head><body><main>
<h1>NY AM Pre-Market &middot; {ctx['date']:%A %b %-d, %Y}</h1>
<div class="muted small">Generated {ctx['generated']:%-I:%M %p ET} &middot; data as of {escape(ctx['as_of'])} (Yahoo, may be delayed ~10 min)</div>
{banners}
<h2>1 &middot; Bias</h2><div class="grid">{''.join(_bias_card(i) for i in insts)}</div>
{smt_html}
<h2>2 &middot; News today</h2>{_news(ctx)}
<h2>3 &middot; Key levels</h2>{_levels(insts)}
<h2>4 &middot; NQ overnight</h2><div class="card">{ctx.get('chart', '')}</div>
<h2>5 &middot; Opening stats</h2>{_stats(insts, ctx['recent_n'])}
<h2>6 &middot; Gap fill</h2>{_gaps(insts)}
<h2>How the bias is scored</h2><div class="card small muted">
Above prior-day high +2 / below prior-day low -2 / inside range: upper half +1, lower half -1.
Price vs 6pm Globex open: above +1 / below -1. Yesterday's close in top 25% of range +1 / bottom 25% -1.
Total &ge; +2 = Lean long, &le; -2 = Lean short, otherwise Neutral. This is a context checklist, not a trade signal -
confirm with your own structure at the open.</div>
<p class="muted small"><a href="{ctx.get('archive_href', 'archive/')}" style="color:inherit">Past reports</a></p>
</main></body></html>"""


def archive_index(dates):
    items = "".join(f"<li><a href='{d}.html' style='color:#93c5fd'>{d}</a></li>" for d in sorted(dates, reverse=True))
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Past reports</title><style>{CSS}</style></head><body><main><h1>Past reports</h1>"
            f"<p><a href='../' style='color:#93c5fd'>&larr; Today</a></p><ul>{items}</ul></main></body></html>")
