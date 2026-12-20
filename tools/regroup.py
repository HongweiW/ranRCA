"""Recompute grouped_symptoms of saved runs with the current grouping tool (same ranked roots, no LLM) and rescore.

Grouping depends only on the ranked roots, so a grouping change is measured on saved answers without re-running the
model. The run must come from the current detector (same case ids; checked).

Usage:
  PYTHONPATH=. .venv/bin/python tools/regroup.py eval/results/<run>.json ...          # print before / after
  PYTHONPATH=. .venv/bin/python tools/regroup.py --write <tag> eval/results/<run>.json  # also save as a new run
With --write the rescored run is saved as eval/results/<net>-<now>-<tag>.json (+ .md), with "regrouped_from" naming
the source run, so tools/build_results.py picks it up as the latest run of that tag.

Role in ranRCA: lets grouping be tuned without re-running the LLM (an hour per net2 run); every grouping change in
docs/findings.md was measured with it.
"""
import copy
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, ".")
sys.path.insert(0, "eval")
from run_eval import match_cases, report, score  # noqa: E402

from harness import detect  # noqa: E402
from harness.agent import Agent  # noqa: E402
from harness.case import CaseView  # noqa: E402
from harness.features import Baselines  # noqa: E402
from harness.store import NetStore  # noqa: E402

GROUPED_MODES = ("rules", "full", "board")     # the modes whose answers use the grouping tool


def main(argv):
    """Regroup and rescore each given run (only the modes that use the grouping tool); print before / after and
    optionally save.
    """
    tag = None
    if argv[:1] == ["--write"]:
        tag, argv = argv[1], argv[2:]
    for p in argv:
        p = Path(p)
        out = json.loads(p.read_text())
        store = NetStore(Path(out["net"]))
        base = Baselines(store)
        cases = detect.scan(store, base)
        truth = json.loads((Path(out["net"]) / "truth.json").read_text())
        prim, by_case = match_cases(store, cases, truth)
        cm = {c.cid: c for c in cases}
        same = [c.cid for c in cases] == [c["cid"] for c in out["cases"]] and \
            all(c.t0 == pd.Timestamp(d["t0"]) for c, d in zip(cases, out["cases"]))
        if not same:
            print(p.name, "skipped: the detector's cases differ from the run's")
            continue
        for m, d in out["modes"].items():
            if m not in GROUPED_MODES:
                continue
            res = copy.deepcopy(d["results"])
            for r in res:
                a = r["answer"]
                if a.get("ranked_roots"):
                    # the model's own groups, as the agent split them, go back in for the cascade gate's record
                    a["grouped_symptoms"] = (a.get("groups_from_model") or []) + (a.get("groups_dropped_by_gate") or [])
                    Agent._add_groups(a, CaseView(store, base, cm[r["case"]]))
            g0 = d["score"]["grouping"]
            sc = score(store, cases, truth, prim, by_case, res)
            sc["wall_seconds"] = d["score"].get("wall_seconds")
            g1 = sc["grouping"]
            print(p.name, m, "before", g0["f1"], g0["precision"], g0["recall"],
                  "| after", g1["f1"], g1["precision"], g1["recall"], flush=True)
            d["results"], d["score"] = res, sc
        if tag:
            out["regrouped_from"] = p.stem
            net = Path(out["net"]).name
            q = p.parent / f"{net}-{time.strftime('%Y%m%d-%H%M%S')}-{tag}.json"
            q.write_text(json.dumps(out, indent=1, default=str))
            q.with_suffix(".md").write_text(report(out))
            print("saved", q)
            time.sleep(1)


if __name__ == "__main__":
    main(sys.argv[1:])
