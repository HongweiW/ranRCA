"""Read the data dictionary (the data contract). The generator never reads the knowledge cards.

Role in ranRCA: the contract between generator and harness. Both sides use the same counter, alarm, change and
telemetry names, so every counter column the generator writes is one the harness can resolve; alarm delay, reliability
and severity here are what make FM realistically late and lossy.
"""
import re
from functools import lru_cache
from pathlib import Path

import yaml

D = Path(__file__).resolve().parents[2] / "knowledge" / "dictionary"


@lru_cache(None)
def load(name):
    """Parse one dictionary YAML file once."""
    return yaml.safe_load((D / name).read_text())


def counters():
    """PM counter definitions (name -> spec with scope and 'per' expansions)."""
    return load("pm_counters.yaml")["counters"]


def expansions():
    """Named expansion value lists (5QI, slice, bins, branches...)."""
    return load("pm_counters.yaml")["expansions"]


def sub_names(name):
    """Expanded sub-counter suffix lists of a counter, e.g. [['5QI1','5QI5','5QI9'], ['eMBB','URLLC','mIoT']]."""
    out = []
    for p in counters()[name].get("per", []) or []:
        if isinstance(p, dict):
            (_, vals), = p.items()
        else:
            vals = expansions()[p]
        out.append(list(vals))
    return out


def alarms():
    """Alarm definitions (severity, delay, reliability)."""
    return load("fm_alarms.yaml")["alarms"]


def change_types():
    """Change-log event types."""
    return load("change_events.yaml")["events"]


def telemetry():
    """Telemetry series definitions."""
    return load("telemetry.yaml")["telemetry"]


def alarm_delay_minutes(name, rng):
    """Sample the raise delay of an alarm from its dictionary `delay` text."""
    txt = str(alarms()[name].get("delay", "< 1 min"))
    if "immediate" in txt:
        return 0.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*(min|h)", txt)
    if m:
        lo, hi, u = float(m.group(1)), float(m.group(2)), m.group(3)
        v = rng.uniform(lo, hi)
        return v * 60 if u == "h" else v
    m = re.search(r"<\s*(\d+(?:\.\d+)?)\s*(min|h)", txt)
    if m:
        v = rng.uniform(0, float(m.group(1)))
        return v * 60 if m.group(2) == "h" else v
    return rng.uniform(0, 1)


def alarm_reliability(name):
    """Probability that a fault actually raises this alarm (default 0.9): lost alarms are part of the realism."""
    return float(alarms()[name].get("reliability", 0.9))


def alarm_severity(name):
    """The alarm's severity from the dictionary (default MINOR)."""
    return alarms()[name].get("severity", "MINOR")
