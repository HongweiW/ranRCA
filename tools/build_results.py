"""Collect the latest saved evaluation runs into docs/results.md (headline tables; per-case detail stays in
eval/results/<run>.md).

    python tools/build_results.py

Role in ranRCA: the step from saved runs to the published numbers. docs/results.md, eval/results/summary.csv and
by_type.csv (read by the results artifact) come from here; run it after any new or rescored run.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
MODE_ORDER = ["rules", "bare", "tools", "full", "board"]
NET = {"m2": "net1 slice", "m3": "net2 wide", "m3-ablation": "net2 wide", "m4-noalarm": "net2 no alarms",
       "m4-lossy": "net2 lossy", "m4-quiet": "net3 quiet"}
TAGS = [("m2", "net1: vertical slice (5 fault types + confounders)"),
        ("m3", "net2: wide (21 incident types)"),
        ("m3-ablation", "net2: wide, LLM without the harness"),
        ("m4-noalarm", "net2 without any alarms"),
        ("m4-lossy", "net2 with lossy evidence"),
        ("m4-quiet", "net3: no faults (false-alarm test)")]


def latest(tag):
    """The newest saved run with this tag (by timestamped file name) and its stem; (None, None) if there is none."""
    runs = sorted(RES.glob(f"*-{tag}.json"))
    return json.loads(runs[-1].read_text()) if runs else None, (runs[-1].stem if runs else None)


def pct(x):
    """A share as a whole percent for the tables; '–' when undefined."""
    return "–" if x is None else f"{100 * x:.0f} %"


def row(mode, s):
    """One headline table row of a mode's scores."""
    g = s["grouping"]
    return (f"| {mode} | {pct(s['fault_top1'])} | {pct(s['fault_top3'])} | {s['detected_faults']}/{s['n_fault_truth']} | "
            f"{pct(s['benign_top1'])} | {pct(s['benign_top3'])} | {g['f1']} | "
            f"{s['false_alarm_called_fault']}/{s['false_alarm_cases']} | {s.get('duplicate_cases', '–')} | {pct((s.get('evidence') or {}).get('grounded_share'))} | "
            f"{s['llm_calls_per_case']} | "
            f"{s['tokens_per_case']:,} | {s['seconds_per_case']} |")


RANKED = [("ranked", "net1 slice"), ("ranked", "net2 wide"), ("ranked-lossy", "net2 lossy"),
          ("ranked-noalarm", "net2 no alarms"), ("ranked-quiet", "net3 quiet")]


