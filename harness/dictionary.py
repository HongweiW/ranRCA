"""The data dictionary (knowledge/dictionary): the names the cards and the tools share.

Role in ranRCA: the shared vocabulary. The shortlist uses it to weigh a signature item by kind (alarm, change,
telemetry, KPI), the case view to decide how to resolve a name, and the detector to read alarm severities. The
generator has its own copy (generator/ranrca_gen/dictionary.py) of the same YAML files.
"""
from functools import lru_cache
from pathlib import Path

import yaml

D = Path(__file__).resolve().parents[1] / "knowledge" / "dictionary"


@lru_cache(None)
def _load(name):
    """Parse one YAML file of knowledge/dictionary once per process."""
    return yaml.safe_load((D / name).read_text())


def alarms():
    """Alarm name -> definition (severity, object type, meaning) from fm_alarms.yaml."""
    return _load("fm_alarms.yaml")["alarms"]


def change_types():
    """Change-log event type -> definition from change_events.yaml (upgrades, parameter changes, maintenance...)."""
    return _load("change_events.yaml")["events"]


def telemetry():
    """Telemetry series name -> definition (unit, object, normal range) from telemetry.yaml."""
    return _load("telemetry.yaml")["telemetry"]


def kpis():
    """KPI name -> definition (formula over counters, unit) from kpis.yaml."""
    return _load("kpis.yaml")["kpis"]


def counters():
    """PM counter name -> definition (3GPP TS 28.552 name or vendor-specific VS.*) from pm_counters.yaml."""
    return _load("pm_counters.yaml")["counters"]
