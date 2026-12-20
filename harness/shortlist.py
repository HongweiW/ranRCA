"""Shortlist tool: match the case against every card's signature, then add the look-alikes and upstream causes of the
best matches (pilot decision 2: the LLM never picks candidates from the bare taxonomy).

Scoring per card and focus cell: sum of weighted agreements between each signature item's expected state and the
observed state (features.match), divided by sqrt(number of items with data). A card needs at least one agreeing
non-"normal" item to be considered. The best focus cell counts.

Role in ranRCA: narrows 92 cards to about 12 candidates per case, without an LLM. The agent sends the cards of the
first 7 to the model (the model never picks from the bare taxonomy), rules mode answers with this order alone, the
signature order feeds the explain step's confidence band (a top-2 match is one of its conditions), and score_cell /
score_card are reused by the grouping tool and the data fit.
"""
import math

from .cards import all_cards
from .features import match

W_KIND = {"alarm": 1.0, "change": 0.8, "kpi": 1.0, "tel": 1.2}


def _kind(name, view):
    """Kind of a signature item for its weight: alarm, change, telemetry or (default) KPI."""
    from .dictionary import alarms, change_types, telemetry
    if name in alarms():
        return "alarm"
    if name in change_types():
        return "change"
    if name in telemetry():
        return "tel"
    return "kpi"


def score_cell(card, view, cell):
    """Signature score of one card on one cell, with the item-by-item matches (shown in the UI and used as
    the explain step's data fit). -9 means no data or no agreeing abnormal item: the card does not apply.
    """
    tot, n_data, pos, items = 0.0, 0, 0, []
    for sig in card.meta.get("signature", []) or []:
        name, exp = sig["name"], sig["expect"]
        st, info = view.state(name, cell)
        m = match(exp, st)
        if st != "n/a":
            n_data += 1
        tot += W_KIND[_kind(name, view)] * m
        if m > 0.5 and exp not in ("normal", "absent"):
            pos += 1
        items.append({"name": name, "expect": exp, "observed": st, "match": m})
    sc = -9.0 if n_data == 0 or pos == 0 else tot / math.sqrt(n_data)
    return {"id": card.id, "score": round(sc, 3), "cell": cell, "items": items, "positives": pos}


def score_card(card, view):
    """Best score of the card over the focus cells."""
    return max((score_cell(card, view, c) for c in view.focus), key=lambda r: r["score"])


def shortlist(view, k_per_cell=3, k_max=12):
    """Returns (shortlist ids, best score per card sorted). The shortlist takes the top 3 cards of each focus cell (a
    case can hold more than one anomaly), then the best remaining cards overall, then the confused_with and causes ids
    of the top 3 that have some support themselves."""
    cards = all_cards()
    per = {c: sorted((score_cell(card, view, c) for card in cards.values()), key=lambda r: -r["score"]) for c in view.focus}
    best = {}
    for rows in per.values():
        for r in rows:
            if r["id"] not in best or r["score"] > best[r["id"]]["score"]:
                best[r["id"]] = r
    scores = sorted(best.values(), key=lambda r: -r["score"])
    out = []
    for c in view.focus:
        for r in [r for r in per[c] if r["score"] > -9][:k_per_cell]:
            if r["id"] not in out:
                out.append(r["id"])
    for r in scores:
        if len(out) >= 8:
            break
        if r["score"] > -9 and r["id"] not in out:
            out.append(r["id"])
    out.sort(key=lambda i: -best[i]["score"])
    for r in [r for r in scores if r["score"] > -9][:3]:
        c = cards[r["id"]]
        for rel in (c.meta.get("confused_with") or []) + (c.meta.get("causes") or []):
            if rel in cards and rel not in out and best[rel]["score"] > 0 and len(out) < k_max:
                out.append(rel)
    return out[:k_max], scores
