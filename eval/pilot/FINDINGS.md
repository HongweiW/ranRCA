# Pilot findings (M1 step 3)

The question was whether the interpretation-card format helps the local Nemotron (Nemotron-3-Nano-30B-A3B-FP8, vLLM,
32k context) reach the right root cause, before writing all ~90 cards.

Setup: 5 hand-made anomaly summaries, the shape the M2 compression tools will output (`scenarios/`). 3 pilot cards
(RAN-003, RNX-001, PWR-001) and 6 check cards. 3 runs per scenario and mode, temperature 0.3. Runner: `run_pilot.py`.
Raw results are in `results/`.

| Scenario | Truth | Card for the truth? |
|---|---|---|
| S1 external narrowband interference | RAN-003 | yes |
| S2 sleeping cell after a DU upgrade | RNX-001 | yes |
| S3 mains failure → load shedding → neighbour congestion | PWR-001 | yes |
| S4 OAM path down, PM gap that looks like an outage | RNX-029 | no (check card only) |
| S5 PIM (IoT follows own DL load) | RAN-016 | no (look-alike of RAN-003) |

## Results

| Mode | Reasoning | Top-1 | Top-3 | Grouping recall | Tokens per answer |
|---|---|---|---|---|---|
| bare (taxonomy only) | off | 0.20 | 0.40 | 0.68 | ~2.4k + 0.7k |
| all cards in one prompt | off | 0.40 | 0.73 | 0.68 | ~13.8k + 0.7k |
| bare | on | 0.40 | 0.40 | 0.52 | ~2.4k + 5k |
| all cards in one prompt | on | 0.53 | 0.80 | 0.47 | ~13.8k + 7k |
| structured: LLM shortlist, then test each candidate | off | 0.27 | 0.53 | 0.43 | ~9k + 1.5k |

(The reasoning-on runs started before the RNX-001 / RAN-014 rule was sharpened; S2 ran with the old card.)

## What failed and why

1. **The LLM shortlist misses the truth.** In structured mode the truth was missing from the 5 shortlisted candidates in
   9 of 15 runs. The model often listed consecutive ids from the taxonomy (RAN-001..005) instead of reasoning. Once the
   truth was on the list with its card, testing worked (S1 3/3).
2. **Decision tables get skipped in a long prompt.** S4: CHK-DATA-GAP-VS-OUTAGE has a table that decides the case
   (neighbours unchanged, management path down, power and transport normal → data gap). The model still answered
   RAN-001 and even invented "traffic displacement to neighbours" that the summary does not contain.
3. **A hint inside another card is not enough.** S5: RAN-003's look-alike table says "IoT tracks our own DL load → PIM
   (RAN-016)", and the summary gives `VS.UL.IoTLoadCorr` 0.86. The model still ranked RAN-003 first: it anchors on the
   incident that has a full card.
4. **Ambiguous boundary in the knowledge itself.** S2: the RNX-001 card said a failed upgrade "can be the true root",
   so the model chose RAN-014. Fixed: RAN-014 now requires the upgrade itself to fail (`SW_UPGRADE_FAILED`, rollback, or
   every cell of the DU degraded).

## Decisions

| # | Decision | Where it applies |
|---|---|---|
| 1 | Keep the card format (docs/card_format.md). Cards nearly double top-3 accuracy. | M1 step 4 |
| 2 | Shortlisting is a **tool**: match the anomalies against every card's `signature`, then add each match's `confused_with` and `causes` neighbours. The LLM never picks candidates from the bare taxonomy. | M2 harness |
| 3 | Every incident that appears in another card's `confused_with` needs its own full card, so both sides of a comparison are present. | M1 step 4 (all 92 cards) |
| 4 | The harness asks the discriminators **one at a time**: for each candidate, each fingerprint bullet and each "Telling it apart" row becomes an explicit question answered against the data, with the answer stored on the hypothesis board. No single prompt carries all the cards. | M2 harness |
| 5 | Grounding gate: every evidence item the model cites must exist in the anomaly data (string match on the data item name and value); a cited item that does not exist rejects the answer. | M2 harness |
| 6 | Reasoning mode on for the deciding turns (+13 points top-1 at ~8x tokens); off for extraction turns. Speed is not a goal. | M2 harness |
| 7 | Card boundaries between neighbouring incidents must be stated as a test with data names, not as "can be". | M1 step 4 style rule |
