"""Derived KPIs per cell and ROP, computed from the raw PM counters with the formulas in knowledge/dictionary/kpis.yaml.

Only the tools compute numbers; the cards say how to read them. Every KPI name here is a dictionary KPI name, except a
few helper series marked "helper" (kept short and obvious so that summaries stay readable).

Role in ranRCA: turns the ~300 raw PM counters per cell into the ~70 KPIs that the detector scans, the case view
reads and the cards name in their signatures. NetStore.kpi calls compute() and add_neighbour_share() once per network
and caches the result. SPEC tells every later step how to read a KPI (unit, bad direction, noise floor, format);
VOLUME_GATE / REL_GATE keep night-time small numbers from opening cases; DETECT is the short list the network-wide
detector scans.

Layout: ratio helpers -> compute() -> neighbour share -> SPEC and detector gates.
"""
import numpy as np
import pandas as pd

PRB_GROUPS = [f"VS.UL.IoTPrbGroup.G{i}" for i in range(10)]
BRANCHES = [f"VS.UL.RTWPBranch.Br{i}" for i in range(4)]
TX_BRANCHES = [f"VS.RU.TxPowerBranch.Br{i}" for i in range(4)]
VSWR_BRANCHES = [f"VS.RU.VswrBranch.Br{i}" for i in range(4)]
BINS = [f"Bin{i}" for i in range(6)]


def _div(a, b, scale=1.0):
    """a / b * scale element-wise, NaN where either side is missing or the denominator is not positive (no traffic).
    """
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    out = np.full(a.shape, np.nan)
    ok = np.isfinite(a) & np.isfinite(b) & (b > 0)
    out[ok] = a[ok] / b[ok] * scale
    return out


def _wmean(df, prefix, values=None):
    """Mean of a 6-bin distribution counter (CQI, MCS, SINR bins), each bin standing for the given value."""
    cols = [f"{prefix}.{b}" for b in BINS]
    m = df[cols].to_numpy(float)
    v = np.asarray(values if values is not None else np.arange(6), float)
    tot = m.sum(axis=1)
    return _div((m * v).sum(axis=1), tot)


def _share(df, prefix, idx):
    """Percent of a 6-bin distribution counter that falls in the bins idx (e.g. the two weakest RSRP bins)."""
    cols = [f"{prefix}.{b}" for b in BINS]
    m = df[cols].to_numpy(float)
    return _div(m[:, idx].sum(axis=1), m.sum(axis=1), 100)


