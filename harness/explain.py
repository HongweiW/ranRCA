"""Explain the ranked causes: confidence band, data fit, links between causes, and an overall assessment.

The RCA does not have to settle on one root (user decision, 2026-12-20). It reports its top causes, each with a
confidence band, the data for and against it, what is uncertain, and how it relates to the other causes. When two
causes fit and one can cause the other (or the cards call them look-alikes), both stay at the top as a linked pair,
with the card's row that tells them apart as the next check.

Everything here runs in code after the deciding LLM call:

- Confidence band. The model's own confidence is badly calibrated: on the saved net2 final run, its answers rated
  0.7-0.9 were right 9 times in 76. The band is therefore set by plain rules over signals that track correctness,
  set on net1 (docs/findings.md has the table) and checked on net2 and the robustness variants:
    high      rank 1, model confidence >= 0.9, at least 0.2 above rank 2, and the incident is one of the two best
              signature matches. Right 16/17 on net1 when the rules were set; 24/24 on net2 and 19/20 on net1 in the
              ranked runs of 2026-12-20: "more than 9 in 10".
    medium    any other rank 1. 15/17 net1, then 28/33 net2 and 12/14 net1: "about 4 in 5".
    low       rank 2 that is one of the two best signature matches or that the model rates >= 0.9. 2/21 net1, then
              6/27 net2 and 2/22 net1: "about 1 in 5" (fewer on net1, where rank 1 is nearly always right).
    unlikely  everything else (rank 2 without that support, rank 3 and below). 0/47 net1, then 4/96 net2 and 1/51
              net1: "under 1 in 20".
  A padded cause (the model gave too few, the shortlist filled in) is "unlikely"; a padded rank 1 is "low".
- Data fit. The cause's card signature, read on the case (shortlist.score_card): which expected items are seen, which
  are contradicted, which have no data in this network. This is grounded by construction (tool values, not the
  model's words) and is where "what is not certain" comes from when data is missing.
- Links. Pairs of listed causes joined by the cascade map (one can cause the other) or by confused_with, with the
  "Telling it apart" row of either card as the check that separates them.
- Assessment. One line for the case: clear / linked pair / open / benign.

Role in ranRCA: the last step of an agent run (harness/agent.py run_view, after grouping). Its fields are what the
operator reads first: the UI's answer tab shows the assessment line, the bands and the data fit; eval/run_eval.py
scores top-1-or-pair, truth among shown causes and accuracy per band; harness/linking.py links repeat cases only on
shown causes. tools/reexplain.py re-runs it on saved answers without the LLM.
"""
from .cards import all_cards, taxonomy
from .shortlist import score_card

BANDS = ("high", "medium", "low", "unlikely")
SHOWN = ("high", "medium", "low")         # bands listed as probable causes; "unlikely" is "also considered"
BAND_TEXT = {"high": "more than 9 in 10", "medium": "about 4 in 5", "low": "about 1 in 5", "unlikely": "under 1 in 20"}


def _conf(r):
    """The model's own confidence of a cause as a float in [0, 1]; 0 when it is missing or not a number."""
    try:
        return max(0.0, min(1.0, float(r.get("confidence"))))
    except (TypeError, ValueError):
        return 0.0


def band_of(rank, conf, gap, sig_rank, padded):
    """The confidence band of the cause at `rank` (0-based) and the plain-language reason for it."""
    if padded:
        return ("low", "rank 1 filled in from the signature shortlist (the model named no cause)") if rank == 0 else \
               ("unlikely", "filled in from the signature shortlist, not named by the model")
    top2 = sig_rank <= 1
    if rank == 0:
        if conf >= 0.9 and gap >= 0.2 and top2:
            return "high", "first by a clear margin, and one of the two best signature matches"
        why = [w for w, bad in (("the model's lead over rank 2 is small", gap < 0.2),
                                ("the model is not sure", conf < 0.9),
                                ("not among the two best signature matches", not top2)) if bad]
        return "medium", "first, but " + "; ".join(why)
    if rank == 1 and (top2 or conf >= 0.9):
        return "low", "second, with " + ("a top-2 signature match" if top2 else "high model confidence")
    return "unlikely", ("third or lower" if rank >= 2 else "second, with weak signature support")


def _relation(a, b):
    """How card a relates to card b: 'can cause', 'can be caused by', 'look-alike of', or None."""
    cards = all_cards()
    ca, cb = cards.get(a), cards.get(b)
    if not ca or not cb:
        return None
    meta = lambda c, k: set(c.meta.get(k) or [])   # noqa: E731
    if b in meta(ca, "effects") or a in meta(cb, "causes"):
        return "can cause"
    if b in meta(ca, "causes") or a in meta(cb, "effects"):
        return "can be caused by"
    if b in meta(ca, "confused_with") or a in meta(cb, "confused_with"):
        return "look-alike of"
    return None


def tell_apart(a, b):
    """The card row that separates a from b ('Telling it apart' of either card), as one sentence."""
    cards = all_cards()
    for x, y in ((a, b), (b, a)):
        c = cards.get(x)
        if not c:
            continue
        for look, disc, this_if in c.lookalikes():
            if y in look:
                return f"{disc} (it is {x} when: {this_if})"
    return ""


