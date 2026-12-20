"""Huawei telecom alarm data (gcastle-hub/dataset, MIT): PCIC 2021 alarm sets and the NeurIPS 2023 CSL "espk" sets.

Alarm types and devices are anonymous integers, so these sets cannot test the cards. They test three other things:

1. `stats`: how a real alarm stream looks (volume per device per day, duration, flapping, storm sizes), next to the
   generator's FM for the same measures. This calibrates the generator's alarm noise (decision 7: external anchor).
2. `localise`: the espk `rca_prior.csv` gives labelled snapshots (set of alarmed devices -> root device) with a device
   topology. ranRCA's grouping rests on "the root explains its co-victims and comes first"; this scores simple
   topology and time-precedence rankers on real storms. ranRCA has no cross-device localiser yet (decision 2 defers it).
3. Later: learn an alarm-type causal graph (gCastle THP) on these sets, then on named FM, to propose cascade-map edges.

Usage:
  .venv/bin/python eval/external/huawei_alarm.py stats
  .venv/bin/python eval/external/huawei_alarm.py localise

Role in ranRCA: a real-data anchor for the generator's alarm noise and for the grouping idea (root comes first and
explains its co-victims). Findings are in docs/external_validation.md; nothing in the harness depends on it.
"""
import ast
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "external" / "huawei_alarm" / "dataset-master"
PCIC = {n: D / "alarm" / n / n for n in ["18V_55N_Wireless", "24V_439N_Microwave", "25V_474N_Microwave"]}
ESPK = {f"espk_{i}": D / "csl_espk" / f"dataset_{i}" for i in range(1, 7)}


def _alarms(path):
    """Read one set's alarm CSV as (type, device, start, end)."""
    f = path / "Alarm.csv" if (path / "Alarm.csv").exists() else path / "alarm.csv"
    a = pd.read_csv(f)
    a.columns = ["type", "device", "start", "end"]
    return a


def stream_stats(a, start, end, device, kind):
    """a: alarms with numeric seconds start/end and a device column."""
    days = max(1e-9, (a[start].max() - a[start].min()) / 86400)
    dur = (a[end] - a[start]).clip(lower=0)
    s = a.sort_values(start)[start].to_numpy()
    gaps = np.diff(s)
    # storms: alarms chained with gaps <= 300 s
    cut = np.r_[0, np.nonzero(gaps > 300)[0] + 1, len(s)]
    sizes = np.diff(cut)
    # repeats: same (type, device) raised again within 1 h of the previous clear
    rep = 0
    for _, g in a.sort_values(start).groupby([kind, device]):
        st, en = g[start].to_numpy(), g[end].to_numpy()
        rep += int(np.sum(st[1:] - en[:-1] <= 3600))
    return {"alarms": len(a), "devices": a[device].nunique(), "types": a[kind].nunique(), "days": round(days, 1),
            "per_device_day": round(len(a) / a[device].nunique() / days, 2),
            "duration_s_p10_p50_p90": [round(float(x)) for x in dur.quantile([.1, .5, .9])],
            "share_under_60s": round(float((dur < 60).mean()), 3),
            "repeat_within_1h": round(rep / len(a), 3),
            "storm_size_p50_p90_max": [int(np.percentile(sizes, 50)), int(np.percentile(sizes, 90)), int(sizes.max())],
            "share_in_storms_ge5": round(float(sizes[sizes >= 5].sum() / len(s)), 3)}


def stats():
    """stream_stats for every PCIC and espk set, and for ranRCA's net1 and net2 FM, for a side-by-side comparison."""
    out = {}
    for n, p in {**PCIC, **{k: v for k, v in ESPK.items()}}.items():
        out[n] = stream_stats(_alarms(p), "start", "end", "device", "type")
    for net in ["net1", "net2"]:
        f = pd.read_parquet(ROOT / "data" / "generated" / net / "fm.parquet")
        t0 = f["raised"].min()
        f = f.assign(start=(f["raised"] - t0).dt.total_seconds(),
                     end=(f["cleared"].fillna(f["raised"].max()) - t0).dt.total_seconds())
        out[f"ranRCA {net}"] = stream_stats(f, "start", "end", "object_id", "alarm")
    return out


def _precedence(a, topo, window=300):
    """For each device: share of (device, neighbour) alarm pairs within `window` s where the device's alarm came first."""
    n = topo.shape[0]
    first, second = np.zeros(n), np.zeros(n)
    a = a.sort_values("start")
    st, dev = a["start"].to_numpy(), a["device"].to_numpy()
    j0 = 0
    for i in range(len(st)):
        while st[i] - st[j0] > window:
            j0 += 1
        for j in range(j0, i):
            d1, d2 = dev[j], dev[i]
            if d1 != d2 and d1 < n and d2 < n and topo[d1, d2]:
                first[d1] += 1
                second[d2] += 1
    return first / np.maximum(1, first + second), first + second


def localise():
    """Score simple root-device rankers on the espk labelled snapshots: random, degree inside the snapshot, centre
    of the snapshot, most alarms, and 'comes first' (time precedence over topology neighbours). Top-1 / top-3 per set.
    """
    rep = {}
    rng = np.random.default_rng(0)
    for n, p in ESPK.items():
        if not (p / "rca_prior.csv").exists() or not (p / "topology.npy").exists():
            continue
        topo = np.load(p / "topology.npy", allow_pickle=False).astype(bool)
        a = _alarms(p)
        r = pd.read_csv(p / "rca_prior.csv")
        prec, npairs = _precedence(a, topo)
        vol = a["device"].value_counts().reindex(range(topo.shape[0]), fill_value=0).to_numpy()
        hits = {k: [0, 0] for k in ["random", "degree_in_snapshot", "centre_of_snapshot", "most_alarms",
                                    "comes_first"]}
        for snap_s, root in zip(r["simplified_snapshot"], r["simplified_root_cause"]):
            snap = [d for d in ast.literal_eval(snap_s) if d < topo.shape[0]]
            sub = topo[np.ix_(snap, snap)]
            deg = sub.sum(1)
            # centre: smallest eccentricity in the snapshot subgraph (BFS), unreachable counts as far
            ecc = []
            for i in range(len(snap)):
                dist = np.full(len(snap), 99)
                dist[i], frontier = 0, [i]
                while frontier:
                    nxt = []
                    for u in frontier:
                        for v in np.nonzero(sub[u])[0]:
                            if dist[v] == 99:
                                dist[v] = dist[u] + 1
                                nxt.append(v)
                    frontier = nxt
                ecc.append(dist.max())
            ranks = {"random": rng.permutation(len(snap)), "degree_in_snapshot": np.argsort(-deg, kind="stable"),
                     "centre_of_snapshot": np.argsort(ecc, kind="stable"),
                     "most_alarms": np.argsort(-vol[snap], kind="stable"),
                     "comes_first": np.argsort(-prec[snap], kind="stable")}
            for k, order in ranks.items():
                top = [snap[i] for i in order[:3]]
                hits[k][0] += int(top[0] == int(root))
                hits[k][1] += int(int(root) in top)
        m = len(r)
        rep[n] = {"snapshots": m, "mean_snapshot_size": round(float(np.mean([len(ast.literal_eval(s)) for s in r["simplified_snapshot"]])), 1),
                  **{k: {"top1": round(v[0] / m, 3), "top3": round(v[1] / m, 3)} for k, v in hits.items()}}
    return rep


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "stats"
    res = stats() if what == "stats" else localise()
    out = ROOT / "eval" / "results" / "external" / f"huawei-{what}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
