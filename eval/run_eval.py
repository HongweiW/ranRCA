#!/usr/bin/env python3
"""End-to-end evaluation on a generated network: detect cases, run the agent in one or more modes, score against the
generator's ground truth.

  .venv/bin/python eval/run_eval.py --net data/generated/net1 --modes rules,bare,tools,full [--limit N] [--jobs 4]

Matching: every truth instance (except area weather, which is scored only if it opens a case of its own) is matched to
the detected case on its site(s) whose time window overlaps and whose onset is closest to the truth start. A case with
no truth instance is a false-alarm case: the right answer is a benign or noise explanation.

Scores (per mode):
  detection recall of fault roots; top-1 / top-3 on the root incident id (truth roots and benign/process instances);
  grouping precision / recall / F1 on (incident, object) pairs of the truth members; false-alarm cases whose top root
  is a fault (should be benign); tokens and seconds per case.
Writes eval/results/<net>-<timestamp>.json and eval/results/<net>-<timestamp>.md.
"""
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness import detect  # noqa: E402
from harness.agent import NUM_RE, Agent  # noqa: E402
from harness.cards import taxonomy  # noqa: E402
from harness.features import Baselines  # noqa: E402
from harness.store import NetStore  # noqa: E402

BENIGN_OK = {"RNX-025", "RNX-029", "RNX-030", "SVC-004", "RNX-032"}  # acceptable answers for a false-alarm case
NOT_FAULT = {i for i, (_, r) in taxonomy().items() if r.split()[0] in ("benign", "process")}


def truth_sites(store, r):
    o = r["object_id"]
    ss = set()
    if store.site_of(o):
        ss.add(store.site_of(o))
    if o.startswith("H") and o[1:].isdigit():
        ss |= set(store.sites[store.sites.hub_id == o].site_id)
    if o.startswith("AREA-"):
        ss |= set(store.sites[store.sites.hub_id == o[5:]].site_id)
    for m in r.get("members") or []:          # e.g. a compute-node root: its DU's site
        if store.site_of(m["object_id"]):
            ss.add(store.site_of(m["object_id"]))
    sites_note = (r.get("notes") or {}).get("sites")
    if sites_note:
        ss |= set(sites_note)
    return ss


def match_cases(store, cases, truth):
    """truth iid -> primary case id; case id -> list of truth rows it is primary for."""
    prim, by_case = {}, {}
    for r in truth:
        st, en = pd.Timestamp(r["start"]), pd.Timestamp(r["end"])
        ts = truth_sites(store, r)
        main = store.site_of(r["object_id"])
        cand = [c for c in cases if c.t0 < en + pd.Timedelta("1h") and c.t1 > st and ts & set(c.sites)]
        if r["incident"] == "RNX-030":   # area weather: only if a case starts with it
            cand = [c for c in cand if abs(c.t0 - st) <= pd.Timedelta("3h")]
        if not cand:
            continue
        cand.sort(key=lambda c: (main not in c.sites, abs(c.t0 - st)))
        prim[r["iid"]] = cand[0].cid
        by_case.setdefault(cand[0].cid, []).append(r)
    return prim, by_case


def group_pairs(store, members):
    out = set()
    for m in members:
        out.add((m["incident"], m["object_id"]))
    return out


def score_groups(store, truth_rows, ans):
    want = set()
    for r in truth_rows:
        want |= group_pairs(store, r.get("members") or [])
    got = [(g["incident"], str(g.get("where", ""))) for g in ans.get("grouped_symptoms", [])]
    tp = 0
    used = set()
    for inc, obj in want:
        site = store.site_of(obj)
        for k, (gi, gw) in enumerate(got):
            if k in used or gi != inc:
                continue
            if obj in gw or (site and site in gw):
                tp += 1
                used.add(k)
                break
    return tp, len(got), len(want)


