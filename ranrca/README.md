# ranrca/: the public interface

The package other projects import. It wraps the harness behind a few calls, so a caller does not need to know about
stores, cases or modes. It serves two kinds of input: a stored network (weeks of 15-min data, batch) and a live
snapshot of one cell (the oCUDU demo, an OSS threshold alarm). Details: [docs/integration.md](../docs/integration.md).

```python
from ranrca import api
cases = api.scan("data/generated/net2")                       # detector: list of cases
result = api.diagnose_case("data/generated/net2", "C012")     # ranked causes for one case
result = api.diagnose_snapshot(cell="gNB-1/Cell-1", items={...}, alarms=[...])
```

| File | What it does | Its purpose in ranRCA |
|---|---|---|
| `api.py` | `scan()`, `diagnose_case()`, `diagnose_snapshot()`, `sop()` (the incident's workflow text) and `card()` | The one stable entry point. Every result carries `answer.ranked_roots` (causes with bands, evidence, uncertainty, next check, links) and `answer.assessment` |
| `snapshot.py` | `SnapshotView`: a case built from current values and their baselines instead of a stored network; items the caller does not measure are `n/a`, and the summary says so | Lets the same agent, cards and gates work on a live system that only has "now vs healthy" values |
| `adapters/ocudu.py` | Maps the oCUDU demo's KPM snapshot counters onto ranRCA dictionary names and offers a drop-in `classify()` for the demo's `incident_classifier.py` (rules mode, no LLM, ~10 ms) | The M5 hand-off: the demo (`~/selfHealing-AIRAN/ocudu_demo`) can use ranRCA instead of its hand-written rules without other changes |
| `__init__.py`, `adapters/__init__.py` | Empty package markers | Make `ranrca` and `ranrca.adapters` importable |
