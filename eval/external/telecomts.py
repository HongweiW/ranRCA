"""TelecomTS adapter and runner.

Data: HF AliMaatouk/TelecomTS (MIT), downloaded to data/external/telecomts (raw/ metrics and the anomalous
processed/chunked.jsonl files). One case = one anomalous 128-sample chunk; the evidence window is the labelled
anomaly span inside it. Reference = windows of the same length from normal data of the same scenario:
synthetic zone X / app Y -> normal/stationary/Zone_X/no_congestion/Y; jammer -> the jammer trace where Jamming == 0.

Usage:
  .venv/bin/python eval/external/telecomts.py --per-label 20 --modes signature,bare,cards --jobs 4

Role in ranRCA: the external test that reaches the cards: TelecomTS anomalies are mapped to ranRCA item states and
ranked by the signature, bare-model and cards rankers in common.py (docs/external_validation.md).
"""
import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, ExtCase, mapping, robust_state, run, stratified  # noqa: E402

DATA = ROOT / "data" / "external" / "telecomts"

# TelecomTS KPI -> (ranRCA item, sign). sign -1: the ranRCA item moves opposite to the KPI.
# TX_Bytes is the downlink (gNB transmit; ~35 Mbps during file download), RX_Bytes the uplink.
ITEMS = {"RSRP": ("weak_rsrp_share", -1), "DL_BLER": ("dl_bler_initial", 1), "UL_BLER": ("ul_bler_initial", 1),
         "DL_MCS": ("dl_cqi_mean", 1), "UL_MCS": ("ul_mcs_mean", 1), "UL_SNR": ("VS.UL.SinrMean", 1),
         "TX_Bytes": ("dl_ue_thp", 1), "RX_Bytes": ("ul_ue_thp", 1),
         "PRB_Utilization_DL": ("dl_prb_util", 1), "PRB_Utilization_UL": ("ul_prb_util", 1)}
SHOWN = list(ITEMS) + ["UL_NPRB", "PRBs_DL_Current", "PRBs_UL_Current", "Estimated_UL_Buffer",
                       "UL_NumberOfPackets", "DL_NumberOfPackets"]
FLIP = {"rise": "drop", "drop": "rise"}
MIN_LEN = 5


@lru_cache(None)
def reference(kind, zone, app):
    """Normal-traffic rows of the same scenario (the jammer trace without jamming, or the matching normal zone and
    application).
    """
    if kind == "jammer":
        d = pd.read_csv(DATA / "anomalous" / "jammer" / app / "raw" / "metrics.csv")
        d = d[d["Jamming"] == 0]
    else:
        d = pd.read_csv(DATA / "normal" / "stationary" / f"Zone_{zone}" / "no_congestion" / app / "raw" / "metrics.csv")
    return d[SHOWN].apply(pd.to_numeric, errors="coerce").to_numpy(float)


@lru_cache(None)
def ref_windows(kind, zone, app, length, n=400, seed=3):
    """Means of n random contiguous windows of the given length (rows are contiguous in time within a trace)."""
    a = reference(kind, zone, app)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(a) - length, n)
    return np.stack([np.nanmean(a[s:s + length], axis=0) for s in starts])


def load_cases():
    """One ExtCase per anomalous chunk: the labelled span (widened to at least 5 samples) is compared with
    same-length normal windows to give each KPI a state, mapped to ranRCA items, with an evidence table and a setting
    paragraph saying what the testbed cannot measure.
    """
    m = mapping("telecomts")["labels"]
    cases = []
    for f in sorted((DATA / "anomalous").rglob("chunked.jsonl")):
        parts = f.relative_to(DATA / "anomalous").parts
        kind = parts[0]
        zone = "A" if kind == "jammer" else parts[1].split("_")[1]
        app = parts[-3]
        for i, line in enumerate(f.open()):
            s = json.loads(line)
            an = s["anomalies"]
            if not an.get("exists"):
                continue
            lo, hi = an["anomaly_duration"]["start"], an["anomaly_duration"]["end"]
            if hi - lo + 1 < MIN_LEN:  # widen very short spans so that the mean means something
                hi = min(127, lo + MIN_LEN - 1)
                lo = max(0, hi - MIN_LEN + 1)
            length = hi - lo + 1
            refw = ref_windows(kind, zone, app, length)
            states, rows = {}, []
            for j, k in enumerate(SHOWN):
                v = np.asarray(s["KPIs"][k][lo:hi + 1], float)
                val = float(np.nanmean(v))
                st, info = robust_state(val, refw[:, j], floor=1e-6)
                third = max(1, length // 3)
                trend = float(np.nanmean(v[-third:]) - np.nanmean(v[:third]))
                rows.append(f"{k} | {ITEMS[k][0] if k in ITEMS else '-'} | {info.get('baseline', 'n/a')} | "
                            f"{round(val, 3)} | {info.get('z', 'n/a')} | {st} | {round(trend, 3)}")
                if k in ITEMS:
                    name, sign = ITEMS[k]
                    states[name] = (FLIP.get(st, st) if sign < 0 else st, info)
            table = ("KPI | ranRCA equivalent | normal median | window mean | robust z | state | change from first to "
                     "last third of the window\n" + "\n".join(rows))
            ctx = (f"One UE on a 5G testbed cell, static in zone {zone}, application {app}. Samples every 100 ms; the "
                   f"evidence window is {length} samples ({length / 10:.1f} s). 'normal median' is the median of "
                   f"same-length windows from normal traffic of the same zone and application. Only UE link and cell "
                   f"scheduling metrics exist: no alarms, no per-PRB or per-branch interference counters, no neighbour "
                   f"or handover counters, no change log.")
            t = an["type"]
            cases.append(ExtCase(f"{'/'.join(parts[:-2])}#{i}", t, m.get(t, {}).get("accept", []), states, table, ctx,
                                 {"kind": kind, "zone": zone, "app": app, "span": [lo, hi]}))
    return cases


def main():
    """Command line: stratified sample per label, the rankers to run, parallel jobs; saves the JSON under
    eval/results/external.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-label", type=int, default=20)
    ap.add_argument("--modes", default="signature,bare,cards")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    cases = stratified(load_cases(), a.per_label)
    modes = a.modes.split(",")
    out = ROOT / "eval" / "results" / "external" / f"telecomts-{pd.Timestamp.now():%Y%m%d-%H%M%S}{a.tag}.json"
    rep = run(cases, modes, a.jobs, out)
    print(json.dumps(rep, indent=1))
    print("saved", out)


if __name__ == "__main__":
    main()