def run_mode(store, base, cases, by_case, mode, jobs, think):
    agent = Agent(store, base, mode=mode, think_verdict=think)
    todo = [c for c in cases if c.cid in by_case or True]

    def one(c):
        try:
            return agent.run(c)
        except Exception as e:  # keep the run going; report the failure
            return {"case": c.cid, "mode": mode, "error": repr(e), "answer": {"ranked_roots": [], "grouped_symptoms": []},
                    "usage": {}, "seconds": 0}

    with ThreadPoolExecutor(jobs if mode != "rules" else 1) as ex:
        res = list(ex.map(one, todo))
    return res


def grounded(ev, summary):
    """Evidence quality: the item names a data item of the summary and every number it quotes is in the summary."""
    names = re.findall(r"[A-Za-z][\w.\-]*[._][\w.\-]+|[A-Z][A-Z_]{3,}", ev)
    if not names or not any(n in summary for n in names):
        return False
    nums = [n for n in NUM_RE.findall(ev) if not re.fullmatch(r"\d", n)]
    return all(n in summary for n in nums)


def evidence_quality(results):
    n_ans = n_ev = n_ok = 0
    for r in results:
        roots = r["answer"].get("ranked_roots") or []
        if not roots or roots[0].get("padded") or not r.get("summary"):
            continue
        evs = [str(e) for e in roots[0].get("evidence") or []]
        n_ans += 1
        n_ev += len(evs)
        n_ok += sum(grounded(e, r["summary"]) for e in evs)
    return {"answers": n_ans, "evidence_per_answer": round(n_ev / n_ans, 1) if n_ans else None,
            "grounded_share": round(n_ok / n_ev, 3) if n_ev else None}


