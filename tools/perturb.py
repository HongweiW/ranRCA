"""Derive a degraded copy of a generated network for robustness tests (M4). Truth stays the same: only the evidence the
operator would see gets worse.

    python tools/perturb.py data/generated/net2 data/generated/net2-lossy --alarm-drop 0.5 --alarm-delay 30 \
        --change-drop 0.5 --pm-drop 0.03

Perturbations
  --alarm-drop p      remove each alarm (fault or operator) with probability p (1.0: no FM at all)
  --alarm-delay m     delay each remaining alarm raise by U(0, m) minutes (late alarms)
  --change-drop p     remove each change-log entry with probability p (unlogged work)
  --pm-drop p         remove each cell PM row with probability p (collector loss, scattered)
  --tel-drop p        remove each telemetry row with probability p

Role in ranRCA: makes the M4 robustness networks (net2-noalarm, net2-lossy) from net2, so the same truth is scored
with worse evidence (docs/findings.md robustness table).
"""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd


def main():
    """Copy src to dst (without the KPI cache) and degrade FM, the change log, PM and telemetry as the flags say, with a
    fixed seed; the manifest records the perturbation.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--alarm-drop", type=float, default=0.0)
    ap.add_argument("--alarm-delay", type=float, default=0.0)
    ap.add_argument("--change-drop", type=float, default=0.0)
    ap.add_argument("--pm-drop", type=float, default=0.0)
    ap.add_argument("--tel-drop", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=99)
    a = ap.parse_args()
    src, dst = Path(a.src), Path(a.dst)
    rng = np.random.default_rng(a.seed)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("cache"))

    fm = pd.read_parquet(dst / "fm.parquet")
    keep = rng.random(len(fm)) >= a.alarm_drop
    fm = fm[keep].copy()
    if a.alarm_delay:
        d = pd.to_timedelta(rng.uniform(0, a.alarm_delay, len(fm)), unit="min")
        fm["raised"] = fm["raised"] + d
        fm["cleared"] = fm[["raised", "cleared"]].max(axis=1)
    fm.to_parquet(dst / "fm.parquet", index=False)

    ch = pd.read_parquet(dst / "changes.parquet")
    ch = ch[rng.random(len(ch)) >= a.change_drop]
    ch.to_parquet(dst / "changes.parquet", index=False)

    if a.pm_drop:
        pm = pd.read_parquet(dst / "pm_cell.parquet")
        pm[rng.random(len(pm)) >= a.pm_drop].to_parquet(dst / "pm_cell.parquet", index=False)
    if a.tel_drop:
        t = pd.read_parquet(dst / "telemetry.parquet")
        t[rng.random(len(t)) >= a.tel_drop].to_parquet(dst / "telemetry.parquet", index=False)

    man = json.loads((dst / "manifest.json").read_text())
    man["perturbation"] = {k: v for k, v in vars(a).items() if k not in ("src", "dst")} | {"source": str(src)}
    (dst / "manifest.json").write_text(json.dumps(man, indent=1))
    print(f"{dst}: alarms {int(keep.sum())}/{len(keep)}, changes {len(ch)}")


if __name__ == "__main__":
    main()