def data_fit(view, inc):
    """The card's signature read on the case: items seen as expected, contradicted, and without data."""
    c = all_cards().get(inc)
    if not c or not (c.meta.get("signature") or []):
        return {"fits": [], "conflicts": [], "no_data": []}
    r = score_card(c, view)
    fits, conflicts, nodata = [], [], []
    for it in r["items"]:
        txt = f"{it['name']}: expected {it['expect']}, seen {it['observed']}"
        if it["observed"] == "n/a":
            nodata.append(it["name"])
        elif it["match"] > 0.5:
            if it["expect"] not in ("normal", "absent"):
                fits.append(txt)
        elif it["match"] < 0.2:
            conflicts.append(txt)
    return {"fits": fits, "conflicts": conflicts, "no_data": nodata, "cell": r["cell"], "score": r["score"]}


def explain(ans, view, sig_order):
    """Add band, data fit and links to every ranked cause, and the case assessment. sig_order: incident ids in
    signature-score order (best first).

    Mutates ans in place and returns it: each ranked cause gains band, band_reason, name, role,
    signature_rank, data_fit, links and a filled 'uncertain'; ans gains 'assessment'. Must run after grouping, because
    the assessment checks grouped_symptoms.
    """
    roots = ans.get("ranked_roots") or []
    tax = taxonomy()
    confs = [_conf(r) for r in roots]
    for k, r in enumerate(roots):
        inc = r["incident"]
        gap = confs[k] - (confs[k + 1] if k + 1 < len(confs) else 0.0)
        sr = sig_order.index(inc) if inc in sig_order else 99
        r["band"], r["band_reason"] = band_of(k, confs[k], gap, sr, bool(r.get("padded")))
        r["name"] = tax.get(inc, ("?",))[0]
        r["role"] = tax.get(inc, ("", "?"))[1].split()[0] if inc in tax else "?"
        r["signature_rank"] = sr + 1 if sr < 99 else None
        try:
            r["data_fit"] = data_fit(view, inc)
        except Exception as e:           # a view without some item kinds (live snapshot): no data fit, no failure
            r["data_fit"] = {"fits": [], "conflicts": [], "no_data": [], "error": repr(e)}
        if not str(r.get("uncertain") or "").strip():
            nd = r["data_fit"].get("no_data") or []
            r["uncertain"] = (f"no data for {', '.join(nd[:4])}" if nd else "") or "not stated"
        r["links"] = []
    for k, r in enumerate(roots):
        for j, o in enumerate(roots):
            if j == k:
                continue
            rel = _relation(r["incident"], o["incident"])
            if rel:
                r["links"].append({"incident": o["incident"], "relation": rel,
                                   "tell_apart": tell_apart(r["incident"], o["incident"])})
    ans["assessment"] = assess(roots, ans.get("grouped_symptoms") or [])
    return ans


def assess(roots, groups=()):
    """One line for the whole case. Order: benign, clear (rank 1 high), linked pair, cause with consequence, open.
    A linked pair is two shown causes that can both be a root (card role root) and that the cascade map joins: the
    data fits both, and which one started it is the open question (CMP-008 starving the DU vs RNX-018 DU overload).
    Not a pair: a cause next to its own symptom card (PWR-001 with PWR-003 battery discharge), and a first cause whose
    downstream second cause the grouping tool already found as its consequence on the case (net2 C021: GPS loss at
    13:30, the sector outage it caused at 13:31). Then the order is settled and the line says so."""
    shown = [r for r in roots if r.get("band") in SHOWN]
    if not shown:
        return {"kind": "open", "text": "No cause is supported well enough; the list is what was considered."}
    top = shown[0]
    if top.get("role") in ("benign", "process"):
        return {"kind": "benign", "text": f"Most likely no fault: {top['incident']} {top['name']} ({top['band']})."}
    if top["band"] == "high":
        return {"kind": "clear", "text": f"{top['incident']} {top['name']} ({BAND_TEXT['high']} right in tests)."}
    pair = next((o for o in shown[1:2] if o.get("role") == "root" and top.get("role") == "root"
                 and any(l["incident"] == o["incident"] and l["relation"] in ("can cause", "can be caused by")
                         for l in top["links"])), None)
    if pair:
        rel = next(l for l in top["links"] if l["incident"] == pair["incident"])
        first, second = (top, pair) if rel["relation"] == "can cause" else (pair, top)
        grouped = [g for g in groups if g.get("incident") == second["incident"]]
        if first is top and grouped:
            where = ", ".join(sorted({str(g.get("where")) for g in grouped})[:3])
            return {"kind": "cause with consequence",
                    "text": f"{top['incident']} {top['name']} is first ({top['band']}); {second['incident']} "
                            f"{second['name']} on {where} is its consequence (grouped under it)."}
        txt = (f"Linked pair: {first['incident']} {first['name']} can cause {second['incident']} {second['name']}; both "
               f"fit the data, and the data does not clearly show which came first.")
        if rel["tell_apart"]:
            txt += f" To tell them apart: {rel['tell_apart']}"
        return {"kind": "linked pair", "text": txt, "pair": [first["incident"], second["incident"]]}
    alt = ", ".join(f"{o['incident']} ({o['band']})" for o in shown[1:]) or "none shown"
    return {"kind": "open", "text": f"{top['incident']} {top['name']} is first ({top['band']}); alternatives: {alt}."}
