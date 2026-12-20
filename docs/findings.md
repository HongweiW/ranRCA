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
- **Weak types on net2:** RNX-008 (PA degradation: a power drop with little traffic effect, often outranked by
  RAN-017) and RNX-027 (cell stuck in energy saving, confused with RNX-001 sleeping cell). CMP-008 is ranked
  second behind RNX-018.
- **Duplicate cases:** a long incident can open a second case (ducting on a second night, a late alarm). They are
  scored apart; a de-duplication step that attaches them to the open case would remove them.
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

## Questions for the user's review

1. RNX-018 vs CMP-008: is "a co-scheduled workload starves the DU" CMP-008 as root (our cascade map), or would your
   NOC open it as RNX-018?
2. Duplicate tickets: attach them to the open incident automatically, or show them as linked?
3. Should a one-cell KPI blip of 2-3 h with no alarm open a case at all (net1's two remaining false alarms)?
4. Apply the oCUDU drop-in to the demo repository (docs/integration.md), or keep ranRCA standalone for now?
5. Ducting truth lists only cells hit above 10 dB; cells hit by 4-10 dB carry the same signature and the grouping
   tool reports them. Should a NOC group them with the ducting incident (then the truth should list them), or not?
