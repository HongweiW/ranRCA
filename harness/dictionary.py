"""The data dictionary (knowledge/dictionary): the names the cards and the tools share."""
from functools import lru_cache
from pathlib import Path

import yaml

D = Path(__file__).resolve().parents[1] / "knowledge" / "dictionary"


@lru_cache(None)
def _load(name):
    return yaml.safe_load((D / name).read_text())


def alarms():
    return _load("fm_alarms.yaml")["alarms"]


def change_types():
    return _load("change_events.yaml")["events"]


def telemetry():
    return _load("telemetry.yaml")["telemetry"]


def kpis():
    return _load("kpis.yaml")["kpis"]


def counters():
    return _load("pm_counters.yaml")["counters"]
