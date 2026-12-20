"""Symptom grouping tool: which other incidents in the case are this root's cascade, and where.

Knowledge-driven, no LLM. For a root R:
  * effects: every incident S in R's `effects` (cascade map) whose signature matches on a cell or site of the case;
  * co-victims: other cells of the case where R's own signature matches (one interferer hitting several cells,
    ducting over an area, an event crowding several neighbours).
Site-scope incidents are reported once per site. The answer's grouped_symptoms are these proposals; the model's own
groups are kept beside them for the record, split by the cascade gate (harness/agent.py _add_groups).
"""
from .cards import all_cards, taxonomy
from .case import MISSING_RUN
from .shortlist import score_cell

SITE_SCOPES = {"site", "hub", "transport", "node"}
VICTIM_SCOPES = {"cell", "sector", "cluster", "cell_cluster"}
MIN_SCORE = 0.9
CO_VICTIM_MIN = 0.3
MAX_CELLS = 40
AREA_SCOPES = {"cluster", "area"}
MAX_AREA_CELLS = 80


def propose(view, root, min_score=MIN_SCORE, max_out=48):
    cards = all_cards()
    if root not in cards or not hasattr(view, "case"):
        return []
    if hasattr(view, "variant"):
        view = view.variant(gap_run=MISSING_RUN)   # an outage of a few hours inside a long case counts as missing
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

        def hit(r):
            # the lead (first) signature item is the card's own cell-level evidence; site and area items (alarms,
            # area telemetry) are shared by every cell around, so without the lead a cell is not a victim (net2
            # RNX-002: FDD n28 cells matched on the area's ducting index alone)
            lead = bool(r["items"]) and r["items"][0]["match"] >= 1.0 and r["items"][0]["observed"] != "low"
            return lead and r["score"] >= CO_VICTIM_MIN

        if rc.meta.get("scope") in AREA_SCOPES:
            # an area-wide cause (ducting, an interferer over a cluster) spreads past the cells the detector saw:
            # grow from every hit cell to its neighbours (net2 RNX-002: 20 victims, 2 in the case)
            todo = [c for c in near if hit(rows[c])]
            while todo and len(rows) < MAX_AREA_CELLS:
                for n in s.neighbours(todo.pop(0)):
                    if n not in rows and n in s.cell_site and len(rows) < MAX_AREA_CELLS:
                        rows[n] = score_cell(rc, view, n)
                        if rows[n]["score"] >= min_score:    # a grown cell needs the full score, not the lead
                            todo.append(n)
                        else:
                            rows.pop(n)
        for c in sorted(rows, key=lambda c: -rows[c]["score"]):
            if hit(rows[c]):
                add(root, c, "co-victim", rows[c]["score"])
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


SECOND_ROOT_MIN = 1.5


def propose_case(view, roots):
    """propose() for the first root, plus the co-victims of the second root when it is a separate incident (not in the
    first root's causes or effects) and they match strongly. A case can hold two concurrent incidents; which one the
    model ranks first varies run to run (net2 C040: a sector outage and ducting over 20 cells, ranked either way)."""
    if not roots:
        return []
    out = propose(view, roots[0])
    cards = all_cards()
    if len(roots) > 1 and roots[0] in cards and roots[1] in cards:
        c1 = cards[roots[0]].meta
        if roots[1] not in set((c1.get("effects") or []) + (c1.get("causes") or [])):
            have = {g["where"] for g in out}
            out += [{**g, "role": "co-victim (second root)"} for g in propose(view, roots[1])
                    if g["role"] == "co-victim" and g["where"] not in have and g["signature_score"] >= SECOND_ROOT_MIN]
    return out
