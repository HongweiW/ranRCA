# docs/: design notes, results and findings

The written record of ranRCA: how each part works, what was measured, and what it means. The project scope and the
agreed decisions are one level up in [PROJECT_BRIEF.md](../PROJECT_BRIEF.md).

Suggested reading order: brief → `PLAN.md` → `harness.md` → `results.md` → `findings.md`.

| File | What it covers | Its purpose in ranRCA |
|---|---|---|
| `PLAN.md` | Milestones M1-M5 as a checklist, with what is done and what is deferred | Where the project stands |
| `card_format.md` | The interpretation card format: front matter fields and body sections | The spec for writing or reviewing a card in `knowledge/cards/` |
| `generator.md` | How the synthetic network, incidents and confounders are generated; presets | Explains the test data every number rests on |
| `harness.md` | The engine: detector, case view, shortlist, modes, gates, grouping, bands | Explains how a diagnosis is made |
| `results.md` | Headline score tables per network and mode. **Generated** by `tools/build_results.py`, do not edit | The numbers |
| `findings.md` | What the numbers mean, what was changed along the way and why, what is still open | The interpretation of the numbers; every tuning decision is recorded here |
| `external_validation.md` | Tests on data the generator did not make (TelecomTS, Huawei alarm sets, TeleLogs) | Evidence that ranRCA is not only fitted to its own generator |
| `integration.md` | `ranrca.api` and the oCUDU demo hand-off | How another project uses ranRCA |
| `ui.md` | The verification UI: pages and how to start it | How to check results case by case |
| `landscape.md` | Study of public RAN RCA projects and datasets (2026-12-19) | What exists around ranRCA and what was worth taking from it |
| `explainer/index.html` | "How ranRCA finds a network fault": a visual, non-technical walk through one diagnosis | For explaining ranRCA to people who will not read the code |
| `explainer/ui-snapshot.html` | The verification UI as one offline file: overview, scores, case list, ~95 example cases with their charts, messages and grouping, components with code, cards. Written by `tools/export_ui_snapshot.py` | The detailed explainer: open it from disk, no server; the explainer's case links into it |
