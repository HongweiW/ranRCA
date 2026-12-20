"""ranRCA public interface.

Two entry points:

* stored network (batch, 15-min PM / FM / changes / telemetry in the generator's layout):

      from ranrca import api
      cases = api.scan("data/generated/net2")                 # detector: list of cases
      result = api.diagnose_case("data/generated/net2", "C012")

* live snapshot of one cell (the oCUDU demo, an OSS threshold alarm):

      result = api.diagnose_snapshot(cell="gNB-1/Cell-1", items={...}, alarms=[...], changes=[...], mode="full")

Every result has `answer.ranked_roots`: the probable causes, each with its incident id (knowledge/taxonomy.md), a
confidence band set in code (high / medium / low / unlikely, harness/explain.py), evidence for and against, what is
not certain, the next check, the card signature read on the data and its links to the other causes; plus
`answer.assessment` (clear / linked pair / cause with consequence / open / benign), `answer.grouped_symptoms`, the
signature `shortlist`, token usage, timing and the trace. Linking a case to an earlier open one needs all cases of a
scan: call harness.linking.link_cases on the results.
Modes: rules (no LLM, instant), tools (one LLM call), full (the deciding call inside the code gates, grouping tool,
explain step), board (per-candidate tests, kept for the record).

Role in ranRCA: the clean interface of brief decision 8, so the selfHealing-AIRAN demo or a NOC agent can use ranRCA
without knowing the harness. ranrca/adapters/ocudu.py is built on it.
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
    """Store and baselines of a network, cached for the 4 most recent paths (loading net2 takes seconds)."""
    store = NetStore(path)
    return store, Baselines(store)


def scan(net_path):
    """Run the detector over a stored network: list of Case (cid, t0, t1, sites, cells, events)."""
    store, base = _net(str(net_path))
    return detect.scan(store, base)


def diagnose_case(net_path, case_id, mode="full", think=True):
    """Detect the network's cases and diagnose one by id; returns the agent result (harness/agent.py)."""
    store, base = _net(str(net_path))
    case = next(c for c in detect.scan(store, base) if c.cid == case_id)
    return Agent(store, base, mode=mode, think_verdict=think).run(case)


def diagnose_snapshot(cell, items, alarms=(), changes=(), context="", mode="full", think=True, label="snapshot"):
    """Diagnose one live cell snapshot (ranrca/snapshot.py); the same answer shape as a stored case, without grouping.
    """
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
