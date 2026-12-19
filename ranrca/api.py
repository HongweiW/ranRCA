"""ranRCA public interface.

Two entry points:

* stored network (batch, 15-min PM / FM / changes / telemetry in the generator's layout):

      from ranrca import api
      cases = api.scan("data/generated/net2")                 # detector: list of cases
      result = api.diagnose_case("data/generated/net2", "C012")

* live snapshot of one cell (the oCUDU demo, an OSS threshold alarm):

      result = api.diagnose_snapshot(cell="gNB-1/Cell-1", items={...}, alarms=[...], changes=[...], mode="full")

Every result has `answer.ranked_roots` (incident id from knowledge/taxonomy.md, confidence, evidence),
`answer.grouped_symptoms`, the signature `shortlist`, the hypothesis `board` (full mode), token usage and timing.
Modes: rules (no LLM, instant), tools (one LLM call), full (per-candidate tests + verdict + gates).
"""
from functools import lru_cache

from harness import detect
from harness.agent import Agent
from harness.cards import all_cards
from harness.features import Baselines
from harness.store import NetStore

from .snapshot import SnapshotView


@lru_cache(maxsize=4)
def _net(path):
    store = NetStore(path)
    return store, Baselines(store)


def scan(net_path):
    """Run the detector over a stored network: list of Case (cid, t0, t1, sites, cells, events)."""
    store, base = _net(str(net_path))
    return detect.scan(store, base)


def diagnose_case(net_path, case_id, mode="full", think=True):
    store, base = _net(str(net_path))
    case = next(c for c in detect.scan(store, base) if c.cid == case_id)
    return Agent(store, base, mode=mode, think_verdict=think).run(case)


def diagnose_snapshot(cell, items, alarms=(), changes=(), context="", mode="full", think=True, label="snapshot"):
    view = SnapshotView(cell, items, alarms, changes, context, label)
    return Agent(None, None, mode=mode, think_verdict=think).run_view(view, label)


def sop(incident_id):
    """SOP workflow id of an incident (last column of knowledge/taxonomy.md), e.g. ran_interference_mitigation."""
    import re
    from harness.cards import K
    m = re.search(rf"^\| {re.escape(incident_id)} \|.*\| ([a-z0-9_]+) \|\s*$", (K / "taxonomy.md").read_text(), re.M)
    if m:
        return m.group(1)
    m = re.search(rf"'(ranrca_[a-z0-9_]+)': .{{0,200}}?Problem Codes: {re.escape(incident_id)}\b", (K / "sop_additions.py").read_text())
    return m.group(1) if m else ""


def card(incident_id):
    """The interpretation card (front matter + sections) of an incident, e.g. for a NOC agent's next steps."""
    c = all_cards()[incident_id]
    return {"id": c.id, "meta": c.meta, "sections": c.sections}
