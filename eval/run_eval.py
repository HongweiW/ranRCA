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

Role in ranRCA: the measurement behind every claim in docs/results.md and docs/findings.md. It runs the same
detector and agent an operator would get, then compares with the generator's truth.json (which the harness never
reads). tools/regroup.py and tools/reexplain.py import match_cases, score and report to rescore saved runs;
tools/build_results.py and the UI read the saved .json files.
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
from harness.explain import BANDS, SHOWN  # noqa: E402
from harness.features import Baselines  # noqa: E402
from harness.linking import link_cases  # noqa: E402
from harness.store import NetStore  # noqa: E402

BENIGN_OK = {"RNX-025", "RNX-029", "RNX-030", "SVC-004", "RNX-032"}  # acceptable answers for a false-alarm case
NOT_FAULT = {i for i, (_, r) in taxonomy().items() if r.split()[0] in ("benign", "process")}


def truth_sites(store, r):
    """Every site a truth instance touches: its object's site, all sites of a hub or area, its members' sites and
    any sites listed in its notes. Used to match truth to cases and duplicates to incidents.
    """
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
    """The (incident, object) pairs of a truth instance's cascade members: what grouping is scored on."""
    out = set()
    for m in members:
        out.add((m["incident"], m["object_id"]))
    return out


def score_groups(store, truth_rows, ans):
    """(true positives, proposals, truth pairs) for one case. A proposal matches a truth member with the same
    incident on the same object or its site; each proposal counts once.
    """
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
    """Run the agent in one mode on every case (jobs in parallel; rules mode serially, it has no LLM wait), then
    link repeat cases. An exception becomes an error result so one bad case does not stop a 1-hour run.
    """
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
    link_cases(store, cases, res)
    return res


def grounded(ev, summary):
    """Evidence quality: the item names a data item of the summary and every number it quotes is in the summary."""
    names = re.findall(r"[A-Za-z][\w.\-]*[._][\w.\-]+|[A-Z][A-Z_]{3,}", ev)
    if not names or not any(n in summary for n in names):
        return False
    nums = [n for n in NUM_RE.findall(ev) if not re.fullmatch(r"\d", n)]
    return all(n in summary for n in nums)


def evidence_quality(results):
    """Share of the first cause's evidence items that are grounded (grounded()), over answers that have one."""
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


def score_links(store, cases, truth, prim, results):
    """Linked cases (harness/linking.py) against the truth. Each truth instance overlaps a set of cases (its sites, its
    time window plus 6 h). A link B -> A is right when A and B overlap the same instance. A duplicate is a case that is
    primary for no instance but overlaps an instance whose primary case started earlier; it is found when linked."""
    over = {}
    for t in truth:
        st, en = pd.Timestamp(t["start"]), pd.Timestamp(t["end"]) + pd.Timedelta("6h")
        ts = truth_sites(store, t)
        over[t["iid"]] = {c.cid for c in cases if c.t0 <= en and c.t1 >= st and ts & set(c.sites)}
    primary = set(prim.values())
    cmap = {c.cid: c for c in cases}
    dups = set()
    for iid, cs in over.items():
        p = prim.get(iid)
        if p:
            dups |= {c for c in cs if c not in primary and cmap[c].t0 > cmap[p].t0}
    right = wrong = 0
    found = set()
    for r in results:
        lk = (r.get("answer") or {}).get("linked_to")
        if not lk:
            continue
        ok = any(r["case"] in cs and lk["case"] in cs for cs in over.values())
        right, wrong = right + ok, wrong + (not ok)
        if ok and r["case"] in dups:
            found.add(r["case"])
    return {"linked": right + wrong, "right": right, "wrong": wrong, "duplicates": len(dups), "duplicates_linked": len(found)}


