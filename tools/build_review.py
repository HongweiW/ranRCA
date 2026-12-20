#!/usr/bin/env python3
"""Build the data files of the rendered review copy (review/index.html reads them).

Writes:
  review/cards.json   one JSON array, a record per line: every incident card and check card
                      (front matter fields plus the Markdown body)
  review/meta.json    counts and provenance (commit, date, dictionary sizes)

Run: python3 tools/build_review.py   then publish review/ (index.html, cards.json, meta.json).

Role in ranRCA: the user's light domain review at milestones (brief decision 7) reads the knowledge through this
rendered copy (artifact "ranRCA knowledge review").
"""
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "review"
FM = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)
KEEP = ["id", "name", "role", "domain", "source", "scope", "sla_minutes", "thin", "causes", "effects",
        "confused_with", "checks", "signature", "evidence", "inputs", "used_by"]


def records(folder, kind):
    """Yield one review record per card file: the kept front matter fields plus the Markdown body (check cards get domain
    CHK).
    """
    for p in sorted(folder.glob("*.md")):
        fm, body = FM.match(p.read_text()).groups()
        fm = yaml.safe_load(fm)
        rec = {"kind": kind, **{k: fm[k] for k in KEEP if k in fm}, "body": body.strip()}
        if kind == "check":
            rec.setdefault("name", re.search(r"^# (.+)$", body, re.M).group(1))
            rec["domain"] = "CHK"
            rec["role"] = "check"
        yield rec


def main():
    """Write review/cards.json and review/meta.json (counts from the dictionary, the commit and the build date)."""
    sys.path.insert(0, str(ROOT / "tools"))
    import lint_knowledge
    d = lint_knowledge.dictionary()
    recs = list(records(ROOT / "knowledge" / "cards" / "incidents", "incident"))
    recs += list(records(ROOT / "knowledge" / "cards" / "checks", "check"))
    OUT.mkdir(exist_ok=True)
    with (OUT / "cards.json").open("w") as f:
        f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n]\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                            text=True).stdout.strip()
    meta = {"built": datetime.date.today().isoformat(), "commit": commit,
            "counters": len(d["counters"]), "per_cell": d["per_cell"], "per_node": d["per_node"],
            "kpis": len(d["kpis"]), "alarms": len(d["alarms"]), "changes": len(d["changes"]),
            "telemetry": len(d["telemetry"]),
            "deferred": "CORE-003..005, SIG-002, SIG-003, SIG-005, SIG-007..010 (core and signalling phase)"}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"wrote review/cards.json ({len(recs)} records) and review/meta.json")


if __name__ == "__main__":
    main()
