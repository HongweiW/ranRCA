"""Link a new case to an incident that is already open (user decision, 2026-12-20: show it as linked, do not merge).

A long incident can open a second case: ducting comes back on the next night, an alarm arrives after the first case
was opened, an outage is followed by its recovery churn. The second case keeps its own answer, and gets
`linked_to` = the earlier case with the reason, so the operator sees "probably the same incident as C012" and decides.

Rule (plain, in code): case B is linked to an earlier case A when
  - B's first cause is the same incident as one of A's shown causes (band high, medium or low), or both name the same
    area-wide incident;
  - they share a site, or (for an area-wide cause) a hub area;
  - B starts no later than LINK_GAP after A ends;
  - the cause is a fault: a benign or planned event (data gap, special event, maintenance) is not linked, because two
    of them a day apart are separate events (net1 C030: two data-collection gaps 14 h apart).
The earliest such A is named; it is the case already open for that incident.

Role in ranRCA: the only step that looks across cases. It runs after every case of a scan has its answer:
eval/run_eval.py run_mode() calls link_cases() on the results, tools/reexplain.py on saved runs. The UI shows the link
on the case page and in the case list; score_links() in run_eval measures it.
"""
import pandas as pd

from .cards import all_cards, taxonomy
from .explain import SHOWN

LINK_GAP = pd.Timedelta("24h")
AREA_SCOPES = {"cluster", "area", "hub"}


def _areas(store, sites):
    """Hub areas (AREA-H1...) of a set of sites, for linking area-wide causes such as ducting."""
    return {store.area_of(s) for s in sites if s in store.site_info.index}


def link_cases(store, cases, results):
    """Adds answer["linked_to"] = {"case", "incident", "reason"} to results whose case continues an earlier one.
    cases: detect.Case list; results: agent results (dicts with "case" and "answer"). Returns the number linked."""
    by = {r["case"]: r for r in results}
    order = sorted((c for c in cases if c.cid in by), key=lambda c: c.t0)
    cards = all_cards()
    n = 0
    for k, b in enumerate(order):
        ans = by[b.cid]["answer"]
        roots = [x for x in ans.get("ranked_roots") or [] if x.get("band", "medium") in SHOWN]
        if not roots:
            continue
        inc = roots[0]["incident"]
        if taxonomy().get(inc, ("", "root"))[1].split()[0] in ("benign", "process"):
            continue
        area_wide = inc in cards and cards[inc].meta.get("scope") in AREA_SCOPES
        for a in order[:k]:
            if b.t0 > a.t1 + LINK_GAP or b.t0 < a.t0:
                continue
            a_shown = [x["incident"] for x in by[a.cid]["answer"].get("ranked_roots") or []
                       if x.get("band", "medium") in SHOWN]
            if inc not in a_shown:
                continue
            shared = set(a.sites) & set(b.sites)
            if shared:
                where = f"shares site {sorted(shared)[0]}"
            elif area_wide and _areas(store, a.sites) & _areas(store, b.sites):
                where = f"same area {sorted(_areas(store, a.sites) & _areas(store, b.sites))[0]}"
            else:
                continue
            gap = b.t0 - a.t1
            when = "while it is still open" if gap <= pd.Timedelta(0) else f"{gap.total_seconds() / 3600:.0f} h after it ended"
            ans["linked_to"] = {"case": a.cid, "incident": inc,
                                "reason": f"same first cause {inc} as {a.cid}, {where}, starts {when}"}
            n += 1
            break
    return n