def score(store, cases, truth, prim, by_case, results):
    by = {r["case"]: r for r in results}
    rows = []
    for t in truth:
        cid = prim.get(t["iid"])
        if t["incident"] == "RNX-030" and not cid:
            continue
        r = by.get(cid) if cid else None
        roots = [x["incident"] for x in (r["answer"]["ranked_roots"] if r else [])]
        rows.append({"iid": t["iid"], "incident": t["incident"], "role": t["role"], "case": cid,
                     "detected": cid is not None, "top1": roots[:1] == [t["incident"]],
                     "top3": t["incident"] in roots[:3], "roots": roots[:3],
                     "shared_case": cid is not None and len(by_case.get(cid, [])) > 1,
                     "top3_any_in_case": cid is not None and t["incident"] in roots[:3]})
    # a case shared by several truth instances: top-1 counts as correct if it names any of them
    for row in rows:
        if row["shared_case"] and not row["top1"]:
            others = {x["incident"] for x in by_case[row["case"]]}
            row["top1_shared"] = bool(row["roots"]) and row["roots"][0] in others and row["incident"] in row["roots"][:3]
    fa = [c.cid for c in cases if c.cid not in by_case]
    fa_rows = []
    cmap = {c.cid: c for c in cases}
    for cid in fa:
        r = by.get(cid)
        top = r["answer"]["ranked_roots"][0]["incident"] if r and r["answer"]["ranked_roots"] else None
        # a second case of a real incident (same incident named, overlapping sites and time) is a duplicate ticket,
        # not a false alarm
        c = cmap[cid]
        dup = next((t["iid"] for t in truth if t["incident"] == top and set(c.sites) & truth_sites(store, t)
                    and pd.Timestamp(t["start"]) <= c.t1 and c.t0 <= pd.Timestamp(t["end"]) + pd.Timedelta("6h")), None)
        fa_rows.append({"case": cid, "top": top, "duplicate_of": dup,
                        "fault": (top not in NOT_FAULT if top else False) and not dup})
    tp = np_ = nt = 0
    for cid, trs in by_case.items():
        r = by.get(cid)
        if not r:
            continue
        a, b, c = score_groups(store, trs, r["answer"])
        tp, np_, nt = tp + a, np_ + b, nt + c
    faults = [x for x in rows if x["role"] == "root"]
    others = [x for x in rows if x["role"] != "root"]

    def rate(xs, k):
        return round(sum(x[k] for x in xs) / len(xs), 3) if xs else None

    det = [x for x in faults if x["detected"]]
    use = [r for r in results if r.get("usage")]
    P = tp / np_ if np_ else None
    R = tp / nt if nt else None
    F = 2 * P * R / (P + R) if P and R else 0.0
    return {
        "n_cases": len(cases), "n_fault_truth": len(faults), "detected_faults": len(det),
        "fault_top1": rate(det, "top1"), "fault_top3": rate(det, "top3"),
        "fault_top1_all": rate(faults, "top1"), "fault_top3_all": rate(faults, "top3"),
        "benign_top1": rate([x for x in others if x["detected"]], "top1"),
        "benign_top3": rate([x for x in others if x["detected"]], "top3"),
        "grouping": {"tp": tp, "predicted": np_, "truth": nt, "precision": P and round(P, 3),
                     "recall": R and round(R, 3), "f1": round(F, 3)},
        "false_alarm_cases": len(fa) - sum(1 for x in fa_rows if x["duplicate_of"]),
        "false_alarm_called_fault": sum(x["fault"] for x in fa_rows),
        "duplicate_cases": sum(1 for x in fa_rows if x["duplicate_of"]),
        "tokens_per_case": round(sum(r["usage"].get("prompt_tokens", 0) + r["usage"].get("completion_tokens", 0)
                                     for r in use) / max(1, len(use))),
        "llm_calls_per_case": round(sum(r["usage"].get("calls", 0) for r in use) / max(1, len(use)), 1),
        "seconds_per_case": round(sum(r.get("seconds", 0) for r in results) / max(1, len(results)), 1),
        "errors": sum(1 for r in results if r.get("error")),
        "evidence": evidence_quality(results),
        "rows": rows, "false_alarms": fa_rows,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--net", default="data/generated/net1")
    ap.add_argument("--modes", default="rules,bare,tools,full")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="only the first N cases (smoke test)")
    ap.add_argument("--no-think", action="store_true")
    ap.add_argument("--tag", default="")
    ap.add_argument("--report", help="rewrite the .md report of a saved .json run and exit")
    ap.add_argument("--rescore", help="recompute the scores of a saved .json run (same detector), rewrite .json and .md")
    a = ap.parse_args()
    if a.rescore:
        p = Path(a.rescore)
        out = json.loads(p.read_text())
        store = NetStore(Path(out["net"]))
        base = Baselines(store)
        cases = detect.scan(store, base)
        truth = json.loads((Path(out["net"]) / "truth.json").read_text())
        prim, by_case = match_cases(store, cases, truth)
        for m, d in out["modes"].items():
            wall = d["score"].get("wall_seconds")
            d["score"] = score(store, cases, truth, prim, by_case, d["results"])
            d["score"]["wall_seconds"] = wall
        p.write_text(json.dumps(out, indent=1, default=str))
        p.with_suffix(".md").write_text(report(out))
        return
    if a.report:
        p = Path(a.report)
        p.with_suffix(".md").write_text(report(json.loads(p.read_text())))
        return
    net = Path(a.net)
    store = NetStore(net)
    base = Baselines(store)
    t0 = time.time()
    cases = detect.scan(store, base)
    truth = json.loads((net / "truth.json").read_text())
    prim, by_case = match_cases(store, cases, truth)
    if a.limit:
        keep = {c.cid for c in cases[: a.limit]}
        cases = [c for c in cases if c.cid in keep]
        truth = [t for t in truth if prim.get(t["iid"]) in keep]
        by_case = {k: v for k, v in by_case.items() if k in keep}
    print(f"{len(cases)} cases, {len(truth)} truth instances, detect {time.time() - t0:.0f}s", flush=True)
    out = {"net": str(net), "manifest": store.manifest["config"], "cases": [c.to_dict() for c in cases],
           "match": prim, "modes": {}}
    for mode in a.modes.split(","):
        t1 = time.time()
        res = run_mode(store, base, cases, by_case, mode, a.jobs, not a.no_think)
        sc = score(store, cases, truth, prim, by_case, res)
        sc["wall_seconds"] = round(time.time() - t1)
        out["modes"][mode] = {"score": sc, "results": res}
        print(f"{mode:6} fault top1 {sc['fault_top1']} top3 {sc['fault_top3']} (detected {sc['detected_faults']}/"
              f"{sc['n_fault_truth']}) benign top1 {sc['benign_top1']} top3 {sc['benign_top3']} grouping F1 "
              f"{sc['grouping']['f1']} FA {sc['false_alarm_called_fault']}/{sc['false_alarm_cases']} dup {sc.get('duplicate_cases', 0)} "
              f"tok/case {sc['tokens_per_case']} ({sc['wall_seconds']}s)", flush=True)
    res_dir = ROOT / "eval" / "results"
    res_dir.mkdir(exist_ok=True)
    stem = f"{net.name}-{time.strftime('%Y%m%d-%H%M%S')}{('-' + a.tag) if a.tag else ''}"
    (res_dir / f"{stem}.json").write_text(json.dumps(out, indent=1, default=str))
    (res_dir / f"{stem}.md").write_text(report(out))
    print("saved", (res_dir / f"{stem}.md").relative_to(ROOT))


