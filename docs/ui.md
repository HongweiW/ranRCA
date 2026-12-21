# Verification UI

A local web app to check the RCA agent case by case against the truth, and to read the code behind each step.

    PYTHONPATH=. .venv/bin/python ui/server.py            # http://127.0.0.1:8765
    PYTHONPATH=. .venv/bin/python ui/server.py --host 0.0.0.0 --port 8765   # from another machine

Standard library only (`http.server`); no build step. The frontend is plain JS in `ui/static/`.

## Pages

| Page | What it shows |
|---|---|
| Overview `#/` | Architecture diagram (click a box), the key operations with the call that does each, the scores of every saved mode on the chosen network (with top-1 or pair, truth shown and the calibration of each band), and the case explorer (each case shows its top band, a low-priority chip and a ↪ chip when it is linked to an earlier case): filter by fault type, truth category and outcome in a mode; timeline of cases; rank of the true incident in each mode; faults the detector missed. |
| Case `#/case/<net>/<cid>/<tab>` | Window, sites, focus cells, detector events, truth with its cascade members, the verdict of each mode. Tabs: **Ranked answer** (since 2026-12-20: the assessment banner, a linked earlier case, the probable causes with their confidence band and what it claims, why, against, not certain, next check, data fit and links between causes, then the causes also considered; evidence with ungrounded numbers in red, gate attempts), **KPIs & events** (each item against its baseline band, alarms, changes), **Shortlist** (signature score per card, item by item: expected vs observed), **Reasoning sequence** (a sequence diagram of the hand-overs: detector → case view → shortlist → harness → LLM → gates → grouping; click an arrow for what was passed), **Summary & messages** (the anomaly summary and every LLM message and reply), **Grouping** (proposals vs true members, with light / strong severity and the reading behind it, and the model's own groups through the cascade gate), **Raw JSON**. Buttons run the agent live in any mode. |
| Component `#/component/<id>` | What the component does, inputs and outputs, the rules it follows, where it sits in the architecture, its constants and functions, and its source. The detector page adds the case timeline and the site map; the evaluation page the ablation and robustness charts. |
| Knowledge `#/cards`, `#/card/<id>` | All incident cards: filter by family and role; each card rendered with its signature, causes, effects and look-alikes as links. |

## Offline snapshot

`PYTHONPATH=. .venv/bin/python tools/export_ui_snapshot.py [--all] [--nets net1,net2]` writes
`docs/explainer/ui-snapshot.html`: the same app in one file, with the API answers embedded as `window.RANRCA_SNAPSHOT`
(overview, cards, component sources, every case list and detector view, and per network a set of example cases with
their KPI series: each truth type's first case, one ranked 2–3 and one missed, cases without truth, low-priority and
linked cases, and the explainer's case net2/C010). It opens from disk with no server. Example cases are marked ● in
the case list; other cases are dimmed and say so when opened; the live-run buttons are hidden. Re-run it after new
runs or UI changes. Live runs in `eval/results/live/` are left out (they are local and may be older than the saved runs); `--live` adds them.

## Data it reads

- `data/generated/<net>/`: the networks (any directory with a `manifest.json`).
- `eval/results/<net>-<time>-<tag>.json`: for each mode, the latest saved run of the network. The case ids come from the
  latest run, so the results line up with them.
- `eval/results/live/<net>/<case>-<mode>.json`: live runs started from the UI. They take precedence over saved runs in
  the case page and are marked "live" in the case list. They are not committed.
- `eval/results/summary.csv`: the cross-network table on the evaluation page (`tools/build_results.py`).

Runs saved before 2026-12-19 21:00 hold the answer, shortlist scores and summary but not the LLM messages; the
sequence for those is reconstructed from the saved result. A live run records everything (`trace`, `llm_calls`,
`signature_detail`, `gate_history`, added to the agent's result for this UI).

## API

`GET /api/overview`, `/api/net/<net>/cases`, `/api/net/<net>/case/<cid>`, `/api/net/<net>/series?obj=&name=&kind=kpi|tel&t0=&t1=`,
`/api/net/<net>/detector`, `/api/cards`, `/api/cards/<id>`, `/api/source?path=<repo file>` (harness, ranrca, eval, generator,
tools, docs, ui, knowledge only); `POST /api/net/<net>/case/<cid>/run?mode=rules|bare|tools|full|board`.
