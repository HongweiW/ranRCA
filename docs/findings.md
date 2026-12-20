# Findings (M2–M5)

Numbers are in [results.md](results.md) (generated from `eval/results/`). This page says what they mean, what was
changed along the way and why, and what is still open.

## Against the brief's targets

| Target | net1 (slice, 5 fault types) | net2 (wide, 21 incident types) |
|---|---|---|
| Fault top-3 ≥ 85 % | 100 % | 91 % |
| Fault top-1 ≥ 65 % | 100 % | 79 % |
| Grouping F1 ≥ 0.8 | 0.80 | 0.70 (missed; 0.57 before the grouping changes below) |
| False alarms | 2 cases called fault (one-cell KPI blips of 2-3.5 h) | 0, plus 9 duplicate cases of real incidents |
| Cost per incident | 2.1 LLM calls, about 34k tokens, about 5 min wall with 8 in parallel on one GH200 | 2.2 calls, about 40k tokens |

Robustness on net2 (full mode):

| Variant | Detected faults | Top-1 | Top-3 |
|---|---|---|---|
| clean | 57/58 | 79 % | 91 % |
| no FM at all | 47/58 | 60 % | 70 % |
| lossy: 40 % alarms dropped, the rest up to 30 min late, half the change log missing, 3 % PM and 5 % telemetry rows lost | 54/58 | 65 % | 80 % |
| quiet network (no faults; 19 benign or process events) | – | benign named 100 % | 0 false alarms |

Without alarms, the faults that show only in FM and telemetry (rectifier, HVAC, part of the power and sync cases) are
no longer detected: the detector opens cases on KPI deviations, PM gaps and alarms only. Telemetry-triggered cases
are the obvious next step.

## The ablation, and why the harness changed shape

On net1, with the same anomaly summary for every mode (fault top-1 / top-3):

- rules (signature shortlist, no LLM): 61 / 94 %
- bare (LLM, taxonomy + summary): 39 / 56 %
- tools (LLM, summary + shortlisted cards in one prompt): 100 / 100 %
- board (the M2 design: one LLM call per candidate on its fingerprint and look-alike tests, hypothesis board with
  fit computed in code, verdict, gates including board consistency): 56 / 100 %, at 10.6 calls and 72k tokens
- full (final): tools inside the code gates, plus the grouping tool and the cascade gate: 100 / 100 %, grouping 0.80
  (an earlier full run on the same data gave 94 % / 0.82: run-to-run spread is about one case in 18)

On net2 (m3-ablation run): rules 53 / 84 %, bare 40 / 56 %, tools 79 / 93 %, full 79 / 93 %. Tools and full rank
the same; full adds the grouping (F1 0.57 against 0.10) and the gates (0 false alarms in both).

The small model is good at ranking a handful of well-described candidates against a compact, pre-computed summary.
It is poor at long chains of individual judgements. Asked to answer 10-14 tests per candidate, it marked generic
candidates "strong" (RAN-013 parameter change, because benign parameter changes are everywhere), and it read
look-alike rows the wrong way round. The board-consistency gate then forced the verdict onto those candidates. The
pilot's lesson ("discriminators one at a time") held for single questions but not at this volume. So the
judgement stays in one call, and the code does what code does reliably:

1. find and frame the case (detector, case view, baselines)
2. pick the candidates (signature shortlist over all 92 cards)
3. check that cited evidence exists in the data (grounding gate)
4. group the cascade from the cards' `effects` (grouping tool)

The bare LLM is worse than no LLM: without the cards it guesses from names.

## Defects found by the evaluation and fixed (with the reason)

Knowledge:
- RAN-003: "guard period clean" was wrong physics. A constant external source is received in the guard period too.
  Only guard-period IoT above the carrier IoT, together with a slope over the first symbols, means remote
  interference. RNX-002 and CHK-IOT-SHAPE were reworded the same way.
- RAN-016: no longer expects `rx_branch_spread` normal. PIM through one feeder raises the branch spread, and
  RAN-016/RNX-007 are now each other's look-alikes.