def compute(pm, cells):
    """pm: raw pm_cell rows. cells: topology cells (for configured PRBs). Returns a DataFrame keyed by ts, cell_id.

    Every derived KPI is float32 to keep the cached table small (net2: 150 cells x 2,688 ROPs). Columns
    marked "helper" are not dictionary KPIs: the detector's volume gates and the summary's branch / PRB-group details
    use them.
    """
    g = pd.DataFrame({"ts": pm["ts"].to_numpy(), "cell_id": pm["cell_id"].to_numpy()})
    c = lambda n: pm[n].to_numpy(float)  # noqa: E731
    n_prb = pm["cell_id"].map(cells.set_index("cell_id")["n_prb"]).to_numpy(float)

    g["cell_availability"] = _div(c("OEU.CellInServiceTotal"), c("OEU.CellInServiceTotal") + c("OEU.CellOOSTimeTotal"), 100)
    g["OEU.CellOOSTimeTotal"] = c("OEU.CellOOSTimeTotal")
    g["oos_manual_s"] = c("OEU.CellUnavailableTime.manualIntervention")          # helper
    g["oos_auto_s"] = c("OEU.CellUnavailableTime.automaticIntervention")         # helper
    g["VS.ES.CellSleepTime"] = c("VS.ES.CellSleepTime")
    g["RRC.ConnMean"] = c("RRC.ConnMean")
    g["RRC.ConnMax"] = c("RRC.ConnMax")
    g["RRC.ConnEstabAtt"] = c("RRC.ConnEstabAtt")
    g["rrc_setup_sr"] = _div(c("RRC.ConnEstabSucc"), c("RRC.ConnEstabAtt"), 100)
    g["rrc_fail_count"] = c("RRC.ConnEstabAtt") - c("RRC.ConnEstabSucc")        # helper (volume gate)
    g["rrc_fail_noreply_share"] = _div(c("RRC.ConnEstabFailCause.NoReply"), c("RRC.ConnEstabFailCause"), 100)
    g["VS.AC.RrcRejOverload"] = c("VS.AC.RrcRejOverload")
    g["drb_retainability"] = _div(c("DRB.RelActNbr"), c("DRB.SessionTime") / 60.0)
    g["drop_rate"] = _div(c("DRB.RelActNbr"), c("DRB.EstabSucc"), 100)            # helper: abnormal releases per setup
    g["reestab_rate"] = _div(c("RRC.ReEstabAtt"), c("RRC.ConnEstabSucc"), 100)
    g["ho_prep_sr"] = _div(c("MM.HoPrepInterSucc"), c("MM.HoPrepInterReq"), 100)
    g["ho_exec_sr"] = _div(c("MM.HoExeInterSucc") + c("MM.HoExeIntraSucc"), c("MM.HoExeInterReq") + c("MM.HoExeIntraReq"), 100)
    g["ho_fail_count"] = (c("MM.HoExeInterReq") + c("MM.HoExeIntraReq") - c("MM.HoExeInterSucc")
                          - c("MM.HoExeIntraSucc"))                                 # helper (volume gate)
    g["ho_attempts"] = c("MM.HoExeInterReq") + c("MM.HoExeIntraReq")              # helper
    g["ho_incoming_reject_rate"] = _div(c("MM.HoResAlloInterFail"), c("MM.HoResAlloInterReq"), 100)
    g["MM.HoExeInterFail"] = c("MM.HoExeInterFail")
    g["HO.IntraSys.TooLate"] = c("HO.IntraSys.TooLate")
    g["HO.IntraSys.ToWrongCell"] = c("HO.IntraSys.ToWrongCell")
    g["dl_ue_thp"] = c("DRB.UEThpDl")
    g["ul_ue_thp"] = c("DRB.UEThpUl")
    g["DRB.PdcpSduVolumeDL"] = c("DRB.PdcpSduVolumeDL")
    g["dl_prb_util"] = _div(c("RRU.PrbUsedDl"), c("RRU.PrbAvailDl"), 100)
    g["ul_prb_util"] = _div(c("RRU.PrbUsedUl"), c("RRU.PrbAvailUl"), 100)
    g["ul_prb_availability"] = _div(c("RRU.PrbAvailUl"), n_prb, 100)
    g["cce_util"] = c("RRU.CceTot")
    g["dl_bler_initial"] = _div(c("TB.IntialErrNbrDl"), c("TB.TotNbrDlInitial"), 100)
    g["ul_bler_initial"] = _div(c("TB.ErrNbrUlInitial"), c("TB.TotNbrUlInit"), 100)
    g["ul_residual_bler"] = _div(c("TB.ResidualErrNbrUl"), c("TB.TotNbrUlInit"), 100)
    g["dl_cqi_mean"] = _wmean(pm, "CARR.WBCQIDist", [2, 5, 8, 10, 12, 14])
    g["ul_mcs_mean"] = _wmean(pm, "CARR.PUSCHMCSDist", [2, 7, 12, 17, 22, 26])
    g["dl_sinr_mean"] = _wmean(pm, "MR.NRScSSSINR", [-3, 3, 8, 13, 18, 24])       # helper (MR.NRScSSSINR bins, dB)
    g["low_phr_share"] = _share(pm, "L1M.PHR1", [0, 1])
    g["weak_rsrp_share"] = _share(pm, "L1M.SS-RSRP", [0, 1])
    g["far_ue_share"] = _share(pm, "VS.TA.Dist", [4, 5])
    g["L1M.TAAvg"] = c("L1M.TAAvg")
    g["rach_attempts"] = c("RACH.PreambleACell") + c("RACH.PreambleBCell")      # helper
    g["rach_msg3_ratio"] = _div(c("VS.RACH.Msg3Recv"), c("VS.RACH.Msg2Sent"), 100)
    g["rach_success"] = _div(c("VS.RACH.ContResSucc"), c("RACH.PreambleACell") + c("RACH.PreambleBCell"), 100)
    g["VS.UL.RTWP"] = c("VS.UL.RTWP")
    g["VS.UL.IoTMean"] = c("VS.UL.IoTMean")
    g["VS.UL.IoTMax"] = c("VS.UL.IoTMax")
    g["VS.UL.NoiseFloor"] = c("VS.UL.NoiseFloor")
    g["VS.UL.IoTGP"] = c("VS.UL.IoTGP")
    g["VS.UL.IoTLoadCorr"] = c("VS.UL.IoTLoadCorr")
    g["VS.UL.SinrMean"] = c("VS.UL.SinrMean")
    grp = pm[PRB_GROUPS].to_numpy(float)
    g["iot_narrowband_index"] = c("VS.UL.IoTMax") - np.nanmedian(grp, axis=1)
    g["iot_top_group"] = np.where(np.isfinite(grp).any(axis=1), np.nanargmax(np.nan_to_num(grp, nan=-99), axis=1), -1)  # helper
    g["iot_symbol_slope"] = c("VS.UL.IoTSymbol.Sym0") - c("VS.UL.IoTSymbol.Sym3")
    br = pm[BRANCHES].to_numpy(float)
    g["rx_branch_spread"] = np.nanmax(br, axis=1) - np.nanmin(br, axis=1)
    g["rx_top_branch"] = np.nanargmax(np.nan_to_num(br, nan=-999), axis=1)       # helper
    g["fh_late_rate"] = c("VS.FH.LateCPlanePkt") + c("VS.FH.LateUPlanePkt") + c("VS.FH.LostPkt")
    g["CARR.MeanTxPwr"] = c("CARR.MeanTxPwr")
    g["CARR.MaxTxPwr"] = c("CARR.MaxTxPwr")
    g["VS.RU.ActiveTrx"] = c("VS.RU.ActiveTrx")
    g["VS.RU.VswrBranch"] = np.nanmax(pm[VSWR_BRANCHES].to_numpy(float), axis=1)
    g["PEE.MaxTemperature"] = c("PEE.MaxTemperature")
    g["VS.ES.WakeupFail"] = c("VS.ES.WakeupFail")
    g["VS.HO.AttToUnknownPCI"] = c("VS.HO.AttToUnknownPCI")
    g["VS.RLF.T310Expiry"] = c("VS.RLF.T310Expiry")
    g["paging_discard_rate"] = _div(c("PAG.DiscardedNbr"), c("PAG.ReceivedNbr"), 100)
    g["ca_config_sr"] = _div(c("VS.CA.SCellConfigSucc"), c("VS.CA.SCellConfigAtt"), 100)
    g["beam_switch_sr"] = _div(c("MR.IntrCellSuccSSBSwitch"), c("MR.IntraCellSSBSwitchReq"), 100)
    g["VS.PDCCH.AllocFail"] = c("VS.PDCCH.AllocFail")
    g["RRU.PrbAvailUl"] = c("RRU.PrbAvailUl")
    g["VS.SLICE.PrbQuotaHitTime"] = c("VS.SLICE.PrbQuotaHitTime")
    g["UECNTX.RelReq.RadioConnectionWithUeLost"] = c("UECNTX.RelReq.RadioConnectionWithUeLost")
    for col in g.columns[2:]:
        g[col] = g[col].astype(np.float32)
    return g


