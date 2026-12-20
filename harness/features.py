"""Baselines and item states.

Every data item a card names (KPI, counter, alarm, change event, telemetry series) can be put in one state for a case:
rise | drop | high | low | zero | normal | missing | present | absent | n/a. The shortlist tool compares these states with
the cards' signatures; the summary tool prints them with their numbers so that the LLM can cite them.

Baseline: for each ROP, the median of the same ROP-of-day on the previous days of the same day type (weekday or
weekend/holiday), up to 21 days back, and a robust spread (1.4826 x MAD) floored by the KPI's minimum meaningful change.

Role in ranRCA: the step from numbers to evidence. The detector uses the baselines to see what is abnormal; the
case view (harness/case.py) calls classify_numeric() for every item a card names; match() is what the shortlist, the
grouping tool and the explain step's data fit use to compare a card's signature with the case. The z threshold and
the HIGH / LOW absolute thresholds here therefore decide what counts as evidence everywhere.
"""
import numpy as np
import pandas as pd

from . import kpi as K
from .store import hour_class

Z_ANOM = 3.5          # robust z beyond which an item counts as changed
LOOKBACK_DAYS = 21

# Absolute readings that make an item "high" (or "low") regardless of baseline. From the KPI notes in kpis.yaml and the
# cards' fingerprints. Items not listed are "high" when they rise against their baseline.
HIGH = {"iot_narrowband_index": 6.0, "rx_branch_spread": 3.0, "iot_symbol_slope": 3.0, "VS.UL.IoTLoadCorr": 0.5,
        "dl_prb_util": 80.0, "ul_prb_util": 80.0, "cce_util": 85.0, "ul_bler_initial": 15.0, "dl_bler_initial": 15.0,
        "far_ue_share": 20.0, "low_phr_share": 40.0, "weak_rsrp_share": 25.0, "VS.RU.VswrBranch": 1.5,
        "rtwp_rise": 3.0, "fh_late_rate": 50.0, "paging_discard_rate": 2.0, "VS.UL.IoTGP": 3.0,
        "RRC.ConnMax": None, "PEE.MaxTemperature": 70.0, "mro_failure_mix": None, "ext.ducting_index": 2.0}
LOW = {"low_phr_share": 5.0, "iot_narrowband_index": 3.0, "VS.UL.SinrMean": 3.0, "MR.NRScSSSINR": 5.0}

# Card names that map onto a KPI the tools compute under another name.
ALIAS = {"MR.NRScSSSINR": "dl_sinr_mean", "rtwp_rise": "VS.UL.RTWP", "mro_failure_mix": "HO.IntraSys.TooLate",
         "RACH.PreambleACell": "rach_attempts", "OEU.CellOOSTimeTotal": "OEU.CellOOSTimeTotal"}

NODE_ITEMS = {  # card name -> (node type, pm_node column(s))
    "du_late_harq": ("GnbDu", ["VS.HARQ.LateUl", "VS.HARQ.LateDl", "VS.L1.SlotOverrun"]),
    "VS.L1.SlotOverrun": ("GnbDu", ["VS.L1.SlotOverrun"]),
    "VS.F1.LinkDownTime": ("GnbDu", ["VS.F1.LinkDownTime"]),
    "UECNTX.ConnEstabSucc": ("GnbCuCp", ["UECNTX.ConnEstabSucc"]),
    "VS.NG.LinkDownTime": ("GnbCuCp", ["VS.NG.LinkDownTime"]),
    "VS.XN.HoFallbackN2": ("GnbCuCp", ["VS.XN.HoFallbackN2"]),
    "VS.SCTP.Retransmissions": ("GnbCuCp", ["VS.SCTP.Retransmissions"]),
    "PAG.ReceivedNbrCnInitiated": ("GnbCuCp", ["PAG.ReceivedNbrCnInitiated"]),
    "GTP.InDataOctNgUgNB": ("GnbCuUp", ["GTP.InDataOctNgUgNB"]),
    "GTP.InDataPktPacketLossN3gNB": ("GnbCuUp", ["GTP.InDataPktPacketLossN3gNB"]),
    "DRB.PdcpF1DelayDl": ("GnbCuUp", ["DRB.PdcpF1DelayDl"]),
    "DRB.GTPUPathFailure": ("GnbCuUp", ["DRB.GTPUPathFailure"]),
    "DRB.PdcpPacketDropRateDl": ("GnbCuUp", ["DRB.PdcpPacketDropRateDl"]),
    "DRB.PacketLossRateUl.5QI1": ("GnbCuUp", ["DRB.PacketLossRateUl.5QI1"]),
    "vonr_drop_rate": ("GnbCuCp", ["QF.RelActNbr.5QI1"]),
}