- PWR-001: the PWR-002 look-alike row said "AC present" without naming the item, so no tool fetched it.

Generator (each one made the data disagree with the dictionary or the cascade map):
- `VS.UL.NoiseFloor` used the mean over PRB groups; the dictionary defines it as the median PRB.
- RNX-018 with a co-scheduled workload was labelled RNX-018. By the cascade map it is CMP-008 (compute
  exhaustion) with RNX-018 as the symptom.
- RNX-002 truth listed only the first 8 victim cells.

Harness and detector: holiday baseline (2 same-type days are enough; falling back to weekdays made every busy cell
look like a drop), area-wide fronts kept apart from local faults, short MINOR alarms and one-cell KPI blips under 2 h
open no case, PM gaps need 2 consecutive ROPs (3 % scattered loss had opened 229 cases), focus prefers a site with
missing PM or a MAJOR alarm over a busy neighbour, site items are read on all involved sites, an RU is its cell
when merging.

## What is still weak

- **Coincident faults.** Two incidents in one case (net2 has several by chance) get one top-1, and groups are
  proposed only for the top root. This explains most of net2's grouping gap and the benign misses there.
  Since 2026-12-20 the answer lists several causes and shows linked pairs (section A), so a second fault can
  appear, but grouping still follows the first cause.
- **Weak types on net2:** RNX-008 (PA degradation: a power drop with little traffic effect, often outranked by
  RAN-017) and RNX-027 (cell stuck in energy saving, confused with RNX-001 sleeping cell). CMP-008 is ranked
  second behind RNX-018.
- **Duplicate cases:** a long incident can open a second case (ducting on a second night, a late alarm). They are
  scored apart. Since 2026-12-20 they are shown as linked to the open case (section B), not merged.
- **Truth is the generator's.** The generator never reads the cards, but one person wrote both. The fixes above are
  where the evaluation caught a mismatch. The oCUDU anchor (docs/integration.md) is the one link to real counters
  so far.

## Found with the verification UI