def report(out):
    """Markdown report from a saved run (also: python eval/run_eval.py --report <json>)."""
    L = [f"# Evaluation: {out['net']}", "", "| mode | fault top-1 | fault top-3 | detected faults | benign/process top-1 | "
         "top-3 | grouping P / R / F1 | false alarms called fault | evidence grounded | LLM calls / case | tokens / case | "
         "s / case |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m, d in out["modes"].items():
        s = d["score"]
        g = s["grouping"]
        L.append(f"| {m} | {s['fault_top1']} | {s['fault_top3']} | {s['detected_faults']}/{s['n_fault_truth']} | "
                 f"{s['benign_top1']} | {s['benign_top3']} | {g['precision']} / {g['recall']} / {g['f1']} | "
                 f"{s['false_alarm_called_fault']}/{s['false_alarm_cases']} | "
                 f"{(s.get('evidence') or {}).get('grounded_share')} | {s['llm_calls_per_case']} | "
                 f"{s['tokens_per_case']} | {s['seconds_per_case']} |")
    L += ["", "Top-1 / top-3 over detected instances; the `_all` variants in the JSON count undetected faults as misses.", ""]
    modes = list(out["modes"])
    types = sorted({r["incident"] for d in out["modes"].values() for r in d["score"]["rows"] if r["role"] == "root"})
    if len(types) > 1:
        L += ["## Fault top-1 / top-3 by incident type (detected instances)", "",
              "| incident | n | " + " | ".join(modes) + " |", "|---|---|" + "---|" * len(modes)]
        for t in types:
            cells = []
            for m in modes:
                xs = [r for r in out["modes"][m]["score"]["rows"] if r["incident"] == t and r["role"] == "root" and r["detected"]]
                cells.append(f"{sum(x['top1'] for x in xs)}/{sum(x['top3'] for x in xs)} of {len(xs)}" if xs else "–")
            n = len([r for r in out["modes"][modes[0]]["score"]["rows"] if r["incident"] == t and r["role"] == "root"])
            L.append(f"| {t} | {n} | " + " | ".join(cells) + " |")
        L.append("")
    for m, d in out["modes"].items():
        L += [f"## {m}", "", "| truth | incident | case | top-3 answer | top-1 | top-3 |", "|---|---|---|---|---|---|"]
        for r in d["score"]["rows"]:
            L.append(f"| {r['iid']} | {r['incident']} | {r['case']} | {', '.join(r['roots'])} | {'✓' if r['top1'] else ''} | "
                     f"{'✓' if r['top3'] else ''} |")
        fa = d["score"]["false_alarms"]
        if fa:
            L += ["", "False-alarm cases (no truth instance): " + ", ".join(f"{x['case']}→{x['top']}" for x in fa)]
        L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
