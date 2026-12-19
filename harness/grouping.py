"""Symptom grouping tool: which other incidents in the case are this root's cascade, and where.

Knowledge-driven, no LLM. For a root R:
  * effects: every incident S in R's `effects` (cascade map) whose signature matches on a cell or site of the case;
  * co-victims: other cells of the case where R's own signature matches (one interferer hitting several cells,
    ducting over an area, an event crowding several neighbours).
Site-scope incidents are reported once per site. The answer's grouped_symptoms are these proposals; the model's own
groups are kept beside them for the record, split by the cascade gate (harness/agent.py _add_groups).
"""
from .cards import all_cards, taxonomy
from .shortlist import score_cell

SITE_SCOPES = {"site", "hub", "transport", "node"}
VICTIM_SCOPES = {"cell", "sector", "cluster", "cell_cluster"}
MIN_SCORE = 0.9
CO_VICTIM_MIN = 0.3
MAX_CELLS = 40


def propose(view, root, min_score=MIN_SCORE, max_out=32):
    cards = all_cards()
    if root not in cards or not hasattr(view, "case"):
        return []
    s = view.s
    cells = [c for c in view.case.cells if c in s.cell_site][:MAX_CELLS]
    sites = sorted({s.cell_site[c] for c in cells})
    rc = cards[root]
    out, seen = [], set()

    def add(inc, where, role, score):
        if where not in seen:              # one proposal per object: the first (co-victim, then best effect) wins
            seen.add(where)
            out.append({"incident": inc, "where": where, "role": role, "signature_score": round(score, 2)})

    roles = taxonomy()
    root_role = roles.get(root, ("", ""))[1]
    best = {c: score_cell(rc, view, c)["score"] for c in cells}
    root_cell = max(best, key=best.get) if best else None
    root_site = s.cell_site.get(root_cell)
    seen.add(root_cell)
    if rc.meta.get("scope") in VICTIM_SCOPES and root_cell:
        # co-victims may be too mildly hit for the detector: look at the root cell's site and first-tier neighbours
        # too. A co-victim needs the card's lead (first) signature item to agree and an overall positive score.
        near = list(dict.fromkeys(cells + s.site_cells[root_site] + list(s.neighbours(root_cell))))[:MAX_CELLS]
        rows = {c: score_cell(rc, view, c) for c in near}
        for c in sorted(near, key=lambda c: -rows[c]["score"]):
            r = rows[c]
            lead = bool(r["items"]) and r["items"][0]["match"] >= 1.0 and r["items"][0]["observed"] != "low"
            if r["score"] >= min_score or (lead and r["score"] >= CO_VICTIM_MIN):
                add(root, c, "co-victim", r["score"])
    if "benign" in root_role or "process" in root_role:
        return out[:max_out]                # a benign event or planned work is not a fault cascade
    cand, cell_effects = [], []
    for eff in rc.meta.get("effects") or []:
        ec = cards.get(eff)
        if ec is None or eff == root:
            continue
        scope, role = ec.meta.get("scope"), roles.get(eff, ("", ""))[1]
        if scope in SITE_SCOPES:
            for site in sites:
                sc = max(score_cell(ec, view, c)["score"] for c in s.site_cells[site][:3])
                if sc >= min_score:
                    cand.append((sc, eff, site))
        elif "symptom" in role:
            cell_effects.append(ec)
    # cell-level effects only on the root's site and on sites the root took down: traffic spilling onto neighbours
    # is real but is the neighbours absorbing load, not a separate incident a NOC would group
    hit_sites = {root_site} | {w for _, _, w in cand}
    for ec in cell_effects:
        for c in cells:
            if s.cell_site[c] in hit_sites:
                sc = score_cell(ec, view, c)["score"]
                if sc >= min_score:
                    cand.append((sc, ec.id, c))
    for sc, eff, where in sorted(cand, reverse=True):
        add(eff, where, "symptom", sc)
    return out[:max_out]
