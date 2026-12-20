# knowledge/cards/: the interpretation cards

Two kinds of card. `incidents/` holds one card per incident type; `checks/` holds shared reasoning steps that many
incident cards use. This README sits here, not inside those folders, because the loaders read every `*.md` file there
as a card.

## incidents/: one card per incident type

Each file `incidents/<ID>.md` is the interpretation card for one incident of `knowledge/taxonomy.md`: an operator's SOP
reversed (from symptoms back to the cause) and extended. Format spec: [docs/card_format.md](../../docs/card_format.md).

### Anatomy of a card

**Front matter (YAML, read by code):**

| Field | Used by |
|---|---|
| `id`, `name`, `role`, `domain`, `source`, `scope`, `sla_minutes` | Taxonomy gate, UI, priority |
| `evidence` | Which KPIs, counters, alarms, changes and telemetry the case view resolves for this card |
| `signature` | Expected state per item (`rise`, `drop`, `absent`…): `harness/shortlist.py` scores it against the case; grouping and the explain step's data fit reuse it |
| `causes`, `effects` | The cascade: grouping, the cascade gate and the explain step's links (kept symmetric by `tools/cascade_map.py`) |
| `confused_with` | Look-alikes: added to the shortlist so the model always weighs them |
| `checks` | Shared checks from `checks/` |

**Body (Markdown, read by the LLM and by people):** What it is · Fingerprint · Reading guide (ranRCA SOP) · Telling it
apart · Probable causes · Cascade · Pitfalls · Evidence to cite. `Card.compact()` puts the body of each shortlisted
card into the deciding prompt.

### Files by prefix

| Prefix | Domain | Cards | Source |
|---|---|---|---|
| `RAN-` | Radio access: site / sector down, UL interference, VSWR, congestion, handover, PIM, sync loss, failed upgrade… | 20 | NeMo NOC recipe |
| `SVC-` | How incidents get reported or explained away: coverage, speed and dropped-call complaints, planned maintenance, UE-specific issue | 5 | NeMo |
| `PWR-` | Power: AC mains failure, rectifier fault, battery discharge, generator failure | 4 | NeMo |
| `ENV-` | Environment: site temperature, HVAC, water, humidity, cabinet intrusion, battery over-temperature | 6 | NeMo |
| `TRN-` | Transport: fiber cut, microwave degradation, MPLS, packet loss, latency, router, interface errors, routing flap | 8 | NeMo |
| `CMP-` | Compute / vRAN cloud: VM, container, K8s node, storage, orchestrator, CNF / VNF, resource exhaustion, certificates… | 12 | NeMo |
| `CORE-`, `SIG-` | Core and signalling roots seen from RAN: AMF overload, UPF failure, N2 / N3 / SCTP failures (thin cards, boundary only) | 2 + 3 | NeMo |
| `RNX-` | ranRCA additions: sleeping cell, ducting, TDD misalignment, crossed feeders, DU / CU overload, fronthaul, PTP timing, special event, PM data gap, weather… (no upstream SOP; their Reading guide is exported as one) | 32 | ranRCA |

Total 92. The ids match `knowledge/taxonomy.md`; the exact name of each card is in its title line.

After editing a card: `python3 tools/lint_knowledge.py`; if you changed `causes` / `effects` / `confused_with`, also
`python3 tools/cascade_map.py`; if it is an `RNX-` card, also `python3 tools/export_sops.py`.

## checks/: shared checks

A check is one reasoning step that many incident cards need, written once instead of copied into each card. A card
lists the checks it uses in its `checks:` field; each check lists its users in `used_by:` and the data items it reads
in `inputs:`. The body says the question, how to answer it from the data, and what each answer means.

| File | Question it answers | Used by (examples) |
|---|---|---|
| `checks/CHK-IOT-SHAPE.md` | The UL noise is up: narrowband, wideband, load-driven (PIM), remote (ducting), cross-link, or one RX path? | RAN-003, RAN-004, RAN-016, RNX-002, RNX-003 |
| `checks/CHK-UL-RADIO-VS-PROCESSING.md` | Bad UL quality: a radio problem or a processing (DU / compute) problem? | RAN-003, RNX-018, RNX-021, SVC-005 |
| `checks/CHK-TRAFFIC-DISPLACEMENT.md` | Did a cell's traffic move to its neighbours? | RNX-001, RAN-001, RAN-002, PWR-001 |
| `checks/CHK-DATA-GAP-VS-OUTAGE.md` | Counters missing: a real outage or only a collection gap? | RNX-029, RAN-001, PWR-001, TRN-001 |
| `checks/CHK-SITE-COMMON-MODE.md` | Is it the cell, or everything that shares something with it (site, power, transport, DU)? | PWR-001, ENV-001, TRN-001, CMP-003 |
| `checks/CHK-CHANGE-CORRELATION.md` | Did a change (upgrade, parameter, feature, SON) trigger it? | RAN-013, RAN-014, RNX-001, CMP-010 |

The full `used_by` list is in each file's front matter.