def ranked_section():
    """Ranked causes with confidence bands (harness/explain.py), linked cases and low priority, from the runs tagged
    ranked*. net1 and net2 share the tag 'ranked'; each network's latest run is used."""
    L = ["## Ranked causes with confidence (2026-12-20)", "",
         "The RCA lists its probable causes with a confidence band set in code (harness/explain.py) instead of settling "
         "on one root. Top-1 or pair: the truth is first, or it is in the linked pair the assessment names. Truth shown: "
         "the truth is among the causes listed as high, medium or low. Band cells: listed causes in that band that are "
         "a truth incident of their case / all listed causes in that band. Links: duplicate cases linked to the open "
         "incident (right / made; found / duplicates). False alarms at normal priority leave out the low-priority "
         "one-cell cases.", "",
         "| network | top-1 | top-1 or pair | top-3 | truth shown | shown / case | high | medium | low | unlikely | "
         "grouping F1 | links right / made | duplicates found | false alarms (normal priority) | tokens / case |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    seen = set()
    for tag, net in RANKED:
        runs = [p for p in sorted(RES.glob(f"*-{tag}.json")) if p.stem.startswith(net.split()[0] + "-")]
        if not runs or runs[-1] in seen:
            continue
        seen.add(runs[-1])
        out = json.loads(runs[-1].read_text())
        sc = out["modes"].get("full", {}).get("score")
        if not sc:
            continue
        cal = sc.get("calibration") or {}
        band = lambda b: (f"{cal[b]['right']}/{cal[b]['of']}" + (f" ({pct(cal[b]['rate'])})" if cal[b]["rate"] is not None else "")) if b in cal else "–"   # noqa: E731
        lk = sc.get("links") or {}
        L.append(f"| {net} | {pct(sc['fault_top1'])} | {pct(sc.get('fault_top1_or_pair'))} | {pct(sc['fault_top3'])} | "
                 f"{pct(sc.get('fault_shown'))} | {sc.get('shown_per_case') or '–'} | {band('high')} | {band('medium')} | "
                 f"{band('low')} | {band('unlikely')} | {sc['grouping']['f1']} | {lk.get('right', '–')} / {lk.get('linked', '–')} | "
                 f"{lk.get('duplicates_linked', '–')} / {lk.get('duplicates', '–')} | "
                 f"{sc.get('false_alarm_called_fault_normal_priority', sc['false_alarm_called_fault'])}/{sc['false_alarm_cases']} | "
                 f"{sc['tokens_per_case']:,} |")
    L.append("")
    return L if len(L) > 7 else []


def main():
    """Write docs/results.md (ranked-causes section, then one section per tagged network, then net2 by type) and the two
    CSV files.
    """
    L = ["# Results", "",
         "Generated by `tools/build_results.py` from the latest runs in `eval/results/` (per-case answers in the "
         "matching `.md`). Local Nemotron-3-Nano-30B-A3B (FP8, vLLM, 32k context) on one GH200.", "",
         "Fault top-1 / top-3: share of detected fault roots whose incident id is first / in the first three. "
         "Benign: special events, data gaps, maintenance, weather (should be named, not called a fault). Grouping: "
         "F1 over (incident, object) cascade members. False alarms: cases with no truth instance whose answer is a "
         "fault; a second case that names a real incident active on the same sites is a duplicate case instead. "
         "Evidence grounded: share of the top root's cited evidence that names a data item of the case summary and "
         "quotes only numbers found there. Seconds per case are wall time with 8 cases in parallel on one GPU.", ""]
    L += ranked_section()
    head = ("| mode | fault top-1 | fault top-3 | detected | benign top-1 | benign top-3 | grouping F1 | false alarms "
            "called fault | duplicate cases | evidence grounded | LLM calls / case | tokens / case | s / case |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    have, summary, bytype = {}, [], []
    for tag, title in TAGS:
        out, stem = latest(tag)
        if not out:
            continue
        extra, estem = latest(tag + "-full") if tag == "m2" else (None, None)
        if extra:
            out["modes"].update(extra["modes"])      # rules and full of the final code replace the first run's
            out["cases"] = extra["cases"]
            stem += f" + {estem}"
        have[tag] = out
        rg = out.get("regrouped_from") or (extra or {}).get("regrouped_from")
        note = (f" Groups recomputed with the current grouping tool on the answers of `{rg}` (tools/regroup.py; the "
                f"roots are the model's, unchanged).") if rg else ""
        L += [f"## {title}", "", f"Run `{stem}`, {len(out['cases'])} detected cases.{note}", "", head]
        for m in sorted(out["modes"], key=lambda m: MODE_ORDER.index(m) if m in MODE_ORDER else 9):
            sc = out["modes"][m]["score"]
            L.append(row(m, sc))
            r3 = lambda x: None if x is None else round(100 * x)        # whole percent, as printed
            summary.append(dict(network=NET[tag], mode=m, fault_top1_pct=r3(sc["fault_top1"]), fault_top3_pct=r3(sc["fault_top3"]),
                                detected=sc["detected_faults"], fault_instances=sc["n_fault_truth"],
                                benign_top1_pct=r3(sc["benign_top1"]), grouping_f1=sc["grouping"]["f1"],
                                false_alarms=sc["false_alarm_called_fault"], duplicate_cases=sc.get("duplicate_cases"),
                                llm_calls_per_case=sc["llm_calls_per_case"], tokens_per_case=sc["tokens_per_case"],
                                seconds_per_case=sc["seconds_per_case"], run=stem))
        L.append("")
    # per-type table for the wide network
    if "m3" in have:
        out = have["m3"]
        modes = [m for m in out["modes"]]
        if "m3-ablation" in have:
            for m, d in have["m3-ablation"]["modes"].items():
                out["modes"].setdefault(m, d)
                modes.append(m)
        types = sorted({r["incident"] for d in out["modes"].values() for r in d["score"]["rows"] if r["role"] == "root"})
        L += ["## net2 by incident type (top-1 / top-3 of detected instances)", "",
              "| incident | n | " + " | ".join(modes) + " |", "|---|---|" + "---|" * len(modes)]
        for t in types:
            cells = []
            for m in modes:
                xs = [r for r in out["modes"][m]["score"]["rows"] if r["incident"] == t and r["role"] == "root" and r["detected"]]
                cells.append(f"{sum(x['top1'] for x in xs)} / {sum(x['top3'] for x in xs)} of {len(xs)}" if xs else "–")
            n = len([r for r in out["modes"][modes[0]]["score"]["rows"] if r["incident"] == t and r["role"] == "root"])
            L.append(f"| {t} | {n} | " + " | ".join(cells) + " |")
            for m in modes:
                xs = [r for r in out["modes"][m]["score"]["rows"] if r["incident"] == t and r["role"] == "root" and r["detected"]]
                bytype.append(dict(incident=t, mode=m, instances=n, detected=len(xs), top1=sum(x["top1"] for x in xs),
                                   top3=sum(x["top3"] for x in xs)))
        L.append("")
    (ROOT / "docs" / "results.md").write_text("\n".join(L))
    for name, rows in (("summary.csv", summary), ("by_type.csv", bytype)):
        with open(RES / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print("docs/results.md:", ", ".join(have))


if __name__ == "__main__":
    main()