ENUM_NORMAL = {"sync.state": {"locked"}, "pwr.generator_state": {"standby", "off", None}, "trn.link_state": {"up"},
               "env.hvac_state": {"cooling", "eco", "idle"}, "env.door_state": {"closed"}, "cmp.pod_phase": {"Running"}}
BOOL_NORMAL = {"obs.pm_file_received": 1.0, "obs.mgmt_link_up": 1.0, "cmp.node_ready": 1.0, "cmp.k8s_api_up": 1.0,
               "env.water_sensor": 0.0, "trn.link_state": None}


def baseline_frame(wide, holidays, lookback=LOOKBACK_DAYS):
    """wide: DataFrame ts x objects on the full ROP grid. Returns (median, spread) frames of the same shape: for every ROP,
    the same ROP-of-day on earlier days of the same day type.

    Days with fewer than 2 earlier days of history get NaN (no baseline yet: the first days of a network
    never open cases). Spread is 1.4826 x MAD, the robust equivalent of a standard deviation.
    """
    ts = wide.index
    rpd = int(pd.Timedelta("1D") / (ts[1] - ts[0]))
    nd = len(ts) // rpd
    a = wide.to_numpy(float)[: nd * rpd].reshape(nd, rpd, -1)
    dtype = (hour_class(ts[::rpd][:nd], holidays) // 100)
    med = np.full_like(a, np.nan)
    spr = np.full_like(a, np.nan)
    for d in range(nd):
        prev = [e for e in range(max(0, d - lookback), d) if dtype[e] == dtype[d]]
        if len(prev) < 2:  # weekend or holiday with little history: fall back to any day type
            prev = list(range(max(0, d - lookback), d))
        if len(prev) < 2:
            continue
        s = a[prev]
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                m = np.nanmedian(s, axis=0)
                mad = np.nanmedian(np.abs(s - m), axis=0) * 1.4826
        med[d], spr[d] = m, mad
    shape = (nd * rpd, a.shape[2])
    idx = ts[: nd * rpd]
    return (pd.DataFrame(med.reshape(shape), index=idx, columns=wide.columns),
            pd.DataFrame(spr.reshape(shape), index=idx, columns=wide.columns))


class Baselines:
    """Lazily computed baseline frames per KPI over all cells.

    One per network and run (eval, UI, api), shared by the detector and every case view, so each KPI's
    baseline is computed once (net2: a few seconds per KPI over all cells).
    """

    def __init__(self, store):
        self.s = store
        self.hol = store.manifest["config"].get("holidays", [])
        self._kpi = {}

    def wide(self, name):
        """One KPI as a ts x cell frame on the full ROP grid (missing ROPs as NaN)."""
        k = self.s.kpi
        return k.pivot(index="ts", columns="cell_id", values=name).reindex(self.s.ts_all)

    def kpi(self, name):
        """(values, median, spread) frames for one KPI over all cells, computed on first use and kept. The spread is
        floored at the KPI's minimum meaningful change (kpi.SPEC) so that a flat baseline does not turn noise into a
        large z.
        """
        if name not in self._kpi:
            w = self.wide(name)
            med, spr = baseline_frame(w, self.hol)
            floor = K.SPEC.get(name, ("", "both", 0.0, ".2f"))[2]
            spr = spr.clip(lower=floor)
            self._kpi[name] = (w, med, spr)
        return self._kpi[name]

    def series(self, s, floor=0.0):
        """Baseline for a single series (node PM, telemetry) on the full ROP grid."""
        w = s.reindex(self.s.ts_all).to_frame("v")
        med, spr = baseline_frame(w, self.hol)
        return w["v"], med["v"], spr["v"].clip(lower=floor)


def z_of(val, med, spr):
    """Robust z-score (value - median) / spread; inf / NaN where the spread is zero or missing."""
    with np.errstate(all="ignore"):
        return (val - med) / spr


def classify_numeric(vals, med, spr, name, rows_expected=None):
    """State of a numeric item over the case window, plus the numbers that justify it.
    vals, med, spr: Series over the window ROPs (NaN where no data).

    Order of the checks matters: zero first (a dead cell is not just a drop), then a sustained z beyond Z_ANOM
    (rise/drop, upgraded to high/low when the 90th/10th percentile passes the card threshold), then an absolute
    threshold on its own when the baseline was not already above it. rows_expected marks items whose PM rows should
    exist,
    so an empty window is "missing" (an outage), not "n/a" (not measured). Returns (state, info) with value, baseline
    and
    z quantiles; the summary prints these numbers and the grounding gate checks the model's quotes against them.
    """
    have = vals.notna()
    info = {"n": int(have.sum())}
    if rows_expected and info["n"] == 0:
        return "missing", info
    if info["n"] == 0:
        return "n/a", info
    v, m, sp = vals[have], med[have], spr[have]
    z = z_of(v, m, sp)
    z = z[np.isfinite(z)]
    cur = float(np.nanmedian(v))
    base = float(np.nanmedian(m)) if m.notna().any() else float("nan")
    info.update(value=cur, baseline=base)
    if len(z) == 0:
        return "n/a", info
    # a change must hold in at least a third of the window ROPs (intermittent faults) and at its 75th percentile
    zu, zd = float(np.nanquantile(z, 0.67)), float(np.nanquantile(z, 0.33))
    peak_up, peak_dn = float(np.nanquantile(v, 0.9)), float(np.nanquantile(v, 0.1))
    info.update(z_hi=round(zu, 1), z_lo=round(zd, 1), p90=peak_up, p10=peak_dn)
    hi_thr, lo_thr = HIGH.get(name), LOW.get(name)
    if abs(cur) < 1e-9 and np.isfinite(base) and base > 1e-6 and float(np.nanquantile(v.abs(), 0.67)) < 1e-6:
        return "zero", info
    if zu >= Z_ANOM:
        return ("high" if hi_thr is not None and peak_up >= hi_thr else "rise"), info
    if zd <= -Z_ANOM:
        return ("low" if lo_thr is not None and peak_dn <= lo_thr else "drop"), info
    if hi_thr is not None and peak_up >= hi_thr and not (np.isfinite(base) and base >= hi_thr):
        return "high", info
    if lo_thr is not None and cur <= lo_thr and not (np.isfinite(base) and base <= lo_thr):
        return "low", info
    return "normal", info


def match(expect, observed):
    """How well an observed state agrees with a signature expectation: +1 agree, 0 no information, -1 disagree.

    The weights are asymmetric on purpose: an absent alarm costs little against "present" (alarms get lost:
    see the M4 lossy runs), while an alarm that is present against "absent" costs a full point.
    """
    if observed in ("n/a", None):
        return 0.0
    up, down = {"rise", "high"}, {"drop", "low", "zero"}
    if expect in ("rise", "high"):
        return 1.0 if observed in up else (-1.0 if observed in down else -0.5)
    if expect in ("drop", "low"):
        return 1.0 if observed in down else (-1.0 if observed in up else -0.5)
    if expect == "zero":
        return 1.0 if observed in ("zero", "missing") else (0.3 if observed in ("drop", "low") else -0.5)
    if expect == "normal":
        return 0.3 if observed == "normal" else (-0.7 if observed in up | down else 0.0)
    if expect == "missing":
        return 1.0 if observed == "missing" else -0.5
    if expect == "present":
        return 1.0 if observed == "present" else -0.2   # alarms and logs can be missing
    if expect == "absent":
        return 0.3 if observed == "absent" else -1.0
    return 0.0
