"""Shared pieces for external benchmarks (data that ranRCA's generator did not produce).

Each dataset adapter turns its samples into `ExtCase`s:
- `states`: ranRCA item name -> (state, info), using the same state words as harness.features
  (rise | drop | high | low | normal | n/a ...). Items the dataset cannot measure stay "n/a".
- `table`: a short plain-text evidence table (the dataset's own KPI names, baseline, window value, state), which is
  what the LLM reads.
- `context`: one paragraph about the setting (what was measured, at what granularity).
- `truth`: the dataset's own label; `accept`: the ranRCA card ids that count as correct for that label
  (from `mappings.yaml`). An empty `accept` means the label has no ranRCA card (a taxonomy gap).

Three rankers are scored on the same cases:
- `signature`: no LLM; every card's `signature` matched against the states (harness.shortlist.score_cell).
- `bare`: Nemotron with the 92-line taxonomy only.
- `cards`: Nemotron with the taxonomy plus the compact text of a card shortlist (signature top 8 + look-alikes and
  causes), the same knowledge the harness gives it.

Metrics: top-1 / top-3 against `accept` on in-taxonomy labels; for gap labels, the share answered "NONE".

Role in ranRCA: the external test of brief decision 7 (public datasets as external anchors). It reuses the harness's
knowledge (cards, signatures, shortlist) on outside datasets, so a score here says how much of the result comes from
the
cards rather than from a generator that shares the cards' author. Results are in docs/external_validation.md. Workstream C
(focused public-data work) is deferred by the user's decision of 2026-12-20; this code is unchanged by the ranked-
causes rebuild.
"""
import json
import math
import random
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from harness import llm  # noqa: E402
from harness.cards import all_cards, taxonomy_text  # noqa: E402
from harness.shortlist import score_cell  # noqa: E402

MAPPINGS = Path(__file__).with_name("mappings.yaml")


def mapping(dataset):
    """The dataset's label -> accepted card ids map from mappings.yaml."""
    return yaml.safe_load(MAPPINGS.read_text())[dataset]


class ExtCase:
    """One external sample: id, the dataset's label, the accepted card ids, item states, the evidence table and context.
    """
    def __init__(self, cid, truth, accept, states, table, context, meta=None):
        """Keep the case fields; accept becomes a list (empty = taxonomy gap)."""
        self.id, self.truth, self.accept = cid, truth, list(accept or [])
        self.states, self.table, self.context, self.meta = states, table, context, meta or {}


class ExtView:
    """The minimum of harness.case.View that score_cell needs: .focus and .state(name, cell)."""

    def __init__(self, states):
        """Wrap a name -> (state, info) map."""
        self.focus = ["x"]
        self._s = states

    def state(self, name, cell=None):
        return self._s.get(name, ("n/a", {}))


def signature_rank(case):
    """Every card scored by signature against the case's states, best first (cards with a hard mismatch dropped)."""
    view = ExtView(case.states)
    rows = sorted((score_cell(c, view, "x") for c in all_cards().values()), key=lambda r: -r["score"])
    return [r for r in rows if r["score"] > -9]


def shortlist(case, k=8, k_max=12):
    """The card shortlist the 'cards' ranker reads: signature top k plus look-alikes and causes of the top 3, at most
    k_max.
    """
    rows = signature_rank(case)
    out = [r["id"] for r in rows[:k]]
    cards = all_cards()
    for r in rows[:3]:
        for rel in (cards[r["id"]].meta.get("confused_with") or []) + (cards[r["id"]].meta.get("causes") or []):
            if rel in cards and rel not in out and len(out) < k_max:
                out.append(rel)
    return out


SYS = """You are a radio access network (RAN) root-cause analyst. You get the evidence for one incident and must name
its most likely root causes from the ranRCA taxonomy. Use only the evidence given; say which readings support each
answer. If no taxonomy entry fits the evidence, answer "NONE" as the first id.
Answer with one JSON object only:
{"ranked": ["<id>", "<id>", "<id>"], "why": "<two or three sentences citing the readings>"}"""


def _ask(case, cards_text, usage):
    """One Nemotron call (no thinking): setting, evidence, taxonomy and optional card text in; up to 3 ranked ids and the
    reason out.
    """
    parts = [f"SETTING\n{case.context}", f"EVIDENCE\n{case.table}", f"TAXONOMY\n{taxonomy_text()}"]
    if cards_text:
        parts.append("CANDIDATE CARDS (interpretation knowledge for the best signature matches; the answer may still be "
                     "any taxonomy id)\n" + cards_text)
    obj, raw = llm.chat([{"role": "system", "content": SYS}, {"role": "user", "content": "\n\n=====\n\n".join(parts)}],
                        think=False, max_tokens=1500, temperature=0.2, usage=usage)
    ranked = [str(x).strip().split()[0].upper() for x in (obj or {}).get("ranked", []) if str(x).strip()]
    return ranked[:3], (obj or {}).get("why", raw[-400:] if raw else "")


