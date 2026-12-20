"""Re-run the explain step (harness/explain.py: bands, data fit, links, assessment) and case linking\n(harness/linking.py) on saved runs and rescore. No LLM.

The bands depend only on the ranked causes, the model's confidences and the signature order, so a change to the band
rules is measured on saved answers. The run must come from the current detector (same case ids; checked).

Usage:
  PYTHONPATH=. .venv/bin/python tools/reexplain.py eval/results/<run>.json ...           # print the new scores
  PYTHONPATH=. .venv/bin/python tools/reexplain.py --write <tag> eval/results/<run>.json # also save as a new run

Role in ranRCA: the offline check of the band rules, the assessment and case linking (harness/explain.py,
harness/linking.py); also refreshes saved runs after those rules change, so the UI and docs show the current wording.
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
from harness.case import CaseView  # noqa: E402
from harness.explain import explain  # noqa: E402
from harness.features import Baselines  # noqa: E402
from harness.linking import link_cases  # noqa: E402
from harness.store import NetStore  # noqa: E402


def line(m, sc):
    """One printed summary line of a mode's ranked-cause scores, bands, grouping and links."""
    cal = " ".join(f"{b} {v['right']}/{v['of']}" for b, v in sc["calibration"].items())
    return (f"{m:6} top1 {sc['fault_top1']} top1|pair {sc['fault_top1_or_pair']} top3 {sc['fault_top3']} "
            f"shown {sc['fault_shown']} ({sc['shown_per_case']}/case) | {cal} | grouping {sc['grouping']['f1']} | "
            f"links {sc['links']}")


def main(argv):
    """Re-run explain and linking on each given run, rescore, print, and with --write save it as a new run."""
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
        if [c.cid for c in cases] != [c["cid"] for c in out["cases"]] or \
                not all(c.t0 == pd.Timestamp(d["t0"]) for c, d in zip(cases, out["cases"])):
            print(p.name, "skipped: the detector's cases differ from the run's")
            continue
        print(p.name)
        for m, d in out["modes"].items():
            res = copy.deepcopy(d["results"])
            for r in res:
                if r["answer"].get("ranked_roots") and r["case"] in cm:
                    explain(r["answer"], CaseView(store, base, cm[r["case"]]),
                            [x["id"] for x in r.get("signature_scores") or []])
            for r in res:
                r["answer"].pop("linked_to", None)
            link_cases(store, cases, res)
            sc = score(store, cases, truth, prim, by_case, res)
            sc["wall_seconds"] = d["score"].get("wall_seconds")
            print(" ", line(m, sc), flush=True)
            d["results"], d["score"] = res, sc
        if tag:
            out["reexplained_from"] = p.stem
            q = p.parent / f"{Path(out['net']).name}-{time.strftime('%Y%m%d-%H%M%S')}-{tag}.json"
            q.write_text(json.dumps(out, indent=1, default=str))
            q.with_suffix(".md").write_text(report(out))
            print("saved", q)
            time.sleep(1)


if __name__ == "__main__":
    main(sys.argv[1:])
