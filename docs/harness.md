# Harness (M2)

The harness turns raw network data into a ranked root-cause answer with the local Nemotron (vLLM, 32k context). Tools do
the number crunching and compression; judgement comes from the interpretation cards; fixed phases, a hypothesis board and
gates in code make up for the small model's limited reasoning.

```
.venv/bin/python eval/run_eval.py --net data/generated/net1 --modes rules,bare,tools,full --jobs 6
```

## Modules

| Module | Role |
|---|---|
| `harness/store.py` | Read-only access to one network: topology, KPIs per cell and ROP (computed once, cached in `<net>/cache/`), node PM, FM, change log, telemetry |
| `harness/kpi.py` | KPI formulas from `knowledge/dictionary/kpis.yaml`, plus how each KPI reads (unit, bad direction, minimum meaningful change) |
| `harness/features.py` | Baselines (same 15-min slot on earlier days of the same day type, up to 21 days; median and robust spread) and the match rules between a card's expected state and the observed state |
| `harness/detect.py` | Network-wide detector: KPI deviations held for 2 ROPs, missing PM, lasting alarms; per-cell episodes; clustering into cases |
| `harness/case.py` | One case: resolves any data item a card names (KPI, counter, node counter, alarm, change, telemetry) into a state with its numbers; writes the anomaly summary the LLM reads |
| `harness/cards.py` | Card loader: front matter, sections, fingerprint bullets, look-alike rows |
| `harness/shortlist.py` | Signature match over all 92 cards, plus look-alikes and causes of the best matches |
| `harness/agent.py` | Phases, hypothesis board, gates, ablation modes |
| `harness/grouping.py` | Cascade members of the chosen root (effects and co-victims), from the cards and the data |
| `harness/llm.py` | OpenAI-compatible client, token accounting, JSON parsing |

## Detector (the trigger)

It replaces the demo's four alarm rules. It says where and when something is off, not what it is.

- 13 health KPIs per cell (`kpi.DETECT`) against their baseline; robust z beyond 3.5 in the bad direction, held for 2
  ROPs. Night-time small-number noise is gated by volume (e.g. at least 8 failed RRC setups) and by a minimum relative
  change for load KPIs.
- Missing PM rows (a cell that reported before), lasting alarms (≥ 15 min, not WARNING, not operator actions). A
  MINOR alarm with no KPI impact opens a case of its own only if it lasts 4 h.
- Per cell, anomalous runs that recur within 18 h with the same main items form one episode (a PIM that shows every busy
  hour is one event).
- Events are clustered: same or adjacent sites (neighbour relations, microwave chains) with onsets within 2 h; or an
  event that starts within 12 h of an earlier adjacent event that displaces traffic (outage, sleeping cell, PM gap);
  or site-wide PM gaps of one hub starting together (collector failure).
- Area-wide fronts: events with the same main item starting within 1 h on 4 or more sites of a hub (ducting, rain,
  collector gaps) form their own case and recur into it within 30 h; they do not absorb local faults.
- Priority (user decision 2026-12-20): a case of one cell with KPI deviations only, lasting 2 to 4 h (no alarm, no
  gap, no neighbour), is opened at low priority with the reason. Under 2 h it opens no case at all.

## Item states

Every name in a card signature resolves to one state on a focus cell: `rise | drop | high | low | zero | normal |
missing | present | absent | n/a`. A change must hold for 3 ROPs (rolling median of the z-score). "high"/"low" use the
absolute thresholds the cards give (e.g. `iot_narrowband_index` > 6 dB, `rx_branch_spread` > 3 dB). "zero" is reported
only for items where zero is bad (availability, traffic, voltage). A cell whose PM rows are missing is "missing" for all
its counters, which the summary prints as one line.

## Phases (full mode)

1. **Triage (tool).** Case view and anomaly summary: focus cells (most anomalous first, up to 3), their KPIs outside the
   baseline, the normal discriminators, first-tier neighbours, infrastructure telemetry per site, alarms, changes, and the
   items the shortlisted cards ask about.
2. **Shortlist (tool).** Pilot decision 2: signature score for every card, top 6 plus look-alikes and causes of the top 3
   (up to 10). The LLM never picks candidates from the bare taxonomy.
3. **Test (LLM, one call per candidate, reasoning off, in parallel).** Pilot decision 4: each fingerprint bullet and
   each look-alike row is a numbered test. The tool resolves the backticked data items of every test and prints their
   values under it, so the model compares numbers it is given rather than searching the summary.
