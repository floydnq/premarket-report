"""Tiny dependency-free SVG chart: overnight closes + key level lines."""
from html import escape

W, H, PAD_L, PAD_R, PAD_Y = 720, 260, 10, 130, 14


def overnight_svg(bars, lv, title):
    if bars is None or bars.empty:
        return "<p class='muted'>No overnight bars to chart.</p>"
    closes = bars["Close"].tolist()
    lines = [("PDH", lv["pdh"], "#16a34a"), ("PDL", lv["pdl"], "#dc2626"),
             ("ONH", lv["onh"], "#0ea5e9"), ("ONL", lv["onl"], "#f59e0b"),
             ("PDC", lv["pdc"], "#94a3b8")]
    lines = [l for l in lines if l[1] is not None]
    # y-range: price action, plus any level within 1.5x of the overnight range
    lo, hi = min(bars["Low"]), max(bars["High"])
    span = max(hi - lo, 1e-9)
    for _, v, _ in lines:
        if lo - 1.5 * span <= v <= hi + 1.5 * span:
            lo, hi = min(lo, v), max(hi, v)
    span = max(hi - lo, 1e-9)

    def y(v):
        return PAD_Y + (H - 2 * PAD_Y) * (1 - (v - lo) / span)

    n = len(closes)
    xw = W - PAD_L - PAD_R
    pts = " ".join(f"{PAD_L + xw * i / max(n - 1, 1):.1f},{y(c):.1f}" for i, c in enumerate(closes))
    parts = [f"<svg viewBox='0 0 {W} {H}' class='chart' role='img' aria-label='{escape(title)}'>"]
    used_y = []
    for name, v, color in sorted(lines, key=lambda l: -l[1]):
        if not (lo <= v <= hi):
            continue
        yy = y(v)
        ty = yy + 4
        while any(abs(ty - u) < 13 for u in used_y):  # avoid label overlap
            ty += 13
        used_y.append(ty)
        parts.append(f"<line x1='{PAD_L}' x2='{W - PAD_R}' y1='{yy:.1f}' y2='{yy:.1f}' "
                     f"stroke='{color}' stroke-dasharray='4 4' stroke-width='1.2'/>")
        parts.append(f"<text x='{W - PAD_R + 6}' y='{ty:.1f}' fill='{color}' "
                     f"font-size='12'>{name} {v:,.2f}</text>")
    parts.append(f"<polyline points='{pts}' fill='none' stroke='currentColor' stroke-width='1.6'/>")
    parts.append("</svg>")
    return "".join(parts)