- **Reasoning runs out of budget.** The deciding call runs with reasoning on and a 12,000-token cap. On net2, 58 of 66
  full-mode cases needed a second call, and every one of them used at least 12,000 completion tokens: the first call
  spends its whole budget reasoning and returns no answer, and `llm.chat` asks again. Completion tokens are 59 % of all
  tokens. The answers are right (the retry succeeds), but about 40 % of the time and tokens per case is wasted. One
  live run (net2 C010) needed three empty calls before the gate asked for a fresh attempt. Measured on net2 full (2026-12-20):

  | Setting | Top-1 | Top-3 | Tokens / case | Wall for 66 cases |
  |---|---|---|---|---|
  | reasoning on, 12k cap, overrun asked again with reasoning (kept) | 79 % | 93 % | 40.7k | 55 min |
  | reasoning off (`--no-think`) | 68 % | 86 % | 12.6k | 9 min |
  | 20k cap, overrun asked again without reasoning | 67 % | 84 % | 33.2k | 46 min |

  A bigger cap does not help: 43 of 68 reasoning calls overran 20k too. The second reasoning call, told to answer with
  the JSON object only, reasons briefly and answers well; that is where the accuracy comes from. The waste stays, as
  the price of 11 points of top-1. Each call now records whether it reasoned and whether it overran (UI: "reasoning
  ran out of room").
- **Grouping drops correct model groups: measured, not changed.** On net2 C010 the grouping tool found 1 of the 3
  cells the GPS loss took off air, while the model's gate-kept groups named all three. Merging every gate-kept model
  group into the answer (`tools/regroup.py`-style rescoring of the saved runs) adds about 25 wrong groups per right one:
  F1 falls from 0.57 to 0.37 on net2 and from 0.80 to 0.48 on net1. The answer keeps the tool's groups only.

## Grouping tool changes (2026-12-19/20, measured on the saved answers with tools/regroup.py)

Grouping depends only on the top root, so a grouping change is scored on the saved answers without the model. Where
net2's misses were: ducting (RNX-002) co-victims outside the detector's cells, site outages cascaded from a transport
cut, event-crowd cells.

1. **Grow area-wide causes.** For cluster and area scope cards the co-victim search grows from each hit cell to its
   neighbours (up to 80 cells). RNX-002-034 had 20 victims and 2 cells in its case. Not for cell_cluster (event
   crowds): growing there finds neighbours absorbing spilled traffic (net1 C024).
2. **A co-victim needs the card's lead item.** Area telemetry (the ducting index) and site alarms are shared by
   every cell around; FDD n28 cells were matched on the ducting index alone.
3. **An outage-long counter gap is "missing" in the grouping view.** A cell counts its counters missing when half
   the case window is missing; a 3.5 h transport-cut outage inside a 3-day case (net2 C002) was "normal". The
   grouping tool now also counts a run of 4 missing ROPs (`CaseView.variant(gap_run=4)`). Ranking keeps the half-window
   rule: with the run rule there, unrelated PM collection gaps merged into a case outranked the real root (net2 C017
   RAN-004, C060 RNX-007, rules mode).

4. **The second root's co-victims.** A case can hold two concurrent incidents, and which one the model ranks first
   varies from run to run: net2 C040 (a sector outage and ducting over 20 cells) was ranked ducting-first in one run
   and outage-first in the next, and grouping fell from 0.68 to 0.585 on that alone. The strong co-victims (signature
   score ≥ 1.5) of a second root that is not in the first root's causes or effects are now grouped too
   (`grouping.propose_case`).

| Run (full mode, answers of the latest model run) | before | after |
|---|---|---|
| net2 (m3-final run, 2026-12-20) | 0.585 | 0.70 (P 0.64, R 0.78) |
| net2 lossy | 0.70 | 0.72 |
| net2 no alarms | 0.69 | 0.73 |
| net1 | 0.80 | 0.80 |
| net3 quiet | 0.96 | 0.96 |

The rescored runs are saved under their tags with `regrouped_from` naming the model run (results.md says so).

Still short of 0.8 on net2. Most remaining wrong groups are ducting cells the generator hit by 4-10 dB: they carry the
RNX-002 signature in full, but truth lists only cells hit above 10 dB (question 5).

## Questions for the user's review (answered 2026-12-20)

1. RNX-018 vs CMP-008. **Answer:** don't force one root. The output is now the top causes, each with a confidence
   band, the reasons for it, the evidence against it and what is not certain; two causes that fit together are shown
   as a linked pair. (Workstream A below.)
2. Duplicate tickets. **Answer:** show them as linked to the open incident, not merged.
3. A one-cell KPI blip of 2-4 h with no alarm. **Answer:** open it, at low priority.
4. oCUDU drop-in. **Answer:** keep ranRCA standalone for now; the demo repository is not touched.
5. Ducting cells hit by 4-10 dB. **Answer:** group them under the incident, marked as lightly affected; truth now
   lists them with severity "light".

Telemetry-triggered cases and the public datasets (workstream C) are deferred: the user will do a focused piece of
work on public data later.

## A. Ranked causes with confidence (2026-12-20)

The agent no longer has to pick one root. It lists 3-5 causes (`ANSWER_SPEC` in harness/agent.py), and
harness/explain.py grades each one after grouping:

- **Band by plain rules, not the model's own number.** On the old saved answers the model's 0.7-0.9 confidences were
  right 9 times in 76, so the band uses rank, lead over the next cause and the signature rank:
  high = rank 1, model confidence ≥ 0.9, lead ≥ 0.2 and a top-2 signature match; medium = any other rank 1;
  low = rank 2 with a top-2 signature match or confidence ≥ 0.9; unlikely = the rest.
- **What each band claims is what it scored** on the ranked runs (net1 + net2):

  | band | net1 | net2 | claim shown to the user |
  |---|---|---|---|
  | high | 19/20 | 24/24 | more than 9 in 10 |
  | medium | 12/14 | 28/33 | about 4 in 5 |
  | low | 2/22 | 6/27 | about 1 in 5 |
  | unlikely | 1/51 | 4/96 | under 1 in 20 |

- **Data fit, reasons, against, not certain, next check** per cause; the shown list is high + medium + low.
- **Assessment** per case: clear, linked pair (two root causes joined by a cascade link), cause with consequence (the
  downstream cause is already grouped as a symptom), open, or benign. On net2: open 27, clear 25, benign 6, linked
  pair 6, cause with consequence 2.

Results of the ranked runs (eval/results/*-ranked*.json, docs/results.md):

| network | top-1 | top-1 or pair | top-3 | truth shown | causes shown per case | grouping F1 |
|---|---|---|---|---|---|---|
| net1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.44 | 0.78 |
| net2 | 0.825 | 0.825 | 0.93 | 0.895 | 1.44 | 0.76 |
| net3 quiet | benign 1.00 | | | | | 0.96 |
| net2 lossy | 0.74 | 0.74 | 0.83 | 0.80 | 1.43 | 0.78 |
| net2 no alarms | 0.51 | 0.53 | 0.70 | 0.60 | 1.32 | 0.79 |

Against the last single-root runs: lossy evidence went from 65/80 % to 74/83 % (top-1/top-3); no alarms went from
60/70 % to 51/70 %, so top-3 held and top-1 fell by about 4 of 47 cases. That is one run each, so part of it is run-to-
run spread, but the no-alarm drop is a real weakness: without FM the model ranks a look-alike first more often.
The bands also claim less without alarms: on net2-noalarm medium was right 15 of 26 times (58 %, against "about 4 in
5"); high stayed at 15/17. The band rules were set on full evidence and are not adjusted for missing FM yet.

net2's top-1 is 0.825 against 0.79 in the last single-root run; the gain is from the answer format and the
explain-after-grouping fix, not from new knowledge. Misses at top-1 include TRN-001 (two cases), RNX-008 (two),
RAN-016, CMP-008, RNX-027, RNX-002, RAN-012 and RAN-005.

Fixes made while building it:

- The first pair rule called PWR-001 and its own PWR-003 symptom a pair. A pair now needs both causes in the root
  role, and when the downstream one is already grouped the case is "cause with consequence".
- Site-level roots (GPS loss, DU fault) lost their best cell's outage as a symptom because the grouping tool marked
  the root's cell as taken. It now does that only for roots whose scope is a victim scope (harness/grouping.py).

## B. Ducting light co-victims, linked duplicates, low-priority blips (2026-12-20)

- **Linked duplicates** (harness/linking.py): a case whose first fault cause is one of an earlier case's shown causes,
  on a shared site (or the same hub area for area-wide causes) and starting within 24 h of that case's end, is shown
  as linked to it. Benign and process causes are not linked (two unrelated data gaps linked on net1 before that rule).
  net2: 9 links, 9 right, 6 of the 7 duplicate cases found; net1: 2 of 2 right, 1 of 2 duplicates found.
- **Low priority** (harness/detect.py): a one-cell case with KPI deviations only, lasting under 4 h, opens at low
  priority (under 2 h it is still dropped). It catches net1's two remaining false alarms and one on net2 no-alarm;
  no case that has truth gets low priority. False alarms called a fault at normal priority: 0 on net1, net2 and net3;
one each on net2-lossy (C061, PM rows dropped by the lossy variant on two cells for 1.5 h, called RAN-003 at
medium) and net2-noalarm (C017, a 9 h UL BLER rise on one n28 cell with no truth, called RAN-003 at high).
- **Ducting light co-victims**: the generator's truth now lists cells hit by 4-10 dB as co-victims with severity
  "light" (RNG draws unchanged, so every data file is identical; only truth changed). The grouping tool marks a
  co-victim light when the card's `severity_item` (RNX-002: VS.UL.IoTGP, strong above a 10 dB rise) is below the bar.
  With the new truth, grouping on net2 went from 0.585 to 0.77 on the same answers.
- **Limitation, left as is:** no cell is marked light yet. The light cells are injected at 9.1-9.8 dB but read about
  10.5-11 dB rise in the guard period, because the load noise rise adds to them. Lowering the bar to make them match
  truth would be tuning to the generator, so the threshold stays at the card's physical value. The groups are right;
  only the light/strong label is off.
