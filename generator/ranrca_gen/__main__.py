"""python -m generator.ranrca_gen --out data/generated/net1 [--seed 7] [--days 28]

Role in ranRCA: makes the test networks (net1 slice, net2 wide, net3 quiet) that every score is measured on
(brief decision 6). The generator models mechanisms and confounders and never reads the knowledge cards, so the
cards are tested against physics it simulates on its own (decision 7). The harness reads its outputs through
harness/store.py; only eval/run_eval.py and the UI read truth.json.

Pipeline (run): topology -> latent state and demand -> energy saving -> incidents and confounders (scenario) ->
traffic redistribution -> PM counters -> FM, change log, telemetry -> truth and manifest.
"""
import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import counters, scenario, sim, telemetry, topology
from .config import WIDE, Config


def run(cfg, out):
    """Generate one network into out and return its manifest. The order of the steps matters: incidents are
    injected into the latent state before traffic is redistributed, so neighbours absorb a failed cell's users, and
    counters are drawn from the final state. Same seed and config -> bit-identical files (new draws use their own RNG
    streams; see scenario_m3).
    """
    t_start = time.time()
    rng = np.random.default_rng(cfg.seed)
    topo = topology.build(cfg, rng)
    st = sim.State(cfg, topo, rng)
    sim.baseline_demand(st)
    sim.energy_saving(st)
    scenario.schedule(st)
    sim.redistribute(st)
    gen = counters.Gen(st)
    gen.load()
    gen.cell_counters()
    gen.node_counters()
    out = Path(out)
    (out / "topology").mkdir(parents=True, exist_ok=True)
    cells = topo.cells.drop(columns=["rx_offset"]).copy()
    cells.to_parquet(out / "topology/cells.parquet")
    topo.sites.to_parquet(out / "topology/sites.parquet")
    topo.nodes.to_parquet(out / "topology/nodes.parquet")
    topo.links.to_parquet(out / "topology/links.parquet")
    topo.nbrs.to_parquet(out / "topology/neighbours.parquet")
    pc = gen.cell_table()
    pc.to_parquet(out / "pm_cell.parquet", index=False)
    pn = gen.node_table()
    pn.to_parquet(out / "pm_node.parquet", index=False)
    t0 = pd.Timestamp(cfg.start)
    m2ts = lambda m: t0 + pd.to_timedelta(m, unit="min")
    fm = pd.DataFrame(st.fm)
    fm["raised"] = m2ts(fm.raised_min).dt.floor("s")
    fm["cleared"] = m2ts(fm.cleared_min.astype(float)).dt.floor("s")
    fm = fm.drop(columns=["raised_min", "cleared_min", "note"]).sort_values("raised").reset_index(drop=True)
    fm.insert(0, "alarm_id", [f"A{i:06d}" for i in range(len(fm))])
    fm.to_parquet(out / "fm.parquet", index=False)
    ch = pd.DataFrame(st.changes)
    ch["ts"] = m2ts(ch.minute).dt.floor("s")
    ch = ch.drop(columns=["minute"]).sort_values("ts").reset_index(drop=True)
    ch.insert(0, "change_id", [f"CH{i:05d}" for i in range(len(ch))])
    ch[["change_id", "ts", "object_id", "change_type", "detail"]].to_parquet(out / "changes.parquet", index=False)
    tel = telemetry.build(st, gen)
    tel.to_parquet(out / "telemetry.parquet", index=False)
    truth = []
    for r in st.truth:
        r = dict(r)
        r["start"] = str(m2ts(r.pop("start_min")))
        r["end"] = str(m2ts(r.pop("end_min")))
        for mbr in r["members"]:
            if "start_min" in mbr:
                mbr["start"] = str(m2ts(mbr.pop("start_min")))
        truth.append(r)
    truth.sort(key=lambda r: r["start"])
    (out / "truth.json").write_text(json.dumps(truth, indent=1, default=str))
    pd.DataFrame([{k: (json.dumps(v, default=str) if isinstance(v, (dict, list)) else v) for k, v in r.items()} for r in truth]) \
        .to_parquet(out / "truth.parquet", index=False)
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        commit = None
    expected = counters.expected_columns()
    present = set(pc.columns) | set(pn.columns)
    manifest = dict(config=cfg.to_dict(), commit=commit, seconds=round(time.time() - t_start, 1),
                    rows=dict(pm_cell=len(pc), pm_node=len(pn), fm=len(fm), changes=len(ch), telemetry=len(tel)),
                    cells=topo.C, sites=len(topo.sites), counter_columns=len(present & expected),
                    missing_columns=sorted(expected - present), extra_columns=sorted(present - expected - {"ts", "cell_id", "node_id", "node_type"}),
                    alarms_missed_by_reliability=st.alarm_missed, incidents=len(truth))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def main():
    """Command line: preset slice (5 incident types), wide (21) or quiet (no faults), seed and days."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/generated/net1")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--preset", default="slice", choices=["slice", "wide", "quiet"],
                    help="slice: the M2 vertical slice (5 incident types); wide: M3, every simulated incident type; "
                         "quiet: no faults, only benign events and process confounders (false-alarm test)")
    a = ap.parse_args()
    cfg = Config(name=Path(a.out).name, seed=a.seed, days=a.days)
    if a.preset == "wide":
        cfg.incidents = dict(WIDE)
    elif a.preset == "quiet":
        cfg.incidents = {}
    m = run(cfg, a.out)
    print(json.dumps({k: v for k, v in m.items() if k != "config"}, indent=1))


if __name__ == "__main__":
    main()
