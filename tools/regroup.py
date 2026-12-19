"""Recompute grouped_symptoms of saved runs with the current grouping tool (same top root, no LLM) and rescore.

Usage: PYTHONPATH=. .venv/bin/python tools/regroup.py eval/results/<run>.json ...
The run must come from the current detector (same case ids); grouping changes are measured this way without
re-running the model."""
import json, sys, copy
from pathlib import Path
import pandas as pd
sys.path.insert(0, '.'); sys.path.insert(0, 'eval')
from run_eval import score, match_cases
from harness import detect
from harness.case import CaseView
from harness.features import Baselines
from harness.grouping import propose
from harness.store import NetStore
for p in sys.argv[1:]:
    out = json.loads(Path(p).read_text())
    store = NetStore(Path(out["net"])); base = Baselines(store)
    cases = detect.scan(store, base)
    truth = json.loads((Path(out["net"]) / "truth.json").read_text())
    prim, by_case = match_cases(store, cases, truth)
    cm = {c.cid: c for c in cases}
    assert [c.cid for c in cases] == [c["cid"] for c in out["cases"]] and all(c.t0 == pd.Timestamp(d["t0"]) for c, d in zip(cases, out["cases"])), "case ids differ"
    for m, d in out["modes"].items():
        res = copy.deepcopy(d["results"])
        for r in res:
            a = r["answer"]; top = a["ranked_roots"][0]["incident"] if a.get("ranked_roots") else None
            if not top: continue
            a["grouped_symptoms"] = propose(CaseView(store, base, cm[r["case"]]), top)
        g0 = d["score"]["grouping"]; g1 = score(store, cases, truth, prim, by_case, res)["grouping"]
        print(Path(p).name, m, "before", g0["f1"], g0["precision"], g0["recall"], "| after", g1["f1"], g1["precision"], g1["recall"], flush=True)
