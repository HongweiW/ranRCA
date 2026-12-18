# ranRCA

Root-cause analysis for RAN incidents. ranRCA reverses NOC SOPs into readable interpretation cards that say which
counters, alarms, changes and telemetry to read for each incident, and how to read them. It then runs a local-LLM agent,
with a rich harness, over a synthetic NR SA network to rank probable root causes and group cascading incidents.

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
| `harness/` | LLM agent harness (tools, phases, gates) |
| `generator/` | Synthetic network and fault generator |
| `eval/` | Scenarios and scoring |
