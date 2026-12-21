# ui/: the verification UI

A local web app for checking the RCA case by case: what the detector saw, what the model was sent and answered, the
confidence bands, the grouping against the truth, and the code behind each component. It is how the claims in
`docs/findings.md` can be checked by hand. Details: [docs/ui.md](../docs/ui.md).

```bash
./start_ui.sh                 # from the repo root: http://127.0.0.1:8765
./start_ui.sh 8766            # another port
HOST=0.0.0.0 ./start_ui.sh    # reachable from other machines
```

It reads the generated networks in `data/generated/` and the saved runs in `eval/results/`. A live run of the agent
on one case calls the local LLM (`RANRCA_LLM_URL`) and is saved in `eval/results/live/<net>/`.

Offline copy: `PYTHONPATH=. .venv/bin/python tools/export_ui_snapshot.py` writes `docs/explainer/ui-snapshot.html`, one
file with the pages' data embedded (example cases only, live runs off). `app.js` reads the embedded data when
`window.RANRCA_SNAPSHOT` is set, instead of calling the API.

| File | What it does | Its purpose in ranRCA |
|---|---|---|
| `server.py` | Standard-library HTTP server: a JSON API over networks, saved runs, cards and the live agent; serves `static/` | The back end. The harness does all the work; the server only loads and reshapes it for the page |
| `static/index.html` | The page shell: header, network selector, the `#app` container | Entry page of the single-page app |
| `static/app.js` | Hash router and all pages: overview, case list with filters, per-case view (reasoning sequence, messages, bands, grouping vs truth), component pages | What the user sees and clicks through |
| `static/charts.js` | Small SVG charts with tooltips, no chart library (KPI series against baseline, anomaly marks) | Shows the evidence behind a case, so the user can judge it with their own eyes |
| `static/components.js` | Text for each ranRCA component: what it does, its inputs and outputs, its rules, its source files and where it sits in the architecture diagram | The "how does it work" pages; keep it in step when a component's rules change |
| `static/style.css` | Styles for the whole app | Look and layout |
