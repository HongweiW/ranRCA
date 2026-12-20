# ranRCA: project brief

Agreed scope, 2026-12-18. This is the reference for what ranRCA is and is not; change it when a decision changes.

## Problem

The selfHealing-AIRAN demo (`~/selfHealing-AIRAN/ocudu_demo`) identifies incidents with hand-written rules over about 20
counters and 4 alarm types (`agentran_ocudu/incident_classifier.py`, `telemetry/catalogue.yaml`). A real network reports
hundreds of counters per cell every 15 min across many cells and dozens of incident types. ranRCA compresses and
correlates that data to find which incident is happening and its most likely root causes.

## Core idea: reverse the NOC SOPs

The NeMo NOC recipe SOPs (`~/Nemo/NemoSkills/recipes/noc-reasoning-agent/scripts/utils/reasoning_processes.py`) map
incident -> steps -> abstract tool (e.g. `query_rf_status()`), but never say which counters to check or how to read them.
ranRCA extends every step in scope with:
- the concrete data to check: PM counters (3GPP TS 28.552 names), FM alarms, change-log events, infrastructure telemetry;
- how to read it: absolute vs relative to baseline, direction, aggregation level (PRB / cell / site / neighbour),
  time pattern;
- what each "Expected Outcome" looks like in the data;
- what it rules in or out, and which other incidents it can cause or be caused by.

Reading that knowledge backwards gives data pattern -> candidate incidents, plus an incident <-> incident cascade and
confusability map.

## Decisions

| # | Topic | Decision |
|---|---|---|
| 1 | Output | Ranked probable causes with data evidence. Cascade symptoms are grouped under their root incident. Since 2026-12-20: no forced single root; the top 3-5 causes, each with a confidence band, the reasons, what is not certain and the next check; two causes that fit together are shown as a linked pair; duplicate cases are linked, not merged. |
| 2 | Spatial scope | Same cell/site plus first-tier neighbours (neighbour relation list; traffic and handovers move to neighbours when a cell fails). Cross-cell localisation (searching the whole network for the root) is deferred. |
| 3 | Incident scope | RAN SOPs (25) plus infrastructure: power, environment, backhaul/transport, compute/vRAN. Core and signaling are deferred. |
| 4 | Inputs | PM counters, FM alarms, CM/change log, infrastructure telemetry. The evaluation includes missing or late alarms. |
| 5 | Engine | LLM-centric agent on local Nemotron-3-Nano-30B-A3B (vLLM, 32k context) with a rich harness: tools do the number-crunching and compression; judgement lives in plain-language interpretation cards; fixed reasoning phases, a hypothesis/evidence board and process gates in code make up for limited CoT. Built for understandability, not speed. |
| 6 | Synthetic network | Medium: about 40 sites, 120-150 cells, about 300 PM counters per cell, 15-min intervals, 3-4 weeks of history, plus FM, change log and telemetry. The generator takes parameters so it can scale up. |
| 7 | Avoiding circular evaluation | Generator models mechanisms and confounders, kept separate from the cards; light domain review by the user at milestones; external anchors (oCUDU real counters, public datasets). |
| 8 | Relation to demo | Standalone project with a clean interface that can replace the demo's `incident_classifier.py` and feed its NOC agent. |
| 9 | Success metrics | Main: top-3 >= 85% and top-1 >= 65% on single faults; grouping F1 >= 0.8; ablation of Nemotron bare vs with tools vs with the full harness. Also reported: evidence quality, robustness, false alarms. Tracked: cost per incident. |
| 10 | Order | M1: full knowledge (counter dictionary, all cards, cascade map), with 2-3 pilot cards checked on Nemotron first to lock the format. M2: vertical slice of about 5 incidents end to end. Then widen to all incidents, robustness work, oCUDU and demo integration. |
| 11 | Knowledge location | Markdown cards in this repo (structured header plus plain-language body) are the source of truth; a rendered review copy is made at milestones. |
| 12 | Radio technology | NR SA only (TS 28.552), designed so an LTE layer can be added later. |
| 13 | Taxonomy | Extend beyond the NeMo SOPs as comprehensively as possible (e.g. sleeping cell, RACH failure, TDD remote interference/ducting, fronthaul loss, DU/CU processing faults). Additions live in ranRCA; the upstream recipe is not modified. |

## Sources

- 3GPP specs, parsed: `~/3gpp_data/sa5/parsed_specs/28.552.md` (V20.2.0), `32.425.md`, about 250 other SA5 specs
- NeMo NOC recipe SOPs (Apache-2.0): see above
- Demo catalogue and classifier: `~/selfHealing-AIRAN/ocudu_demo/telemetry/catalogue.yaml`

## Default tech stack (not discussed; change if needed)

Python 3.11+, Parquet files plus DuckDB for generated data, Markdown cards with YAML front matter, OpenAI-compatible
client to the local vLLM `nemotron` endpoint, local git repo.
