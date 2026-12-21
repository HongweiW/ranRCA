# tools/: maintenance and offline scripts

Scripts you run by hand around the engine: keep the knowledge base consistent, build published outputs, make
robustness test networks, and re-score saved runs after a rule change without calling the LLM again (a net2 run takes
about an hour). None of them is called by the harness at run time.

Run from the repo root, e.g. `PYTHONPATH=. .venv/bin/python tools/<script>.py`.

| File | What it does | When you use it |
|---|---|---|
| `lint_knowledge.py` | Checks the dictionary and the cards: files parse, every name a card cites exists in the dictionary, every referenced incident exists, every taxonomy row has a card, cascade lists are symmetric. Exits 1 on error | After **any** card or dictionary edit. The case view can only resolve dictionary names, so a typo would silently blind a card |
| `cascade_map.py` | Builds the cause → effect and confusable-pair map from the cards' front matter; `--fix` adds missing reverse links; `--check` is used by lint | After changing `causes`, `effects` or `confused_with` in a card; regenerates `knowledge/cascade_map.md` |
| `export_sops.py` | Turns the ranRCA-added cards' "Reading guide" into NeMo-style SOP text in `knowledge/sop_additions.py` | After editing an RNX card, so the demo's NOC agent (via `ranrca.api.sop()`) gets the current workflow |
| `build_review.py` | Writes `review/cards.json` and `review/meta.json` from the cards | Before publishing the knowledge review page at a milestone |
| `perturb.py` | Makes a degraded copy of a network: drop or delay alarms, drop change-log entries, PM or telemetry rows. Truth stays the same | To build the M4 robustness networks (`net2-lossy`, `net2-noalarm`) |
| `regroup.py` | Recomputes the grouping on saved runs with the current grouping tool and rescores; `--write <tag>` saves a new run | After changing `harness/grouping.py`, to measure it without re-running the LLM |
| `reexplain.py` | Re-runs the explain step (bands, data fit, links, assessment) and case linking on saved runs and rescores; `--write <tag>` saves a new run | After changing `harness/explain.py` or `harness/linking.py` |
| `export_ui_snapshot.py` | Writes `docs/explainer/ui-snapshot.html`: the verification UI with the server's answers for the overview, cards, code and example cases embedded, so it opens offline (`--all` for every case, `--nets` to choose networks) | After new runs or UI changes, to refresh the offline UI |
| `build_results.py` | Collects the latest saved run per network and tag into `docs/results.md`, `eval/results/summary.csv` and `by_type.csv` | After any new or rescored run, to update the published numbers |
