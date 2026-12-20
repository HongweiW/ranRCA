# eval/pilot/: the M1 card pilot

Before writing all 92 cards, this pilot asked: does the card format actually help the local Nemotron find the right
root cause? Five hand-made anomaly summaries were scored with and without cards. The answer (yes, with a shortlist
from code instead of the bare taxonomy) shaped the harness. Conclusions: [FINDINGS.md](FINDINGS.md).

```bash
.venv/bin/python eval/pilot/run_pilot.py [--runs 3] [--think]
```

| Path | What it is | Its purpose in ranRCA |
|---|---|---|
| `run_pilot.py` | Sends each scenario to the model in modes `bare` (taxonomy only), `cards` (all pilot cards in one prompt) and `structured` (shortlist, then test each candidate against its card); scores top-1 / top-3 and cascade recall | The M1 go / no-go experiment |
| `FINDINGS.md` | What the pilot showed and the decisions taken from it | Why the harness shortlists in code and never lets the model pick from the bare taxonomy |
| `scenarios/S1_external_interference.md` … `S5_pim.md` | Five hand-made anomaly summaries in the shape the harness later produces, each with its truth (root, cascade group) in the front matter: external interference, sleeping cell, mains failure, data gap, PIM | The test inputs; they cover a radio fault, a silent fault, a site-wide fault, a non-fault and a load-dependent fault |
| `results/*.json` | Saved pilot runs (default, `-think`, `-structured`), 2026-12-18 | The record behind FINDINGS.md |
