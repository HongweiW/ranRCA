# Card format

A card is the reversed and extended SOP for one incident type. People read it to understand and maintain the RCA. The
harness loads it into the LLM's prompt when the incident is a candidate. One Markdown file per incident:
`knowledge/cards/incidents/<ID>.md`. Shared checks that many incidents use live in `knowledge/cards/checks/<CHK-ID>.md`.

Design rules (from the brief):
- **Judgement lives in plain language.** The body says how to read the data, in words a NOC engineer would use. Tools
  only fetch and summarise data.
- **Small-model friendly.** Short sentences. Thresholds as numbers. One idea per bullet. The decisive discriminators
  come first. No reasoning step the model has to invent: if a comparison is needed, the card names the KPI or check that
  does it.
- **Every name comes from the dictionary.** Counters, KPIs, alarms, change events and telemetry go in backticks with
  their dictionary name; `tools/lint_knowledge.py` checks them.

## Front matter (machine-readable, small)

```yaml
---
id: RAN-003                       # taxonomy id
name: UL interference (external / narrowband)
role: root                        # root | symptom | entry | process | benign  (see taxonomy.md)
domain: RAN                       # RAN | PWR | ENV | TRN | CMP | CORE | SIG
source: "NeMo ran_interference_mitigation"   # or "ranRCA"
scope: cell                       # where it shows: ue | cell | sector | site | du | cu | hub | cluster | region
evidence:                         # what the triage tools fetch first when this card is a candidate
  kpis: [ul_bler_initial, iot_narrowband_index]
  counters: [VS.UL.IoTPrbGroup]
  alarms: [RX_HIGH_RTWP]
  changes: [PARAM_CHANGE]
  telemetry: []
signature:                        # coarse fingerprint used to shortlist candidates (not to decide)
  - {name: iot_narrowband_index, expect: high}      # expect: high | low | rise | drop | zero | present | absent | normal | missing
  - {name: VS.UL.NoiseFloor, expect: normal}
causes: [RNX-003]                 # incidents that can CAUSE this one (upstream)
effects: [RAN-019, SVC-003]       # incidents this one can CAUSE (downstream), same cell / site / neighbours
confused_with: [RAN-004, RAN-016, RNX-002]   # look-alikes the body must separate
checks: [CHK-IOT-SHAPE]           # shared check cards this card relies on
---
```

## Body sections (always in this order)

1. **What it is.** Two or three sentences in plain words.
2. **Fingerprint.** Bullets: the pattern that identifies it, decisive item first. Say what must be **present**, what
   must be **absent**, and the time pattern.
3. **Reading guide (reversed SOP).** One block per SOP step. Each block gives:
   - **Look at:** the data items;
   - **How to read:** absolute or baseline-relative, which direction, which level (PRB, cell, site, neighbour), time
     pattern;
   - **Outcomes in data:** each of the SOP's expected outcomes rewritten as a data pattern;
   - **Rules in / out:** which incidents this step confirms or eliminates.
   Steps that are actions (apply_configuration, create_trouble_ticket) say what the data should show *after* the action
   if the diagnosis was right.
4. **Telling it apart.** A table with one row per look-alike: the look-alike, the discriminator, and which way it points.
5. **Probable causes.** The causes inside this incident, each with the evidence for and against. This list is what the
   engine ranks.
6. **Cascade.** Downstream: what this incident does to the same cell, the site and the neighbours, and how soon.
   Upstream: what can cause it, and the test that says "the root is upstream, not here".
7. **Pitfalls.** Confounders, missing alarms, data quality.
8. **Evidence to cite.** The 3-6 items a good RCA conclusion for this incident should quote.

## Check cards

Same front matter fields `id`, `name`, `inputs` (data items), `used_by` (incident ids). Body sections: **Question**
(what it decides), **Method** (steps), **Reading the result** (result -> meaning), **Pitfalls**.

## Style rules added after the pilot (eval/pilot/FINDINGS.md)

- A boundary with a neighbouring incident is always a **test with data names**, never "can be". Example: "RAN-014 only
  if `SW_UPGRADE_FAILED`, a rollback, or every cell of the DU degraded".
- Every id in `confused_with` must have a card, and the look-alike row should appear in **both** cards.
- Keep the `signature` honest. The shortlist tool uses it; a missing signature item means the card may never be
  shortlisted.

### Cause links are causal only (added at M1.5)
- `causes` / `effects` hold only real causal links: the cause makes the effect happen. "Looks like", "seen as" or
  "apparent" relations go in `confused_with`, never in `effects`.
- A recovery blocker (CMP-005, the orchestrator) is not a cause of the failure it fails to repair.
- The front matter must be symmetric (A lists B in `effects` ⇔ B lists A in `causes`; `confused_with` both ways).
  `tools/cascade_map.py --fix` adds missing reverse ids; review each added id, it may reveal a link that is not causal.
- 2-cycles only where both directions are real (TRN-006 router CPU ↔ TRN-008 routing flap); timing decides the root.
