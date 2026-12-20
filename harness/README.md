# harness/: the RCA engine

This folder is the engine of ranRCA. It takes a network's raw data (PM counters, alarms, change log, telemetry) and
returns, for each suspected incident, its ranked probable causes with a confidence band, the reasons, the grouped
cascade and links to earlier cases. Tools in code do all the number work; the knowledge cards (`knowledge/cards/`)
say how to read the numbers; the local LLM makes the judgement call between the candidates.

One diagnosis runs in this order:

```
store.py  →  kpi.py / features.py  →  detect.py  →  case.py  →  shortlist.py  →  agent.py (+ llm.py)
 data         KPIs, baselines,         cases:         item states,   ~12 candidate     deciding LLM call
              item states              where/when     anomaly summary cards             inside code gates
                                                                                              ↓
                                           linking.py  ←  explain.py  ←  grouping.py
                                           repeat cases    bands, links,   cascade members
                                                           assessment
```

Callers: `eval/run_eval.py` (scored runs), `ui/server.py` (live runs in the UI), `ranrca/api.py` (the public
interface). Design notes: [docs/harness.md](../docs/harness.md).

| File | What it does | Its purpose in ranRCA |
|---|---|---|
| `store.py` | `NetStore`: read-only access to one network directory (topology, PM, FM, changes, telemetry); computes KPIs once and caches them under `<net>/cache/` | The bottom of the data path. Everything else reads data through it, so the same harness runs on generated or real data in the same layout |
| `kpi.py` | Turns ~300 raw PM counters per cell into ~70 KPIs with the formulas from `knowledge/dictionary/kpis.yaml`; `SPEC` says how to read each KPI; `DETECT` lists what the detector scans | The KPIs the detector scans and the cards name in their signatures |
| `features.py` | Baselines (same 15-min slot on earlier days of the same day type, median and robust spread) and the item states (rise, drop, high, low, zero, normal, missing, present, absent, n/a); `match()` compares a state with what a card expects | The step from numbers to evidence words the shortlist, grouping and explain step can compare |
| `dictionary.py` | Loads the data dictionary YAML files | The shared names: tells the tools whether a name is an alarm, change, telemetry series or KPI |
| `detect.py` | Scans every cell for KPI deviations, missing PM and lasting alarms, and clusters them into cases (C000, C001, … in onset order) | Step one: says *where and when* something is off. A fault it misses can never be diagnosed |
| `case.py` | `CaseView`: resolves every item a card can name into a state with its numbers, and writes the anomaly summary (the text the LLM reads) | The bridge between data and judgement. Every number the model sees comes from here; the grounding gate checks the model's quotes against it |
| `cards.py` | Loads the incident and check cards: front matter (signature, causes, effects, confused_with…) and body sections | The knowledge side: front matter drives the code tools, the body goes into the prompt |
| `shortlist.py` | Scores every card's signature against the case, then adds look-alikes and upstream causes of the best matches | Narrows 92 cards to ~12 candidates without an LLM; `rules` mode answers with this order alone |
| `agent.py` | The RCA agent: modes `rules`, `bare`, `tools`, `full`, `board`; prompts; the deciding LLM call; code gates (taxonomy, grounding, cascade); calls grouping and explain | The centre of a diagnosis. `full` is the harness as shipped; the other modes are the ablation. Prompt text here changes model behaviour: measure any wording change |
| `llm.py` | OpenAI-compatible client for the local Nemotron (vLLM); counts tokens, parses one JSON answer | The only place that talks to the model; its usage records feed the cost figures and the UI's message view |
| `grouping.py` | For the chosen root: which other incidents in the case are its cascade (`effects` that match) and which other cells are co-victims | Answers "what else is this incident doing?", so the operator fixes one thing instead of ten |
| `explain.py` | After the LLM call: confidence band per cause (set by rules in code, not the model's own number), data fit, links between causes, overall assessment | Turns the answer into top causes + confidence + reasons + uncertainty, as agreed in the 2026-12-20 review |
| `linking.py` | Links a new case to an earlier open case with the same fault on the same site (shown as linked, never merged) | Lets the operator see "probably the same incident as C012" for repeat or late cases |
| `__init__.py` | Empty package marker | Makes `harness` importable |
