"""SnapshotView: a case built from measured values instead of a stored network.

For live systems (the oCUDU demo, an OSS feed) that hand over one cell's current values and their healthy baseline
rather than weeks of 15-min PM. Every item uses the dictionary names of the cards; items the caller does not measure
are "n/a", and the summary says so, so that the model does not reason from absent evidence.

    view = SnapshotView(cell="gNB-1/Cell-1",
                        items={"VS.UL.IoTMean": (9.5, 0.4), "iot_narrowband_index": 14.0, "ul_bler_initial": (22, 6)},
                        alarms=[{"alarm": "RX_HIGH_RTWP", "object": "gNB-1/Cell-1", "raised": "12:00:05"}],
                        changes=[], context="lab cell, n78 TDD, 106 PRBs, one UE")

Item values: (value, baseline) or value alone (absolute thresholds only), or a state string from
harness.features ("rise", "present", ...).

Role in ranRCA: lets the same agent run on live data. ranrca.api.diagnose_snapshot builds one and passes it to
Agent.run_view; it offers the interface the agent, shortlist and explain step need (focus, state, state_any, facts,
fact_text, summary).
"""
from harness import kpi as K
from harness.case import CaseView
from harness.features import HIGH, LOW

STATES = {"rise", "drop", "high", "low", "zero", "normal", "missing", "present", "absent", "n/a"}
REL = 0.25            # relative change that counts when the item has no minimum spread in kpi.SPEC


def classify_value(name, value, base=None):
    """State of one measured value against its baseline and the cards' absolute thresholds."""
    if value is None:
        return "n/a", {}
    info = {"value": value, "baseline": base}
    hi, lo = HIGH.get(name), LOW.get(name)
    if hi is not None and value > hi:
        return "high", info
    if lo is not None and value < lo:
        return "low", info
    if base is None:
        return "normal", info
    unit, bad, spread, _ = K.SPEC.get(name, ("", "both", None, ".2f"))
    if abs(base) > 1e-9 and abs(value) < 1e-9 and bad == "down":
        return "zero", info
    tol = 3 * spread if spread else REL * max(abs(base), 1e-6)
    if value - base > tol:
        return "rise", info
    if base - value > tol:
        return "drop", info
    return "normal", info


class SnapshotView:
    """A one-cell case from measured items, alarms and changes; offers the CaseView interface the agent and tools need.
    """
    def __init__(self, cell, items, alarms=(), changes=(), context="", label="snapshot"):
        self.cell, self.label, self.context = cell, label, context
        self.focus = [cell]
        self.alarms, self.changes = list(alarms), list(changes)
        self.items = {}
        for name, v in items.items():
            if isinstance(v, str) and v in STATES:
                self.items[name] = (v, {"object": cell})
            else:
                val, base = v if isinstance(v, (tuple, list)) else (v, None)
                st, info = classify_value(name, val, base)
                info["object"] = cell
                self.items[name] = (st, info)
        self.facts = {}

    fact_text = staticmethod(CaseView.fact_text)

    def state(self, name, obj=None):
        """State of an item: the measured one, else an alarm or change from the given lists (present / absent), else n/a.
        """
        from harness.dictionary import alarms as alarm_dict, change_types
        if name in self.items:
            st, info = self.items[name]
        elif name in alarm_dict():
            hit = [a for a in self.alarms if a.get("alarm") == name]
            st, info = (("present", {"object": hit[0].get("object", self.cell), "raised": hit[0].get("raised", "?"),
                                     "cleared": hit[0].get("cleared", "active")}) if hit else ("absent", {}))
        elif name in change_types():
            hit = [c for c in self.changes if c.get("type") == name]
            st, info = (("present", {"object": hit[0].get("object", self.cell), "time": hit[0].get("time", "?"),
                                     "detail": hit[0].get("detail", "")}) if hit else ("absent", {}))
        else:
            st, info = "n/a", {"object": self.cell}
        self.facts.setdefault(name, []).append({"object": obj or self.cell, "state": st, **info})
        return st, info

    def state_any(self, name):
        """Same as state(): a snapshot has one cell, so there is no choice of object."""
        return self.state(name)

    def summary(self, extra_items=()):
        """The anomaly summary of the snapshot: abnormal and normal items, alarms, changes, and what the cards ask about
        but was not measured.
        """
        out = [f"ANOMALY SUMMARY {self.label}", f"Cell {self.cell}. {self.context}".rstrip(),
               "Values are the current measurement against the cell's own healthy baseline. Items not listed were not "
               "measured on this system: treat them as unknown, not as normal.", "", "Abnormal:"]
        ab = [self.fact_text(n, st, i) for n, (st, i) in self.items.items() if st not in ("normal", "n/a")]
        out += [f"- {x}" for x in ab] or ["- none"]
        out += ["", "Normal:"]
        out += [f"- {self.fact_text(n, st, i)}" for n, (st, i) in self.items.items() if st == "normal"] or ["- none"]
        out += ["", "Alarms:"]
        out += [f"- {a.get('alarm')} on {a.get('object', self.cell)} raised {a.get('raised', '?')}" for a in self.alarms] or ["- none"]
        out += ["", "Changes:"]
        out += [f"- {c.get('type')} on {c.get('object', self.cell)} at {c.get('time', '?')}: {c.get('detail', '')}"
                for c in self.changes] or ["- none"]
        asked = [n for n in extra_items if n not in self.items]
        if asked:
            out += ["", "Items the candidate cards ask about:"]
            for n in asked:
                st, info = self.state(n)
                out.append(f"- {self.fact_text(n, st, info) if st != 'n/a' else n + ': not measured on this system'}")
        return "\n".join(out)