def add_neighbour_share(kpi, nbrs):
    """traffic_share_vs_neighbours = RRC.ConnMean(cell) / sum over cell + first-tier neighbours.

    It is the item that shows traffic moving: a sleeping or failed cell loses
    share, its neighbours gain it (detector displacement rule, outage and sleeping-cell signatures). Undefined (NaN)
    when
    a neighbour did not report, so a neighbour's PM gap does not look like a share change.
    """
    conn = kpi.pivot(index="ts", columns="cell_id", values="RRC.ConnMean")
    tot = conn.copy()
    for cell, grp in nbrs.groupby("cell_id"):
        cols = [n for n in grp.nbr_id if n in conn.columns]
        if cell in conn.columns:
            tot[cell] = conn[[cell] + cols].sum(axis=1, min_count=1 + len(cols))  # undefined if a neighbour is missing
    share = (conn / tot).stack(future_stack=True).rename("traffic_share_vs_neighbours").reset_index()
    out = kpi.merge(share, on=["ts", "cell_id"], how="left")
    out["traffic_share_vs_neighbours"] = out["traffic_share_vs_neighbours"].astype(np.float32)
    return out


# How each KPI reads: unit, which direction is bad, the minimum change that matters (absolute floor for the robust
# spread, so that a flat baseline does not turn noise into a 20-sigma event), and a display format.
SPEC = {
    # name: (unit, bad direction: up|down|both, min spread, fmt)
    "cell_availability": ("%", "down", 1.0, ".1f"),
    "RRC.ConnMean": ("UEs", "both", 2.0, ".1f"),
    "RRC.ConnMax": ("UEs", "both", 3.0, ".0f"),
    "RRC.ConnEstabAtt": ("count", "both", 20.0, ".0f"),
    "traffic_share_vs_neighbours": ("ratio", "both", 0.03, ".2f"),
    "rrc_setup_sr": ("%", "down", 0.5, ".1f"),
    "rrc_fail_noreply_share": ("%", "up", 10.0, ".0f"),
    "VS.AC.RrcRejOverload": ("count", "up", 2.0, ".0f"),
    "drop_rate": ("%", "up", 0.3, ".2f"),
    "drb_retainability": ("drops/min", "up", 0.005, ".3f"),
    "reestab_rate": ("%", "up", 0.5, ".2f"),
    "ho_prep_sr": ("%", "down", 1.0, ".1f"),
    "ho_exec_sr": ("%", "down", 1.5, ".1f"),
    "ho_incoming_reject_rate": ("%", "up", 1.0, ".1f"),
    "MM.HoExeInterFail": ("count", "up", 3.0, ".0f"),
    "HO.IntraSys.TooLate": ("count", "up", 2.0, ".0f"),
    "HO.IntraSys.ToWrongCell": ("count", "up", 2.0, ".0f"),
    "dl_ue_thp": ("kbit/s", "down", 15000.0, ".0f"),
    "ul_ue_thp": ("kbit/s", "down", 3000.0, ".0f"),
    "DRB.PdcpSduVolumeDL": ("kbit", "both", 1.0, ".0f"),
    "dl_prb_util": ("%", "up", 4.0, ".0f"),
    "ul_prb_util": ("%", "up", 4.0, ".0f"),
    "ul_prb_availability": ("%", "down", 1.0, ".0f"),
    "cce_util": ("%", "up", 5.0, ".0f"),
    "dl_bler_initial": ("%", "up", 1.0, ".1f"),
    "ul_bler_initial": ("%", "up", 1.0, ".1f"),
    "ul_residual_bler": ("%", "up", 0.3, ".2f"),
    "dl_cqi_mean": ("index", "down", 0.4, ".1f"),
    "ul_mcs_mean": ("index", "down", 1.0, ".1f"),
    "dl_sinr_mean": ("dB", "down", 1.0, ".1f"),
    "low_phr_share": ("%", "up", 3.0, ".0f"),
    "weak_rsrp_share": ("%", "up", 3.0, ".0f"),
    "far_ue_share": ("%", "up", 3.0, ".0f"),
    "L1M.TAAvg": ("index", "up", 1.0, ".1f"),
    "rach_attempts": ("count", "both", 30.0, ".0f"),
    "rach_msg3_ratio": ("%", "down", 3.0, ".0f"),
    "rach_success": ("%", "down", 3.0, ".0f"),
    "VS.UL.RTWP": ("dBm", "up", 1.0, ".1f"),
    "VS.UL.IoTMean": ("dB", "up", 1.0, ".1f"),
    "VS.UL.IoTMax": ("dB", "up", 1.5, ".1f"),
    "VS.UL.NoiseFloor": ("dB", "up", 1.0, ".1f"),
    "VS.UL.IoTGP": ("dB", "up", 1.0, ".1f"),
    "VS.UL.IoTLoadCorr": ("corr", "up", 0.15, ".2f"),
    "VS.UL.SinrMean": ("dB", "down", 1.5, ".1f"),
    "iot_narrowband_index": ("dB", "up", 1.5, ".1f"),
    "iot_symbol_slope": ("dB", "up", 1.0, ".1f"),
    "rx_branch_spread": ("dB", "up", 1.0, ".1f"),
    "fh_late_rate": ("count", "up", 5.0, ".0f"),
    "CARR.MeanTxPwr": ("dBm", "down", 1.0, ".1f"),
    "CARR.MaxTxPwr": ("dBm", "down", 0.5, ".1f"),
    "VS.RU.ActiveTrx": ("count", "down", 0.5, ".0f"),
    "VS.RU.VswrBranch": ("ratio", "up", 0.1, ".2f"),
    "PEE.MaxTemperature": ("degC", "up", 3.0, ".0f"),
    "VS.ES.CellSleepTime": ("s", "up", 60.0, ".0f"),
    "VS.ES.WakeupFail": ("count", "up", 0.5, ".0f"),
    "VS.HO.AttToUnknownPCI": ("count", "up", 2.0, ".0f"),
    "VS.RLF.T310Expiry": ("count", "up", 3.0, ".0f"),
    "paging_discard_rate": ("%", "up", 0.5, ".1f"),
    "ca_config_sr": ("%", "down", 2.0, ".1f"),
    "beam_switch_sr": ("%", "down", 2.0, ".1f"),
    "VS.PDCCH.AllocFail": ("count", "up", 5.0, ".0f"),
    "RRU.PrbAvailUl": ("PRB", "down", 2.0, ".0f"),
    "VS.SLICE.PrbQuotaHitTime": ("s", "up", 30.0, ".0f"),
    "UECNTX.RelReq.RadioConnectionWithUeLost": ("count", "up", 3.0, ".0f"),
    "OEU.CellOOSTimeTotal": ("s", "up", 30.0, ".0f"),
}

# Gates for the detector so that small-number noise at night does not open cases:
# name -> (volume column, minimum volume) and minimum relative change against the baseline median.
VOLUME_GATE = {"rrc_setup_sr": ("rrc_fail_count", 8), "ho_exec_sr": ("ho_fail_count", 8),
               "rach_success": ("rach_attempts", 100), "drop_rate": ("RRC.ConnMean", 5)}
REL_GATE = {"RRC.ConnMean": 0.5, "traffic_share_vs_neighbours": 0.4, "dl_prb_util": 0.5, "dl_ue_thp": 0.35}

# KPIs the network-wide detector scans (health indicators); the rest are read only when a case is analysed.
DETECT = ["cell_availability", "RRC.ConnMean", "rrc_setup_sr", "drop_rate", "ho_exec_sr", "ul_bler_initial",
          "VS.UL.IoTMean", "dl_prb_util", "dl_ue_thp", "dl_cqi_mean", "fh_late_rate", "traffic_share_vs_neighbours",
          "rach_success"]