def score(store, cases, truth, prim, by_case, results):
    """All scores of one mode: detection, top-1 / top-3 (faults and benign apart), top-1 or linked pair, truth
    among shown causes, accuracy per confidence band, grouping P/R/F1, false alarms (and at normal priority),
    duplicate
    cases, linked cases, evidence grounding, calls, tokens and time; plus per-instance rows for the report.
    """
    by = {r["case"]: r for r in results}
    rows = []
    for t in truth:
        cid = prim.get(t["iid"])
        if t["incident"] == "RNX-030" and not cid:
            continue
        r = by.get(cid) if cid else None
        rr = r["answer"]["ranked_roots"] if r else []
        roots = [x["incident"] for x in rr]
        shown = [x["incident"] for x in rr if x.get("band", "medium") in SHOWN]
        pair = ((r or {}).get("answer", {}).get("assessment") or {}).get("pair") or []
        rows.append({"shown": t["incident"] in shown, "n_shown": len(shown),
                     "top1_or_pair": roots[:1] == [t["incident"]] or t["incident"] in pair,
                     "band": next((x.get("band") for x in rr if x["incident"] == t["incident"]), None),
                     "assessment": ((r or {}).get("answer", {}).get("assessment") or {}).get("kind"),
                     "iid": t["iid"], "incident": t["incident"], "role": t["role"], "case": cid,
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
        fa_rows.append({"case": cid, "top": top, "duplicate_of": dup, "priority": c.priority,
                        "fault": (top not in NOT_FAULT if top else False) and not dup})
    links = score_links(store, cases, truth, prim, results)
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
    # calibration: every listed cause of a case with truth, by band: how often it is one of the case's truth incidents
    cal = {b: [0, 0] for b in BANDS}
    for cid, trs in by_case.items():
        r = by.get(cid)
        if not r:
            continue
        want = {x["incident"] for x in trs}
        for x in r["answer"].get("ranked_roots") or []:
            b = x.get("band")
            if b in cal:
                cal[b][0] += x["incident"] in want
                cal[b][1] += 1
    use = [r for r in results if r.get("usage")]
    P = tp / np_ if np_ else None
    R = tp / nt if nt else None
    F = 2 * P * R / (P + R) if P and R else 0.0
    return {
        "n_cases": len(cases), "n_fault_truth": len(faults), "detected_faults": len(det),
        "fault_top1": rate(det, "top1"), "fault_top3": rate(det, "top3"),
        "fault_top1_all": rate(faults, "top1"), "fault_top3_all": rate(faults, "top3"),
        "fault_top1_or_pair": rate(det, "top1_or_pair"), "fault_shown": rate(det, "shown"),
        "shown_per_case": round(sum(x["n_shown"] for x in det) / len(det), 2) if det else None,
        "calibration": {b: {"right": v[0], "of": v[1], "rate": round(v[0] / v[1], 3) if v[1] else None}
                        for b, v in cal.items()},
        "benign_top1": rate([x for x in others if x["detected"]], "top1"),
        "benign_top3": rate([x for x in others if x["detected"]], "top3"),
        "grouping": {"tp": tp, "predicted": np_, "truth": nt, "precision": P and round(P, 3),
                     "recall": R and round(R, 3), "f1": round(F, 3)},
        "false_alarm_cases": len(fa) - sum(1 for x in fa_rows if x["duplicate_of"]),
        "false_alarm_called_fault": sum(x["fault"] for x in fa_rows),
        "false_alarm_called_fault_normal_priority": sum(x["fault"] for x in fa_rows if x["priority"] != "low"),
        "low_priority_cases": sum(1 for c in cases if c.priority == "low"),
        "low_priority_with_truth": sum(1 for c in cases if c.priority == "low" and c.cid in by_case),
        "duplicate_cases": sum(1 for x in fa_rows if x["duplicate_of"]),
        "tokens_per_case": round(sum(r["usage"].get("prompt_tokens", 0) + r["usage"].get("completion_tokens", 0)
                                     for r in use) / max(1, len(use))),
        "llm_calls_per_case": round(sum(r["usage"].get("calls", 0) for r in use) / max(1, len(use)), 1),
        "seconds_per_case": round(sum(r.get("seconds", 0) for r in results) / max(1, len(results)), 1),
        "errors": sum(1 for r in results if r.get("error")),
        "links": links,
        "evidence": evidence_quality(results),
        "rows": rows, "false_alarms": fa_rows,
    }


def main():
    """Command line: run modes on a network, or --rescore / --report a saved run. Writes
    eval/results/<net>-<time>[-<tag>].json and .md.
    """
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
    L += ["## Ranked causes with confidence (harness/explain.py)", "",
          "| mode | top-1 or linked pair | truth among shown causes | shown causes / case | high | medium | low | unlikely |",
          "|---|---|---|---|---|---|---|---|"]
    for m, d in out["modes"].items():
        s = d["score"]
        cal = s.get("calibration") or {}
        cells = [f"{v['right']}/{v['of']}" + (f" ({v['rate']:.0%})" if v.get("rate") is not None else "")
                 for v in (cal.get(b, {"right": 0, "of": 0}) for b in ("high", "medium", "low", "unlikely"))]
        L.append(f"| {m} | {s.get('fault_top1_or_pair')} | {s.get('fault_shown')} | {s.get('shown_per_case')} | "
                 + " | ".join(cells) + " |")
    L += ["", "A band cell is: listed causes in that band that are one of the case's truth incidents / all listed causes "
          "in that band. Shown causes are the high, medium and low ones.", ""]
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
        L += [f"## {m}", "", "| truth | incident | case | top-3 answer | top-1 | top-3 | band of the truth | assessment |",
              "|---|---|---|---|---|---|---|---|"]
        for r in d["score"]["rows"]:
            L.append(f"| {r['iid']} | {r['incident']} | {r['case']} | {', '.join(r['roots'])} | {'✓' if r['top1'] else ''} | "
                     f"{'✓' if r['top3'] else ''} | {r.get('band') or ''} | {r.get('assessment') or ''} |")
        fa = d["score"]["false_alarms"]
        if fa:
            L += ["", "False-alarm cases (no truth instance): " + ", ".join(f"{x['case']}→{x['top']}" for x in fa)]
        L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
