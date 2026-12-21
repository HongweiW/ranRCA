# ranRCA

Root-cause analysis for RAN incidents. ranRCA reverses NOC SOPs into readable interpretation cards that say which
counters, alarms, changes and telemetry to read for each incident, and how to read them. It then runs a local-LLM agent,
with a rich harness, over a synthetic NR SA network to list the probable causes of each incident with a confidence band, the reasons and
what is not certain, group cascading incidents under their cause, and link duplicate cases.

- Scope and decisions: [PROJECT_BRIEF.md](PROJECT_BRIEF.md)
- Plan and progress: [docs/PLAN.md](docs/PLAN.md)

## Layout

| Path | What |
|---|---|
| `knowledge/taxonomy.md` | All incident types in scope (NeMo SOPs plus ranRCA additions) |
| `knowledge/dictionary/` | Data dictionary: PM counters (TS 28.552), FM alarms, change events, infrastructure telemetry |
| `knowledge/cards/incidents/` | One interpretation card per incident: reversed and extended SOP |
| `knowledge/cards/checks/` | Reusable checks shared by many incidents (e.g. "is the IoT rise narrowband?") |
| `knowledge/cascade_map.md` | Which incident causes or masks which, and how to tell them apart |
| `harness/` | LLM agent harness: detector, case view, shortlist, per-candidate tests, board, verdict, gates, grouping, confidence bands, case linking (docs/harness.md) |
| `ranrca/` | Public interface `ranrca.api` (stored network or live snapshot) and the oCUDU demo adapter (docs/integration.md) |
| `generator/` | Synthetic NR SA network and fault generator (docs/generator.md); presets `slice`, `wide`, `quiet` |
| `eval/` | Evaluation runner and queue (`run_eval.py`, `run_all.sh`), results in `eval/results/`, summary in docs/results.md |
| `ui/` | Verification UI: overview, case explorer, per-case reasoning sequence and messages, component pages with code (docs/ui.md) |
| `tools/` | Knowledge lint, cascade map, SOP export, review builder, robustness variants (`perturb.py`), results builder |
| `tests/` | Unit tests (`.venv/bin/python -m pytest`) |

Each folder has its own `README.md` that says what every file in it does and what it is for in ranRCA. The card
folders are covered by `knowledge/cards/README.md`, because the loaders read every `.md` file inside them as a card.

## Quick start

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m generator.ranrca_gen --out data/generated/net1 --seed 7                   # M2 slice
.venv/bin/python -m generator.ranrca_gen --out data/generated/net2 --seed 11 --preset wide    # M3 wide
# local model: vLLM serving Nemotron at http://localhost:8000/v1 as "nemotron" (RANRCA_LLM_URL / RANRCA_LLM_MODEL)
PYTHONPATH=. .venv/bin/python eval/run_eval.py --net data/generated/net1 --modes rules,full
./start_ui.sh                                  # verification UI on http://127.0.0.1:8765 (or: PYTHONPATH=. .venv/bin/python ui/server.py)
PYTHONPATH=. .venv/bin/python tools/export_ui_snapshot.py   # offline copy: docs/explainer/ui-snapshot.html, opens with no server
```
