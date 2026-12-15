"""Rule-based daily bias. Deliberately simple and fully explained on the page.

Score (per instrument):
  Location vs prior-day range   above PDH +2 | below PDL -2 |
                                inside, above midpoint +1 | below midpoint -1
  Overnight direction           price above overnight open +1 | below -1
  Prior-day close location      top 25% of range +1 | bottom 25% -1
Label: score >= 2 Lean long, <= -2 Lean short, otherwise Neutral / rotational.
"""


def compute(lv):
    score, reasons = 0, []
    price, pdh, pdl = lv["price"], lv["pdh"], lv["pdl"]
    mid = (pdh + pdl) / 2
    if price > pdh:
        score += 2
        reasons.append(f"Trading ABOVE prior-day high ({pdh:,.2f}) - acceptance above favors continuation")
    elif price < pdl:
        score -= 2
        reasons.append(f"Trading BELOW prior-day low ({pdl:,.2f}) - acceptance below favors continuation")
    elif price >= mid:
        score += 1
        reasons.append(f"Inside prior-day range, upper half (mid {mid:,.2f}) - expect some rotation")
    else:
        score -= 1
        reasons.append(f"Inside prior-day range, lower half (mid {mid:,.2f}) - expect some rotation")

    if lv.get("on_open") is not None:
        diff = price - lv["on_open"]
        if diff > 0:
            score += 1
            reasons.append(f"Overnight is UP {diff:,.2f} pts from the 6pm open")
        elif diff < 0:
            score -= 1
            reasons.append(f"Overnight is DOWN {abs(diff):,.2f} pts from the 6pm open")

    rng = pdh - pdl
    if rng > 0:
        loc = (lv["pdc"] - pdl) / rng
        if loc >= 0.75:
            score += 1
            reasons.append(f"Yesterday closed strong - at {loc * 100:.0f}% of its range (top quarter)")
        elif loc <= 0.25:
            score -= 1
            reasons.append(f"Yesterday closed weak - at {loc * 100:.0f}% of its range (bottom quarter)")

    if score >= 2:
        label, tone = "Lean long", "long"
    elif score <= -2:
        label, tone = "Lean short", "short"
    else:
        label, tone = "Neutral / rotational", "neutral"
    return {"score": score, "label": label, "tone": tone, "reasons": reasons}


def smt(nq, es):
    """Compare overnight behaviour of NQ vs ES. Returns list of notes."""
    notes = []
    for key, name in (("pdh", "prior-day high"), ("pdl", "prior-day low")):
        if key == "pdh":
            n_broke, e_broke = nq["onh"] > nq["pdh"], es["onh"] > es["pdh"]
        else:
            n_broke, e_broke = nq["onl"] < nq["pdl"], es["onl"] < es["pdl"]
        if n_broke != e_broke:
            who, other = ("NQ", "ES") if n_broke else ("ES", "NQ")
            side = "bearish" if key == "pdh" else "bullish"
            notes.append(f"SMT: {who} took its {name} overnight but {other} did not - {side} divergence")
    nq_dir = nq["price"] - nq["on_open"] if nq.get("on_open") else 0
    es_dir = es["price"] - es["on_open"] if es.get("on_open") else 0
    if nq_dir * es_dir < 0:
        notes.append("NQ and ES are moving in OPPOSITE directions overnight - lower conviction")
    elif nq_dir and es_dir:
        notes.append("NQ and ES agree on overnight direction")
    return notes
