"""oCUDU demo adapter: the demo's KPM snapshot (shim /kpm/snapshot, telemetry/catalogue.yaml counters) onto the ranRCA
dictionary, and a drop-in classify() for agentran_ocudu/incident_classifier.py.

The anchor (M5): every demo counter with the dictionary item it measures. Most are per-UE in the demo (one UE) where
the dictionary has a cell mean or distribution; the mapping says so. Items the demo does not measure stay "n/a" in
the snapshot view; the summary tells the model they are unknown rather than normal.

Use in the demo (replaces catalogue.classify() in IncidentClassifier.on_report; the persistence filter, raise /
clear lifecycle and NOC hand-off of the demo stay as they are):

    from ranrca.adapters import ocudu
    matches = ocudu.classify(snap, self.baseline())        # same shape as catalogue.classify()

classify() runs the rules mode (signature match, no LLM, ~10 ms) so it can run on every 1-s report; when it raises,
diagnose() runs the full harness once for the NOC incident.

Role in ranRCA: the oCUDU anchor of brief decision 7 (the one link to real counters) and the integration path of
decision 8. The demo repository is not modified (user decision 2026-12-20: stay standalone until the ranked-causes
rebuild is settled).
"""
from statistics import median

from .. import api

# demo counter id -> (dictionary item, path in the snapshot, how it relates)
ANCHOR = {
    "carrier_iot":        ("VS.UL.IoTMean", "prb.mean_iot_db", "same quantity; demo reports the rise over the learned clean floor"),
    "prb_iot_profile":    ("iot_narrowband_index", "prb.iot_db", "derived: max per-PRB IoT minus carrier median (cards: > 6 dB narrowband)"),
    "rtwp":               ("rtwp_rise", "prb.rtwp_dbm", "rise over the healthy RTWP (cards: > 3 dB)"),
    "noise_floor":        ("VS.UL.NoiseFloor", "prb.noise_floor_dbm_per_prb", "same quantity, per PRB"),
    "ul_sinr":            ("VS.UL.SinrMean", "ue.ul_sinr_db", "per UE in the demo, cell mean in the dictionary"),
    "ul_mcs":             ("ul_mcs_mean", "ue.ul_mcs", "per UE vs cell mean of CARR.PUSCHMCSDist"),
    "ul_bler":            ("ul_bler_initial", "ue.ul_bler_pct", "per UE, all transmissions vs initial-transmission BLER"),
    "ul_throughput":      ("ul_ue_thp", "ue.ul_brate_mbps", "Mbit/s per UE vs DRB.UEThpUl kbit/s (scaled)"),
    "ue_power_headroom":  ("low_phr_share", "ue.phr", "one UE: share is 100 % if its PHR index < 10 (power-limited), else 0"),
    "timing_advance":     ("far_ue_share", "ue.ta_ns", "one UE: share is 100 % beyond 2.6 us (about 400 m), else 0"),
    "dl_cqi":             ("dl_cqi_mean", "ue.dl_cqi", "per UE vs cell mean of CARR.WBCQIDist"),
    "dl_bler":            ("dl_bler_initial", "ue.dl_bler_pct", "per UE"),
    "late_ul_harqs":      ("du_late_harq", "cell.late_ul_harqs", "same counter family (DU HARQ timing)"),
    "ul_blocked_prbs":    ("ul_prb_blocked", "blocklist.ul", "PRBs blocked by the mitigation; no card signature uses it"),
}
NOT_MAPPED = ["interfered_prb_ranges", "interference_temporal", "pusch_prb_usage", "ul_prbs_used",
              "ue_on_interfered_prbs", "ul_prb_blocklist", "ul_buffer", "failed_uci_allocs", "sched_latency"]


def _get(snap, path):
    """Value at a dotted path of the demo snapshot; 'ue' takes the first UE, 'prb' the prb_interference block."""
    cur = snap
    for k in path.split("."):
        if k == "ue":
            ues = snap.get("ues") or snap.get("ue") or []
            cur = (ues[0] if isinstance(ues, list) and ues else ues) or {}
            continue
        if k == "prb":
            cur = snap.get("prb_interference") or {}
            continue
        cur = (cur or {}).get(k) if isinstance(cur, dict) else None
    return cur


def items_from_snapshot(snap, baseline):
    """Snapshot + the demo's healthy baseline (IncidentClassifier.baseline()) -> SnapshotView items."""
    b = baseline or {}
    it = {}
    iot = _get(snap, "prb.mean_iot_db")
    if iot is not None:
        it["VS.UL.IoTMean"] = (iot, 0.0)
    prof = _get(snap, "prb.iot_db")
    if prof:
        it["iot_narrowband_index"] = max(prof) - median(prof)
    rtwp = _get(snap, "prb.rtwp_dbm")
    if rtwp is not None and b.get("rtwp_dbm") is not None:
        it["rtwp_rise"] = rtwp - b["rtwp_dbm"]
    nf = _get(snap, "prb.noise_floor_dbm_per_prb")
    if nf is not None:
        it["VS.UL.NoiseFloor"] = (nf, b.get("noise_floor_dbm"))
    pairs = [("VS.UL.SinrMean", "ue.ul_sinr_db", "ul_sinr_db", 1), ("ul_mcs_mean", "ue.ul_mcs", "ul_mcs", 1),
             ("ul_bler_initial", "ue.ul_bler_pct", "ul_bler_pct", 1), ("ul_ue_thp", "ue.ul_brate_mbps", "ul_brate_mbps", 1000),
             ("dl_cqi_mean", "ue.dl_cqi", "dl_cqi", 1), ("dl_bler_initial", "ue.dl_bler_pct", "dl_bler_pct", 1)]
    for name, path, bkey, scale in pairs:
        v = _get(snap, path)
        if v is not None:
            bv = b.get(bkey)
            it[name] = (v * scale, bv * scale if bv is not None else None)
    phr = _get(snap, "ue.phr")
    if phr is not None:
        it["low_phr_share"] = 100.0 if phr < 10 else 0.0
    ta = _get(snap, "ue.ta_ns")
    if ta is not None:
        it["far_ue_share"] = 100.0 if ta > 2600 else 0.0
    harq = _get(snap, "cell.late_ul_harqs")
    if harq is not None:
        it["du_late_harq"] = (harq, b.get("late_ul_harqs", 0))
    return it


def diagnose(snap, baseline, alarms=(), changes=(), mode="full", cell="gNB-OCUDU-01/Cell-1"):
    """Full diagnosis of one demo snapshot (for the NOC incident once classify() has raised it)."""
    ctx = "oCUDU lab cell, 106 PRBs; per-UE values are from the single connected UE."
    return api.diagnose_snapshot(cell, items_from_snapshot(snap, baseline), alarms, changes, ctx, mode=mode)


def classify(snap, baseline, min_score=0.8):
    """Drop-in for the demo's catalogue.classify(): list of matches {type, problem_code, name, severity, evidence, ...}.
    A match is the best signature card if it scores at least min_score (no LLM)."""
    res = diagnose(snap, baseline, mode="rules")
    scores = {r["id"]: r["score"] for r in res["signature_scores"]}
    out = []
    for inc in res["shortlist"][:1]:
        if scores.get(inc, -9) < min_score:
            continue
        c = api.card(inc)
        out.append({"type": inc, "problem_code": inc, "name": c["meta"]["name"], "severity": "MAJOR",
                    "sop": api.sop(inc), "probable_causes": [c["meta"]["name"]],
                    "raise_after_s": 5, "clear_after_s": 10,
                    "evidence": {"signature_score": scores[inc], "shortlist": res["shortlist"][:5]}})
    return out
