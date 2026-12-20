# knowledge/: what ranRCA knows about RAN incidents

The source of truth for interpretation (brief decision 11). The code computes numbers; this folder says what they
mean. It is written for people first (readable Markdown and YAML) and read by the harness second (card front matter,
dictionary names). Edit here, then run `python3 tools/lint_knowledge.py`.

| Path | What it is | Its purpose in ranRCA |
|---|---|---|
| `taxonomy.md` | Every incident type in scope (92), grouped by domain, with its role (root, symptom, entry) and source (NeMo NOC recipe or ranRCA addition) | The list of possible answers. Every row has a card; the model may only answer with these ids (taxonomy gate) |
| `dictionary/` | The data contract: PM counters, KPIs, FM alarms, change events, telemetry, topology. See [dictionary/README.md](dictionary/README.md) | The shared names used by the cards, the generator and the harness |
| `cards/incidents/` | One interpretation card per incident. See [cards/README.md](cards/README.md) | How to recognise each incident and tell it from look-alikes |
| `cards/checks/` | Shared checks many cards use. See [cards/README.md](cards/README.md) | Reusable reasoning steps, written once |
| `cascade_map.md` | Which incident causes which, and which pairs look alike. **Generated** by `tools/cascade_map.py`, do not edit | The overview for reviewers; the harness reads the same lists from the cards directly |
| `sop_additions.py` | NeMo-style SOP text for the ranRCA-added incidents. **Generated** by `tools/export_sops.py`, do not edit | Lets the demo's NOC agent work ranRCA incidents (via `ranrca.api.sop()`) with its unchanged prompt |
