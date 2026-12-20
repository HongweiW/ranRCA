"""Sanity report for a generated dataset: is the baseline plausible, and is each injected incident visible?

python -m generator.ranrca_gen.check data/generated/net1

Role in ranRCA: a quick look before any evaluation that the generated data is plausible and every injected fault shows
in the data (eval/generator_sanity_net1.md, net2.md). It reads raw counters, not the harness.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def kpis(pc):
    """A few sanity KPIs computed straight from raw pm_cell (independent of harness/kpi.py)."""
    k = pd.DataFrame({"ts": pc.ts, "cell_id": pc.cell_id})
    d = lambda a, b: np.where(b > 0, a / b, np.nan)
    k["rrc_sr"] = 100 * d(pc["RRC.ConnEstabSucc"], pc["RRC.ConnEstabAtt"])
    k["ho_sr"] = 100 * d(pc["MM.HoExeInterSucc"], pc["MM.HoExeInterReq"])
    k["drop"] = 100 * d(pc["UECNTX.RelReq.RadioConnectionWithUeLost"], pc["RRC.ConnEstabSucc"] + pc["RRC.ResumeSucc"])
    k["prb_dl"] = pc["RRU.PrbDl"]
    k["iot"] = pc["VS.UL.IoTMean"]
    k["iot_spread"] = pc[[f"VS.UL.IoTPrbGroup.G{g}" for g in range(10)]].max(1) - pc[[f"VS.UL.IoTPrbGroup.G{g}" for g in range(10)]].median(1)
    k["br_imb"] = (pc["VS.UL.RTWPBranch.Br0"] - pc["VS.UL.RTWPBranch.Br1"]).abs()
    k["ul_bler"] = 100 * d(pc["TB.ErrNbrUlInitial"], pc["TB.TotNbrUlInit"])
    k["thp_dl"] = pc["DRB.UEThpDl"]
    k["conn"] = pc["RRC.ConnMean"]
    k["oos"] = pc["OEU.CellOOSTimeTotal"]
    k["ta_far"] = 100 * d(pc["VS.TA.Dist.Bin5"], pc[[f"VS.TA.Dist.Bin{i}" for i in range(6)]].sum(1))
    return k


def main(path):
    """Print the Markdown report: baseline percentiles in the quiet week, then per truth instance its signal against the
    same cells a week before, and the alarms it raised.
    """
    p = Path(path)
    pc = pd.read_parquet(p / "pm_cell.parquet")
    fm = pd.read_parquet(p / "fm.parquet")
    truth = json.loads((p / "truth.json").read_text())
    man = json.loads((p / "manifest.json").read_text())
    cells = pd.read_parquet(p / "topology/cells.parquet")
    k = kpis(pc)
    k["hour"] = k.ts.dt.hour
    print(f"# Sanity report: {p.name}\n")
    print(f"rows {man['rows']}, counter columns {man['counter_columns']}, missing {man['missing_columns']}\n")
    # baseline: first quiet week, busy hours
    q = k[(k.ts < k.ts.min() + pd.Timedelta(days=7))]
    bh = q[q.hour.isin([10, 11, 19, 20])]
    print("## Baseline (quiet week)\n")
    print("| KPI | p5 | median | p95 | busy-hour median |\n|---|---|---|---|---|")
    for c in ["rrc_sr", "ho_sr", "drop", "prb_dl", "iot", "iot_spread", "br_imb", "ul_bler", "thp_dl", "conn", "ta_far"]:
        print(f"| {c} | {q[c].quantile(.05):.2f} | {q[c].median():.2f} | {q[c].quantile(.95):.2f} | {bh[c].median():.2f} |")
    print(f"\nnoise alarms in quiet week: {(fm.raised < k.ts.min() + pd.Timedelta(days=7)).sum()}")
    print("\n## Injected incidents\n")
    print("| iid | type | object | window | signal in vs. same cell before | alarms |\n|---|---|---|---|---|---|")
    site_cells = cells.groupby("site_id").cell_id.apply(list).to_dict()
    for r in truth:
        a, b = pd.Timestamp(r["start"]), pd.Timestamp(r["end"])
        obj = r["object_id"]
        if r["object_type"] == "NRCellDU":
            cl = [obj]
        elif r["object_type"] == "Site":
            cl = site_cells[obj]
        else:
            cl = []
        sig = ""
        if cl:
            w = k[k.cell_id.isin(cl)]
            ins = w[(w.ts >= a) & (w.ts < b)]
            ref = w[(w.ts >= a - pd.Timedelta(days=7)) & (w.ts < a - pd.Timedelta(hours=6))]
            if r["incident"] in ("RAN-003", "RAN-016"):
                p9 = lambda s: s.quantile(.9)
                sig = (f"p90 IoT {p9(ref.iot):.1f}->{p9(ins.iot):.1f} dB, spread {p9(ref.iot_spread):.1f}->{p9(ins.iot_spread):.1f}, "
                       f"br_imb {p9(ref.br_imb):.1f}->{p9(ins.br_imb):.1f}, UL BLER {p9(ref.ul_bler):.0f}->{p9(ins.ul_bler):.0f}%")
            elif r["incident"] == "RNX-001":
                sig = f"conn {ref.conn.median():.1f}->{ins.conn.median():.1f}, RRC SR {ref.rrc_sr.median():.1f}->{ins.rrc_sr.median():.1f}, oos {ins.oos.sum():.0f}s"
                nb = r["object_id"]
            elif r["incident"] == "PWR-001":
                exp = len(w[(w.ts >= a) & (w.ts < b)]) / max(len(cl), 1)
                sig = (f"rows/cell {exp:.0f} of {(b - a) / pd.Timedelta(minutes=15):.0f}, oos {ins.oos.sum() / 60:.0f} min, "
                       f"gen={r['notes']['generator']}, shed={'y' if r['notes']['shed_at_min'] else 'n'}, off={'y' if r['notes']['site_off_at_min'] else 'n'}")
            elif r["incident"] == "RNX-029":
                sig = f"rows/cell {len(ins) / len(cl):.0f} of {(b - a) / pd.Timedelta(minutes=15):.0f}, variant={r['notes']['variant']}"
            elif r["incident"] == "RNX-025":
                sig = f"conn {ref.conn.median():.0f}->{ins.conn.median():.0f}, PRB {ref.prb_dl.median():.0f}->{ins.prb_dl.median():.0f}%, thp {ref.thp_dl.median():.0f}->{ins.thp_dl.median():.0f}"
            elif r["incident"] == "SVC-004":
                sig = f"oos {ins.oos.sum() / 60:.0f} min, action={r['notes']['action']}"
        al = fm[(fm.raised >= a - pd.Timedelta(hours=1)) & (fm.raised < b + pd.Timedelta(hours=1))
                & (fm.object_id.isin(cl + [obj] + [c.replace("-n78", "").replace("-n28", "") for c in cl]) | fm.object_id.str.startswith(obj + "-"))]
        print(f"| {r['iid']} | {r['incident']} | {obj} | {a:%m-%d %H:%M}..{b:%m-%d %H:%M} | {sig} | {', '.join(sorted(set(al.alarm)))} |")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/generated/net1")