4. **Board (code).** Supports and contradictions (decisive ones counted apart), the signature score, and the cascade
   links between candidates. The fit is computed in code: ruled out if a decisive test is contradicted; strong if
   decisive support and no contradiction; partial if more support than contradiction; weak otherwise. (Letting the model
   grade its own fit made nearly every candidate "strong".)
5. **Verdict (LLM, reasoning on).** Pilot decision 6. Ranks 3 roots, groups the symptoms, cites evidence.
6. **Gates (code).** Taxonomy ids; grounding (pilot decision 5: each cited item must name a data item from the summary,
   and quoted numbers must appear there); consistency (the top root must have the best board fit, unless the answer says
   "despite the board" and why). A failed gate returns the answer with the reasons, at most twice.
7. **Grouping (tool).** `harness/grouping.py` adds the cascade members of the chosen root that the model did not
   list: the root's `effects` whose signature matches on the case's sites (site-scope effects) or on the root's site
   and the sites it took down (cell-level effects), and co-victims of cell or cluster roots on the root site and its
   first-tier neighbours (the card's lead item must agree). Benign and process roots get no cascade. The same tool
   gives the rules mode its grouping.

## Ranked causes, confidence and linked cases (2026-12-20)

The RCA does not have to settle on one root (user decision, 2026-12-20). The deciding call asks for 3 to 5 causes,
each with evidence, data against it, what is not certain and the next check; two causes that fit and that the cascade
map links may both stay at the top. After the call, code adds (`harness/explain.py`):

- **Confidence band** per cause, by plain rules (the model's own 0..1 confidence is badly calibrated: its 0.7-0.9
  answers were right about 1 time in 8 on net2):
  - high: rank 1, model confidence ≥ 0.9, at least 0.2 above rank 2, and one of the two best signature matches;
  - medium: any other rank 1;
  - low: rank 2 that is one of the two best signature matches or that the model rates ≥ 0.9;
  - unlikely: the rest (listed as "also considered").
  The rules were set on net1 and checked on net2 and the robustness variants (results.md has the band accuracy).
- **Data fit**: the cause's card signature read on the case: items seen as expected, contradicted, without data.
  Grounded by construction; missing data becomes the "not certain" note when the model gives none.
- **Links** between listed causes: can cause / can be caused by (cascade map), look-alike of (confused_with), with the
  card's "telling it apart" row as the check that separates them.
- **Assessment** for the case: clear (rank 1 high), linked pair (two root-role causes joined by the cascade map, rank 1
  and a shown rank 2: the data does not show which came first), open, or benign. A cause next to its own symptom (mains
  failure with battery discharge) is not a pair.

**Linked cases** (`harness/linking.py`, user decision: show as linked, do not merge): a case whose first cause (a
fault) is a shown cause of an earlier case, on a shared site (or the same hub area for area-wide causes), starting
within 24 h of that case's end, gets `linked_to` with the reason.

**Light co-victims**: the grouping tool marks each co-victim strong or light with its reading. A card can name the
reading and the strong threshold (`severity_item`; RNX-002: guard-period IoT rise ≥ 10 dB); otherwise a co-victim
under 60 % of the root cell's lead-item rise is light. The generator's RNX-002 truth lists cells hit by 4-10 dB as
light co-victims (user decision 2026-12-20).

## Ablation modes

| Mode | What the model gets |
|---|---|
| `rules` | No LLM: the shortlist order is the answer |
| `bare` | Taxonomy (one line per incident) + anomaly summary |
| `tools` | Summary + shortlist + the compact cards of the top 7 candidates in one prompt |
| `full` | All phases above |

## Evaluation (`eval/run_eval.py`)

Truth instances are matched to the detected case on their site with overlapping time and the closest onset. Fault
roots are scored on top-1 / top-3 of the incident id; benign and process instances (special event, data gap, maintenance)
are scored the same way but reported apart. Grouping precision / recall / F1 is on (incident, object) pairs of the truth
members. Cases with no truth instance are false-alarm cases: a fault id as top root counts against the system.

Ranked-cause scores: top-1 or linked pair (the truth is first, or in the pair the assessment names), truth among the
shown causes (high, medium, low), shown causes per case, and per band how many listed causes are a truth incident of
their case. Linked cases: a link is right when both cases overlap the same truth instance; a duplicate (a no-truth
case overlapping an instance whose primary case started earlier) is found when it is linked.
`tools/reexplain.py` re-runs the explain and linking steps on a saved run without the LLM.