def run_case(case, modes, usage):
    """Run the requested rankers (signature, bare, cards) on one case."""
    out = {"id": case.id, "truth": case.truth, "accept": case.accept, "meta": case.meta}
    if "signature" in modes or "cards" in modes:
        sl = shortlist(case)
        out["shortlist"] = sl
        out["signature"] = {"ranked": [r["id"] for r in signature_rank(case)[:3]]}
    if "bare" in modes:
        r, why = _ask(case, "", usage)
        out["bare"] = {"ranked": r, "why": why}
    if "cards" in modes:
        txt = "\n\n".join(all_cards()[i].compact() for i in out["shortlist"])
        r, why = _ask(case, txt, usage)
        out["cards"] = {"ranked": r, "why": why}
    return out


def score(results, modes):
    """Top-1 / top-3 on in-taxonomy labels, the share of gap labels answered NONE, per-label scores and top picks, and
    shortlist recall.
    """
    rep = {}
    for m in modes:
        inn = [r for r in results if r["accept"] and m in r]
        gap = [r for r in results if not r["accept"] and m in r]
        top1 = sum(1 for r in inn if r[m]["ranked"][:1] and r[m]["ranked"][0] in r["accept"])
        top3 = sum(1 for r in inn if set(r[m]["ranked"][:3]) & set(r["accept"]))
        none = sum(1 for r in gap if r[m]["ranked"][:1] == ["NONE"])
        per = defaultdict(lambda: [0, 0, 0])
        for r in inn:
            p = per[r["truth"]]
            p[0] += 1
            p[1] += bool(r[m]["ranked"][:1] and r[m]["ranked"][0] in r["accept"])
            p[2] += bool(set(r[m]["ranked"][:3]) & set(r["accept"]))
        picks = defaultdict(Counter)
        for r in results:
            if m in r and r[m]["ranked"]:
                picks[r["truth"]][r[m]["ranked"][0]] += 1
        rep[m] = {"n": len(inn), "top1": round(top1 / max(1, len(inn)), 3), "top3": round(top3 / max(1, len(inn)), 3),
                  "gap_n": len(gap), "gap_none": round(none / max(1, len(gap)), 3),
                  "per_label": {k: {"n": v[0], "top1": round(v[1] / v[0], 2), "top3": round(v[2] / v[0], 2)}
                                for k, v in sorted(per.items())},
                  "top_pick_per_label": {k: dict(v.most_common(3)) for k, v in sorted(picks.items())}}
    sl = [r for r in results if r["accept"] and "shortlist" in r]
    if sl:
        rep["shortlist_recall"] = round(sum(1 for r in sl if set(r["shortlist"]) & set(r["accept"])) / len(sl), 3)
    return rep


def run(cases, modes, jobs, out_path):
    """Run every case in parallel, score, and write the report and results as JSON."""
    usage = llm.Usage()
    t0 = time.time()
    with ThreadPoolExecutor(jobs) as ex:
        results = list(ex.map(lambda c: run_case(c, modes, usage), cases))
    rep = {"cases": len(cases), "modes": modes, "seconds": round(time.time() - t0), "usage": usage.to_dict(),
           "score": score(results, modes)}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"report": rep, "results": results}, indent=1))
    return rep


def stratified(cases, per_label, seed=7):
    """A fixed sample of at most per_label cases per label (seeded, so runs compare)."""
    rng = random.Random(seed)
    by = defaultdict(list)
    for c in cases:
        by[c.truth].append(c)
    out = []
    for k in sorted(by):
        v = by[k]
        rng.shuffle(v)
        out += v[:per_label]
    return out


def robust_state(value, ref, z_lim=3.5, floor=1e-9):
    """State of a window statistic against reference window statistics (same window length) from normal data."""
    import numpy as np
    ref = np.asarray(ref, float)
    ref = ref[~np.isnan(ref)]
    if len(ref) < 5 or value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a", {}
    med = float(np.median(ref))
    # floor: a constant reference (e.g. a fixed MCS) has MAD 0; 2 % of the level or the given floor stands in
    spread = max(float(np.median(np.abs(ref - med))) * 1.4826, 0.02 * abs(med), floor)
    z = (value - med) / spread
    st = "rise" if z > z_lim else "drop" if z < -z_lim else "normal"
    return st, {"value": round(float(value), 3), "baseline": round(med, 3), "z": round(z, 1)}
