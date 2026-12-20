# tests/: unit tests

Fast tests that need no LLM and no generated network, so they run anywhere in a few seconds:

```bash
.venv/bin/python -m pytest
```

The full end-to-end check is an evaluation run (`eval/run_eval.py`), which needs the LLM and a generated network.

| File | What it protects | Its purpose in ranRCA |
|---|---|---|
| `test_explain.py` | The confidence-band rules, the case assessment kinds (clear, linked pair, cause with consequence…) and case linking | Guards the output format agreed in the 2026-12-20 review (`harness/explain.py`, `harness/linking.py`) |
| `test_snapshot.py` | Value classification against thresholds and baselines, signature matching, unknown snapshot items staying `n/a`, SOP lookup, and the oCUDU adapter (a narrowband jammer gives RAN-003; a healthy cell raises nothing) | Guards the live-snapshot path the oCUDU demo uses (`ranrca/snapshot.py`, `ranrca/adapters/ocudu.py`, `harness/features.py`) |
