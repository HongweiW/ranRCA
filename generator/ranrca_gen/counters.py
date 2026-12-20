"""Derive every PM counter of the dictionary from the latent state.

The same formulas apply with or without a fault: a fault only changes the latent state. Base totals are written next
to their sub-counters (sum for counts and PRBs, weighted mean for throughputs and delays); DIST counters have bins only.

Role in ranRCA: produces pm_cell.parquet and pm_node.parquet, the bulk of what the harness sees (about 300
counter columns per cell, named as in TS 28.552 or the dictionary's VS.* counters). Because faults act only on the
latent state, a fault shows through the same counter formulas as normal traffic does, as it would in a real network.

Layout: helpers (Poisson / binomial draws, distribution bins, splits) -> load() (radio and load model) ->
cell_counters() (availability, access, RRC, HO, drops, QoS, volumes, control channels, link adaptation, beams, UL
interference, RU, delays and paging) -> node_counters() (DU, CU-CP, CU-UP) -> tables.
"""
import numpy as np
import pandas as pd

from . import dictionary as dic

ROP_S = 900.0


def ncdf(x):
    """Standard normal CDF, vectorised (for the distribution-bin counters)."""
    # Abramowitz-Stegun 7.1.26 erf approximation, vectorised
    z = np.abs(x) / np.sqrt(2)
    t = 1 / (1 + 0.3275911 * z)
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-z * z)
    return 0.5 * (1 + np.sign(x) * y)


def dc_voltage(mode, soc):
    """DC bus voltage by power mode: 54 V on mains, 54.6 V recharging, falling with battery charge on battery, 0 when
    off.
    """
    v = np.full(soc.shape, 54.0, np.float32)
    v[mode == "recharge"] = 54.6
    bat = mode == "battery"
    v[bat] = np.where(soc[bat] > 0.1, 48.0 + 4.0 * soc[bat], 44.0 + 40 * soc[bat])
    v[mode == "off"] = 0.0
    return v


class Gen:
    """Counter generator over one State; collects cell columns and node columns, then writes them as tables (rows only
    where PM was delivered).
    """
    def __init__(self, st):
        """Bind the latent state and topology; columns are filled by load(), cell_counters() and node_counters() in that
        order.
        """
        self.st, self.rng = st, st.rng
        self.topo, self.cells = st.topo, st.topo.cells
        self.T, self.C = st.T, st.C
        self.cols = {}       # cell-level columns
        self.node_cols = {}  # node-level columns: name -> {node_id: array[T]}

    # ------------------------------------------------------------------ helpers
    def pois(self, lam):
        """Poisson counts (negative or NaN rates count as 0)."""
        return self.rng.poisson(np.maximum(np.nan_to_num(lam), 0)).astype(np.float32)

    def binom(self, n, p):
        """Binomial counts (successes out of n attempts with probability p, clipped to [0, 1])."""
        return self.rng.binomial(np.maximum(n, 0).astype(np.int64), np.clip(np.nan_to_num(p), 0, 1)).astype(np.float32)

    def noise(self, x, rel):
        """Multiply by lognormal noise of relative spread rel (gauges such as delays and throughput)."""
        return (x * self.rng.lognormal(0, rel, x.shape)).astype(np.float32)

    def put(self, name, arr):
        """Store one cell counter column [T, C]."""
        self.cols[name] = np.asarray(arr, np.float32)

    def put_bins(self, name, mean, sd, edges, n):
        """DIST counter: counts per bin around a normal latent distribution."""
        mean = np.asarray(mean, np.float32)
        cdf = [np.zeros_like(mean)] + [ncdf((e - mean) / sd) for e in edges] + [np.ones_like(mean)]
        for k, suffix in enumerate(dic.sub_names(name)[0]):
            self.put(f"{name}.{suffix}", self.pois(n * (cdf[k + 1] - cdf[k])))

    def put_split(self, name, total, shares, dims=None):
        """Split a count over sub-counter suffixes (shares sum to 1); also write the base total."""
        sub = dims or dic.sub_names(name)
        keys = [".".join(x) for x in _product(sub)]
        acc = np.zeros_like(total)
        for k in keys:
            v = self.binom(total, shares.get(k, 0.0)) if not isinstance(shares.get(k, 0.0), np.ndarray) else self.binom(total, shares[k])
            self.put(f"{name}.{k}", v)
            acc += v
        self.put(name, acc)

    # ------------------------------------------------------------------ radio and load
    def load(self):
        """The radio and load model that every counter uses: served users (after redistribution), DL SINR (fault
        offsets, neighbour load, displaced users), DL capacity and utilisation, then the load-dependent fault hooks
        (PIM),
        then UL noise rise from own load plus external interference per PRB group and on the first symbols, UL SINR,
        capacity and utilisation, and availability.
        """
        st, c = self.st, self.cells
        tdd = (c.duplex == "TDD").to_numpy()
        self.n_prb = c.n_prb.to_numpy().astype(np.float32)
        prb_mhz = np.where(c.scs_khz == 30, 0.36, 0.18)
        mimo = c.mimo.to_numpy().astype(bool)
        n78 = (c.band == "n78").to_numpy()
        self.mimo, self.n78 = mimo, n78
        dl_frac, ul_frac = np.where(tdd, 0.74, 1.0), np.where(tdd, 0.23, 1.0)
        lay_dl = np.where(mimo, 3.2, np.where(n78, 2.2, 1.6))
        lay_ul = np.where(mimo, 1.6, np.where(n78, 1.2, 1.0))
        U = st.served.astype(np.float32)
        self.U = U
        a = st.absorbed_frac
        se = lambda s: np.clip(0.75 * np.log2(1 + 10 ** (s / 10)), 0.1, 7.0)
        r_dl = np.where(n78, 2.4, 0.9)
        self.dl_dem = U * r_dl
        self.ul_dem = U * r_dl * 0.12 * st.ul_mult
        sinr = c.sinr_base_db.to_numpy() + st.dl_sinr_off - 6 * a - 0.8 * st.tx_drop_db
        sinr = sinr + self.rng.normal(0, 0.4, sinr.shape)
        cap = self.n_prb * prb_mhz * dl_frac * lay_dl * se(sinr)
        u0 = np.clip(self.dl_dem / cap, 0, 1)
        Wn = self.topo.W / np.maximum(self.topo.W.sum(1, keepdims=True), 1e-9)
        self.nbr_util = u0 @ Wn.T
        sinr = sinr - 2.0 * self.nbr_util
        self.sinr_dl = sinr.astype(np.float32)
        self.cap_dl = (self.n_prb * prb_mhz * dl_frac * lay_dl * se(sinr)).astype(np.float32)
        self.util_dl = np.clip(self.dl_dem / self.cap_dl, 0, 1).astype(np.float32)
        # load-dependent mechanisms (e.g. PIM) see the DL load now
        for hook in st.dynamic:
            hook(st, {"dl_util": self.util_dl})
        # UL: own-load noise rise plus external interference per PRB group
        cap_ul0 = self.n_prb * prb_mhz * ul_frac * lay_ul * se(c.ul_sinr_base_db.to_numpy())
        u_ul0 = np.clip(self.ul_dem / cap_ul0, 0, 0.95)
        self.iot_load_lin = (1 / (1 - 0.55 * u_ul0)).astype(np.float32)
        grp = self.iot_load_lin[..., None] + st.inr + 0.35 * st.sym_inr[..., None]
        grp = grp * self.rng.lognormal(0, 0.03, grp.shape)
        self.iot_grp_db = (10 * np.log10(grp)).astype(np.float32)
        self.iot_mean_db = (10 * np.log10(grp.mean(-1))).astype(np.float32)
        ext_pen = self.iot_mean_db - 10 * np.log10(self.iot_load_lin)
        self.ext_pen = ext_pen
        sul = c.ul_sinr_base_db.to_numpy() - ext_pen - 7 * a - 10 * np.log10(self.iot_load_lin) + st.ul_sinr_off + self.rng.normal(0, 0.4, ext_pen.shape)
        self.sinr_ul = sul.astype(np.float32)
        self.cap_ul = (self.n_prb * prb_mhz * ul_frac * lay_ul * se(sul)).astype(np.float32)
        self.util_ul = np.clip(self.ul_dem / self.cap_ul, 0, 1).astype(np.float32)
        self.lay_dl, self.lay_ul = lay_dl, lay_ul
        self.avail = np.clip(1 - (st.oos_auto + st.oos_manual + st.es_sleep) / ROP_S, 0, 1)

    # ------------------------------------------------------------------ cell counters
    def cell_counters(self):
        """Every cell counter of the dictionary from the load model and the latent fault arrays, section by section.
        """
        st, c, rng = self.st, self.cells, self.rng
        U, a = self.U, st.absorbed_frac
        T, C = self.T, self.C
        sig = lambda x: 1 / (1 + np.exp(-x))

        # availability
        oos = np.clip(st.oos_auto + st.oos_manual, 0, ROP_S)
        self.put("OEU.CellOOSTimeTotal", oos)
        self.put("OEU.CellInServiceTotal", np.clip(ROP_S - oos - st.es_sleep, 0, ROP_S))
        self.put("OEU.CellUnavailableTime.manualIntervention", st.oos_manual)
        self.put("OEU.CellUnavailableTime.automaticIntervention", np.clip(st.oos_auto + st.es_sleep, 0, ROP_S))
        self.put("OEU.CellUnavailableTime.vendorSpecific", np.zeros((T, C)))
        self.put("OEU.CellUnavailableTime", self.cols["OEU.CellUnavailableTime.manualIntervention"] + self.cols["OEU.CellUnavailableTime.automaticIntervention"])
        self.put("VS.ES.CellSleepTime", st.es_sleep)
        self.put("VS.ES.WakeupFail", st.es_wakefail)

        # access funnel
        p_msg3 = 0.01 + 0.35 * sig((2.0 - self.sinr_ul) / 1.5)
        demand_acc = U * 45 * self.avail
        pre_a = self.pois(demand_acc * (1 + 1.5 * p_msg3) * 0.92)
        pre_b = self.pois(demand_acc * (1 + 1.5 * p_msg3) * 0.08)
        false_det = self.pois(2 + 0.8 * np.maximum(self.ext_pen, 0) ** 2)
        msg2 = self.binom(pre_a + pre_b, 0.985) + false_det
        msg3 = self.binom(msg2 - false_det, 1 - p_msg3)
        cont = self.binom(msg3, 0.995)
        self.put("RACH.PreambleACell", pre_a + false_det)
        self.put("RACH.PreambleBCell", pre_b)
        self.put("VS.RACH.PreambleFalseDet", false_det)
        self.put("VS.RACH.Msg2Sent", msg2)
        self.put("VS.RACH.Msg3Recv", msg3)
        self.put("VS.RACH.ContResSucc", cont)
        self.put("RACH.PreambleRedCap", self.pois((pre_a + pre_b) * 0.02))
        self.put_bins("RACH.AccessDelayDist", 18 + 60 * p_msg3 + 10 * self.util_dl, 14, [10, 20, 40, 80, 160], pre_a + pre_b)

        # RRC setup / resume / re-establishment
        setups = self.binom(cont, 0.74)
        resumes = cont - setups
        estab_share = {"emergency": 0.0005, "highPriorityAccess": 0.005, "mt-Access": 0.10,
                       "mo-Signalling": 0.15, "mo-Data": 0.70, "mo-VoiceCall": 0.0445}
        self.put_split("RRC.ConnEstabAtt", setups, estab_share)
        p_rej = np.where(U > 380, 0.05, 0.0002)
        p_other = 0.0015
        p_noreply = 0.003 + 0.25 * sig((3 - self.sinr_ul) / 1.5)
        fail_nr = self.binom(setups, p_noreply)
        fail_rej = self.binom(setups - fail_nr, p_rej)
        fail_oth = self.binom(setups - fail_nr - fail_rej, p_other)
        succ = setups - fail_nr - fail_rej - fail_oth
        self.put("RRC.ConnEstabFailCause.NoReply", fail_nr)
        self.put("RRC.ConnEstabFailCause.NetworkReject", fail_rej)
        self.put("RRC.ConnEstabFailCause.Other", fail_oth)
        self.put("RRC.ConnEstabFailCause", fail_nr + fail_rej + fail_oth)
        ratio = np.divide(succ, setups, out=np.ones_like(succ), where=setups > 0)
        for k in estab_share:
            self.put(f"RRC.ConnEstabSucc.{k}", self.binom(self.cols[f"RRC.ConnEstabAtt.{k}"], ratio))
        self.put("RRC.ConnEstabSucc", sum(self.cols[f"RRC.ConnEstabSucc.{k}"] for k in estab_share))
        self.put("VS.AC.RrcRejLicense", np.zeros((T, C)))
        self.put("VS.AC.RrcRejOverload", fail_rej)
        self.put("RRC.ResumeAtt", resumes)
        rs = self.binom(resumes, 0.985)
        self.put("RRC.ResumeSucc", rs)
        self.put("RRC.ResumeFallbackToSetupAtt", self.binom(resumes - rs, 0.7))
        self.put("RRC.ConnMean", self.noise(U * self.avail, 0.04))
        self.put("RRC.ConnMax", self.noise(U * self.avail * 1.45, 0.08))
        self.put("RRC.InactiveConnMean", self.noise(U * self.avail * 0.6, 0.06))
        self.put("RRC.UECapEnquiry", self.binom(succ, 0.4))
        self.put("RRC.RelWithoutSuspendConfig", self.binom(succ, 0.3))
        self.put("RRC.WusScheduled", self.pois(U * 2))
        self.put("RRC.SdtAttRach", self.pois(U * 0.4))

        # handovers
        co = np.zeros_like(self.topo.W)
        for r in self.topo.nbrs.itertuples():
            co[self.topo.cidx[r.cell_id], self.topo.cidx[r.nbr_id]] = r.co_site
        Wco, Winter = self.topo.W * co, self.topo.W * (1 - co)
        ho_rate = U * 0.9 * self.avail
        ho_out = self.pois(ho_rate)
        accept = (st.attract > 0.5) | st.ho_target_dead
        intra_share = np.clip((accept * 1.0) @ Wco.T, 0, 1)
        inter_share = np.clip((accept * 1.0) @ Winter.T, 0, 1)
        tot = np.maximum(intra_share + inter_share, 1e-6)
        live = np.clip(intra_share + inter_share, 0, 1)
        ho_out = self.binom(ho_out, live)
        intra = self.binom(ho_out, intra_share / tot)
        inter = ho_out - intra
        prep_fail = self.binom(inter, 0.004)
        self.put("MM.HoPrepInterReq", inter)
        self.put("MM.HoPrepInterSucc", inter - prep_fail)
        self.put("MM.HoPrepInterFail", prep_fail)
        exe = inter - prep_fail
        p_exe_fail = 0.008 + 0.15 * sig((0 - np.minimum(self.sinr_dl, self.sinr_ul + 3)) / 1.5)
        dead = np.clip(st.ho_dead_share / np.maximum(live, 1e-6), 0, 1)
        exe_dead = self.binom(exe, dead)
        exe_fail = self.binom(exe - exe_dead, p_exe_fail) + exe_dead
        self.put("MM.HoExeInterReq", exe)
        self.put("MM.HoExeInterSucc", exe - exe_fail)
        sh = {"HoExeSupTimer": 0.35, "RrcReestabReq": 0.4, "RetrUeCtxtReq": 0.15, "UeCtxtRelCmd": 0.10}
        sup = exe_dead + self.binom(exe_fail - exe_dead, sh["HoExeSupTimer"])
        rest = exe_fail - sup
        r1 = self.binom(rest, 0.4 / 0.65)
        r2 = self.binom(rest - r1, 0.15 / 0.25)
        self.put("MM.HoExeInterFail.HoExeSupTimer", sup)
        self.put("MM.HoExeInterFail.RrcReestabReq", r1)
        self.put("MM.HoExeInterFail.RetrUeCtxtReq", r2)
        self.put("MM.HoExeInterFail.UeCtxtRelCmd", rest - r1 - r2)
        self.put("MM.HoExeInterFail", exe_fail)
        intra_fail = self.binom(intra, p_exe_fail * 0.5)
        self.put("MM.HoExeIntraReq", intra)
        self.put("MM.HoExeIntraSucc", intra - intra_fail)
        incoming = (inter * 1.0) @ Winter * accept + 0 * U
        inc = self.pois(incoming)
        self.put("MM.HoResAlloInterReq", inc)
        self.put("MM.HoResAlloInterFail", self.binom(inc, np.where(U > 380, 0.05, 0.002)))
        self.put("HO.IntraSys.TooLate", self.binom(exe_fail - exe_dead, 0.4) + exe_dead)
        self.put("HO.IntraSys.TooEarly", self.binom(exe_fail - exe_dead, 0.3))
        self.put("HO.IntraSys.ToWrongCell", self.binom(exe_fail - exe_dead, 0.1))
        self.put("HO.IntraSys.PingPong", self.binom(ho_out, 0.02))
        self.put("VS.HO.AttToUnknownPCI", self.pois(0.3 + 0.002 * U))
        self.put("VS.HO.PciAmbiguous", np.zeros((T, C)))
        self.ho_inter, self.ho_fail = inter, exe_fail

        # drops, releases, re-establishments
        p_drop = 0.0004 + 0.01 * sig((1.5 - np.minimum(self.sinr_dl, self.sinr_ul + 3)) / 1.5)
        drops = self.binom(succ + rs, p_drop) + self.binom(exe_fail, 0.5)
        rlf = self.binom(drops, 0.8)
        self.put("VS.RLF.T310Expiry", rlf)
        reest = self.binom(drops, 0.6) + self.binom(exe_fail, 0.4)
        self.put("RRC.ReEstabAtt", reest)
        w1 = self.binom(reest, 0.7)
        w2 = self.binom(reest - w1, 0.65)
        self.put("RRC.ReEstabSuccWithUeContext", w1)
        self.put("RRC.ReEstabSuccWithoutUeContext", w2)
        self.put("RRC.ReEstabFallbackToSetupAtt", reest - w1 - w2)
        rel = {"RadioConnectionWithUeLost": drops, "UserInactivity": self.binom(succ + rs, 0.8),
               "FailureInRadioInterfaceProcedure": self.binom(exe_fail, 0.2),
               "ReleaseDueToCnDetectedMobility": self.pois(U * 0.02), "Other": self.pois(U * 0.05)}
        for k, v in rel.items():
            self.put(f"UECNTX.RelReq.{k}", v)
        self.put("UECNTX.RelReq", sum(rel.values()))
        relc = {"RadioConnectionWithUeLost": self.pois(U * 0.005), "UserInactivity": self.pois(U * 0.01),
                "FailureInRadioInterfaceProcedure": self.pois(U * 0.002), "ReleaseDueToCnDetectedMobility": self.pois(U * 0.05),
                "Other": self.binom(succ + rs, 0.12)}
        for k, v in relc.items():
            self.put(f"UECNTX.RelCmd.{k}", v)
        self.put("UECNTX.RelCmd", sum(relc.values()))
        self.drops, self.setup_succ = drops, succ + rs

        # DRBs and QoS flows (per 5QI x slice)
        voice = self.cols["RRC.ConnEstabAtt.mo-VoiceCall"] + self.cols["RRC.ConnEstabAtt.mt-Access"] * 0.3
        d_att = {"5QI9.eMBB": (succ + rs) * 0.85 * 0.85, "5QI9.URLLC": (succ + rs) * 0.85 * 0.05,
                 "5QI9.mIoT": (succ + rs) * 0.85 * 0.10, "5QI5.eMBB": voice * 1.1, "5QI1.eMBB": voice}
        att_tot, suc_tot = np.zeros((T, C), np.float32), np.zeros((T, C), np.float32)
        for q in ("5QI1", "5QI5", "5QI9"):
            for s in ("eMBB", "URLLC", "mIoT"):
                lam = d_att.get(f"{q}.{s}", np.zeros((T, C)))
                at = self.pois(lam)
                su = self.binom(at, 0.997)
                self.put(f"DRB.EstabAtt.{q}.{s}", at)
                self.put(f"DRB.EstabSucc.{q}.{s}", su)
                att_tot += at
                suc_tot += su
        self.put("DRB.EstabAtt", att_tot)
        self.put("DRB.EstabSucc", suc_tot)
        qs = {"5QI1": 0.02, "5QI5": 0.05, "5QI9": 0.93}
        rel_act = np.zeros((T, C), np.float32)
        sess = np.zeros((T, C), np.float32)
        for q, sh_ in qs.items():
            ra = self.binom(drops, sh_ * (3 if q == "5QI1" else 1))
            se_ = self.noise(U * ROP_S * sh_ * 1.2, 0.03)
            self.put(f"DRB.RelActNbr.{q}", ra)
            self.put(f"DRB.SessionTime.{q}", se_)
            rel_act += ra
            sess += se_
        self.put("DRB.RelActNbr", rel_act)
        self.put("DRB.SessionTime", sess)
        self.put("DRB.MeanEstabSucc", self.noise(U * 1.2, 0.04))

        # volumes, PRBs, throughput
        vol_dl = np.minimum(self.dl_dem, self.cap_dl * 0.97) * ROP_S * self.avail
        vol_ul = np.minimum(self.ul_dem, self.cap_ul * 0.97) * ROP_S * self.avail
        slice_share = {"eMBB": 0.90, "URLLC": 0.03, "mIoT": 0.07}
        for name, vol in (("DRB.PdcpSduVolumeDL", vol_dl), ("DRB.PdcpSduVolumeUL", vol_ul)):
            v = self.noise(vol, 0.03)
            for s, f in slice_share.items():
                self.put(f"{name}.{s}", v * f * self.rng.lognormal(0, 0.05, v.shape))
            self.put(name, sum(self.cols[f"{name}.{s}"] for s in slice_share))
        self.put("DRB.PdcpSduVolumeXnDL", self.noise(self.ho_inter * 1.5, 0.1))
        self.vol_dl, self.vol_ul = vol_dl, vol_ul
        prb_dl = np.clip(0.03 + self.util_dl, 0, 1) * self.n_prb * self.avail
        prb_ul = np.clip(0.04 + self.util_ul, 0, 1) * self.n_prb * self.avail
        for name, prb in (("RRU.PrbUsedDl", prb_dl), ("RRU.PrbUsedUl", prb_ul)):
            v = self.noise(prb, 0.03)
            for s, f in slice_share.items():
                self.put(f"{name}.{s}", v * f)
            self.put(name, v)
        self.put("RRU.PrbAvailDl", np.broadcast_to(self.n_prb, (T, C)) * np.ceil(self.avail))
        self.put("RRU.PrbAvailUl", np.broadcast_to(self.n_prb, (T, C)) * np.ceil(self.avail))
        self.put("RRU.PrbDl", 100 * self.cols["RRU.PrbUsedDl"] / self.n_prb)
        self.put("RRU.PrbUl", 100 * self.cols["RRU.PrbUsedUl"] / self.n_prb)
        self.put("RRU.MaxPrbUsedDl", np.minimum(self.n_prb, self.cols["RRU.PrbUsedDl"] * self.rng.uniform(1.6, 2.4, (T, C))))
        self.put("RRU.MaxPrbUsedUl", np.minimum(self.n_prb, self.cols["RRU.PrbUsedUl"] * self.rng.uniform(1.6, 2.4, (T, C))))
        nsamp = 900 * self.avail
        self.put_bins("RRU.PrbTotDlDist", 100 * prb_dl / self.n_prb, 15, [10, 30, 50, 70, 90], nsamp)
        self.put_bins("RRU.PrbTotUlDist", 100 * prb_ul / self.n_prb, 15, [10, 30, 50, 70, 90], nsamp)
        has_data = U * self.avail > 0.3
        thp_dl = 1000 * self.cap_dl * 0.45 * (1 - 0.92 * self.util_dl ** 1.5)
        thp_ul = 1000 * self.cap_ul * 0.45 * (1 - 0.92 * self.util_ul ** 1.5)
        thp_dl, thp_ul = thp_dl * st.thp_mult, thp_ul * np.sqrt(st.thp_mult)
        for name, thp in (("DRB.UEThpDl", thp_dl), ("DRB.UEThpUl", thp_ul)):
            v = np.where(has_data, self.noise(thp, 0.05), np.nan)
            for s, f in (("eMBB", 1.0), ("URLLC", 0.6), ("mIoT", 0.05)):
                self.put(f"{name}.{s}", v * f * self.rng.lognormal(0, 0.05, v.shape))
            self.put(name, v)
        self.put("DRB.UEUnresVolDl", np.where(has_data, 55 + 30 * (1 - self.util_dl) + self.rng.normal(0, 3, (T, C)), np.nan))
        act_dl = U * self.avail * (0.15 + 0.5 * self.util_dl)
        act_ul = U * self.avail * (0.08 + 0.3 * self.util_ul)
        for name, act in (("DRB.MeanActiveUeDl", act_dl), ("DRB.MeanActiveUeUl", act_ul)):
            v = self.noise(act, 0.05)
            for s, f in slice_share.items():
                self.put(f"{name}.{s}", v * (0.85 if s == "eMBB" else (0.05 if s == "URLLC" else 0.10)))
            self.put(name, v)
        self.put("DRB.MaxActiveUeDl", self.noise(act_dl * 2.2 + 1, 0.1))
        self.put("VS.SLICE.PrbQuotaHitTime.eMBB", np.where(self.util_dl > 0.9, ROP_S * (self.util_dl - 0.9) * 10, 0))
        self.put("VS.SLICE.PrbQuotaHitTime.URLLC", np.zeros((T, C)))
        self.put("VS.SLICE.PrbQuotaHitTime.mIoT", np.zeros((T, C)))
        self.put("VS.SLICE.PrbQuotaHitTime", self.cols["VS.SLICE.PrbQuotaHitTime.eMBB"])

        # control channels, MIMO, power
        cce = np.clip(12 + 70 * (act_dl / 30) * (1 + 0.5 * np.clip((8 - self.sinr_dl) / 8, 0, 1)), 0, 100) * np.ceil(self.avail)
        self.put("RRU.CceTot", self.noise(cce, 0.05))
        self.put("VS.PDCCH.AllocFail", self.pois(60 * np.clip(cce / 100, 0, 1) ** 6 * U * 0.05))
        self.put("VS.UCI.AllocFail", self.pois(np.maximum(U - 300, 0) * 0.5))
        al = np.clip(2.5 - 0.15 * self.sinr_dl, 0, 5)
        self.put_bins("RRU.PrbPdcchDist", al, 1.0, [0.5, 1.5, 2.5, 3.5, 4.5], act_dl * 400)
        self.put("RRU.MaxLayerDlMimo", np.broadcast_to(c.layers_dl.to_numpy(), (T, C)) * np.ceil(self.avail))
        self.put("RRU.MaxLayerUlMimo", np.broadcast_to(c.layers_ul.to_numpy(), (T, C)) * np.ceil(self.avail))
        self.put("CARR.AverageLayersDl", np.clip(self.lay_dl * (0.55 + 0.03 * self.sinr_dl), 1, None) * np.ceil(self.avail))
        self.put("CARR.AverageLayersUl", np.clip(self.lay_ul * (0.6 + 0.02 * self.sinr_ul), 1, None) * np.ceil(self.avail))
        sdm = np.where(self.mimo, 25 * self.util_dl, 0)
        self.put("RRU.PrbTotSdmDl", sdm * np.ceil(self.avail))
        self.put("RRU.PrbTotSdmUl", np.where(self.mimo, 12 * self.util_ul, 0) * np.ceil(self.avail))
        self.put_bins("CARR.MUPDSCHRB", np.where(self.mimo, 1 + 3 * self.util_dl, -5), 1.0, [0.5, 1.5, 2.5, 3.5, 4.5],
                      np.where(self.mimo, prb_dl * 20, 0))
        max_tx = c.max_tx_dbm.to_numpy()
        on = self.avail > 0.01
        tx_mean = np.where(on, max_tx + 10 * np.log10(0.15 + 0.85 * self.util_dl) - st.tx_drop_db, np.nan)
        tx_max = np.where(on, max_tx - np.where(st.tx_drop_db > 0, st.tx_drop_db, 0) - self.rng.uniform(0, 0.3, (T, C)), np.nan)
        self.put("CARR.MeanTxPwr", tx_mean + self.rng.normal(0, 0.15, (T, C)))
        self.put("CARR.MaxTxPwr", tx_max)
        self.tx_mean = tx_mean

        # transport blocks and link adaptation
        slots = np.where(self.n78, 2000 * 0.74, 1000)
        tb_dl = self.pois(slots * ROP_S * self.avail * np.clip(self.util_dl, 0.01, 1) * 1.6 * (U > 0.3))
        tb_ul = self.pois(slots / 3 * ROP_S * self.avail * np.clip(self.util_ul, 0.01, 1) * 1.2 * (U > 0.3))
        bler_dl = 0.095 + 0.12 * sig((-1 - self.sinr_dl) / 2) + 0.01 * self.rng.random((T, C))
        bler_ul = np.clip(0.10 + 0.30 * sig((self.ext_pen - 5) / 2.0) + 0.15 * sig((-1 - self.sinr_ul) / 2) + st.ul_bler_add, 0, 0.9)
        self.put("TB.TotNbrDlInitial", tb_dl)
        self.put("TB.IntialErrNbrDl", self.binom(tb_dl, bler_dl))
        self.put("TB.ResidualErrNbrDl", self.binom(tb_dl, 0.0008 + 0.01 * sig((-3 - self.sinr_dl) / 2)))
        self.put("TB.TotNbrUlInit", tb_ul)
        self.put("TB.ErrNbrUlInitial", self.binom(tb_ul, bler_ul))
        self.put("TB.ResidualErrNbrUl", self.binom(tb_ul, 0.001 + 0.03 * sig((self.ext_pen - 6) / 2) + 0.02 * sig((-3 - self.sinr_ul) / 2) + 0.15 * st.ul_bler_add))
        nmr = U * self.avail * 30
        cqi = np.clip((self.sinr_dl + 6) / 1.6, 1, 15)
        self.put_bins("CARR.WBCQIDist", cqi, 2.2, [2.5, 5.5, 8.5, 11.5, 13.5], nmr)
        self.put_bins("CARR.PDSCHMCSDist", np.clip(cqi * 1.8, 0, 27), 4, [4.5, 9.5, 14.5, 19.5, 23.5], nmr)
        self.put_bins("CARR.PUSCHMCSDist", np.clip((self.sinr_ul + 5) * 1.2, 0, 27), 4, [4.5, 9.5, 14.5, 19.5, 23.5], nmr * 0.5)
        self.put_bins("MR.NRScSSSINR", self.sinr_dl, 6, [-3, 3, 9, 15, 21], nmr)
        rsrq = -10 - 2.5 * self.nbr_util - 4 * a + 0.5 * st.dl_sinr_off
        self.put_bins("MR.NRScSSRSRQ", rsrq, 2.5, [-19, -16, -13, -10, -7], nmr)
        rsrp = c.rsrp_base_dbm.to_numpy() - 10 * a - st.tx_drop_db + 0.3 * st.dl_sinr_off
        self.put_bins("L1M.SS-RSRP", rsrp, 10, [-115, -105, -95, -85, -75], nmr)
        self.put_bins("L1M.PHR1", 18 - 14 * a - 0.5 * np.maximum(self.ext_pen, 0) + st.phr_off, 8, [0, 6, 12, 18, 24], nmr * 0.8)
        R = c.radius_km.to_numpy() * 1000
        far = 0.03 + a
        self.put("L1M.TAAvg", np.where(U * self.avail > 0.3, (R * ((2 / 3) * (1 - far) + 1.25 * far)) / 4.9 * self.rng.lognormal(0, 0.03, (T, C)), np.nan))
        p_area = [0.04, 0.12, 0.20, 0.28, 0.36]
        n_ta = U * self.avail * 20
        for k in range(5):
            self.put(f"VS.TA.Dist.Bin{k}", self.pois(n_ta * (1 - far) * p_area[k]))
        self.put("VS.TA.Dist.Bin5", self.pois(n_ta * far))

        # beams
        n_ssb = c.n_ssb.to_numpy()
        share = np.zeros((C, 8), np.float32)
        brng = np.random.default_rng(self.st.cfg.seed + 99)
        for i in range(C):
            share[i, :n_ssb[i]] = brng.dirichlet(np.full(n_ssb[i], 4.0))
        ded = self.pois(self.ho_inter * 0.6 + 0.0)
        self.put("RACH.PreambleDedCell", ded)
        for k in range(8):
            ok = (k < n_ssb)[None, :]
            self.put(f"L1M.SSBBeamRelatedUeNbr.SSB{k}", np.where(ok, self.noise(U * self.avail * share[:, k], 0.08), np.nan))
            self.put(f"RRU.PrbDlSSB.SSB{k}", np.where(ok, 100 * self.util_dl * share[:, k] * np.ceil(self.avail), np.nan))
            self.put(f"RACH.PreambleDed.SSB{k}", np.where(ok, self.binom(ded, share[None, :, k]), np.nan))
        sw = self.pois(U * self.avail * np.where(self.mimo, 3.0, 0.5))
        self.put("MR.IntraCellSSBSwitchReq", sw)
        self.put("MR.IntrCellSuccSSBSwitch", self.binom(sw, 0.99))

        # UL noise and interference
        nf = np.where(self.n78, -113.4, -116.4)
        self.put("VS.UL.IoTMean", self.iot_mean_db * np.ceil(self.avail))
        self.put("VS.UL.IoTMax", (self.iot_grp_db.max(-1) + self.rng.uniform(0.8, 1.6, (T, C))) * np.ceil(self.avail))
        for g in range(10):
            self.put(f"VS.UL.IoTPrbGroup.G{g}", self.iot_grp_db[..., g] * np.ceil(self.avail))
        for k, dec in enumerate((1.0, 0.55, 0.3, 0.12)):   # remote interference decays over the first UL symbols
            sym = 10 * np.log10(self.iot_load_lin + st.inr.mean(-1) + st.sym_inr * dec)
            self.put(f"VS.UL.IoTSymbol.Sym{k}", np.where(self.n78, sym + self.rng.normal(0, 0.1, (T, C)), np.nan) * np.ceil(self.avail))
        self.put("VS.UL.IoTGP", np.where(self.n78, 10 * np.log10(1 + st.inr_gp + 1.4 * st.sym_inr) + 0.2 + self.rng.normal(0, 0.1, (T, C)), np.nan))
        # median PRB (dictionary definition): wideband noise moves it, a narrowband source on a few groups does not
        self.put("VS.UL.NoiseFloor", nf + np.median(self.iot_grp_db, axis=-1))
        rtwp = nf + 10 * np.log10(self.n_prb) + self.iot_mean_db + 10 * np.log10(1 + 0.3 * self.util_ul)
        self.put("VS.UL.RTWP", rtwp)
        n_rx = c.n_rx.to_numpy()
        offs = np.array(c.rx_offset.tolist(), np.float32)
        rtwp_base = nf + 10 * np.log10(self.n_prb) + 10 * np.log10(1 + 0.3 * self.util_ul)
        common = self.iot_load_lin + st.inr.mean(-1) - 0.5 * (st.branch_inr[..., 0] + st.branch_inr[..., 1])
        for b in range(4):
            v = rtwp_base + offs[:, b] + 10 * np.log10(np.maximum(common + st.branch_inr[..., b], 1e-3)) - st.branch_loss_db[..., b] + self.rng.normal(0, 0.15, (T, C))
            self.put(f"VS.UL.RTWPBranch.Br{b}", np.where((b < n_rx)[None, :], v, np.nan))
        self.put("VS.UL.SinrMean", self.sinr_ul * np.ceil(self.avail))
        load_share = self.iot_load_lin / (self.iot_load_lin + st.inr.mean(-1))
        pim_like = st.branch_inr[..., 0] > 0
        corr = np.where(pim_like, 0.85, 0.15 + 0.6 * load_share * np.clip(self.util_ul * 3, 0, 1))
        self.put("VS.UL.IoTLoadCorr", np.clip(corr + self.rng.normal(0, 0.05, (T, C)), -1, 1))

        # RU (one per cell)
        vswr = c.vswr.to_numpy()
        for b in range(4):
            ok = (b < n_rx)[None, :]
            self.put(f"VS.RU.VswrBranch.Br{b}", np.where(ok, vswr + (st.vswr_add if b == 0 else 0) + self.rng.normal(0, 0.01, (T, C)), np.nan))
            self.put(f"VS.RU.TxPowerBranch.Br{b}", np.where(ok, tx_mean - 10 * np.log10(np.maximum(n_rx, 1)), np.nan))
        self.put("VS.RU.ActiveTrx", np.broadcast_to(c.active_trx.to_numpy(), (T, C)) * np.ceil(self.avail))
        self.put("VS.RU.RetTiltActual", np.broadcast_to(c.tilt_deg.to_numpy(), (T, C)))
        idle = np.where(self.mimo, 350, np.where(self.n78, 250, 180))
        slope = np.where(self.mimo, 700, np.where(self.n78, 350, 250))
        pw = np.where(on, idle + slope * self.util_dl * 10 ** (-st.tx_drop_db / 10), 30)
        self.ru_power = pw
        self.put("PEE.AvgPower", self.noise(pw, 0.02))
        self.put("PEE.Energy", self.cols["PEE.AvgPower"] * 0.25 / 1000)
        site_i = np.array([self.topo.sidx[s] for s in c.site_id])
        tout = self.st.outdoor[:, None] + self.st.site_toff[site_i][None, :]
        self.put("PEE.AvgTemperature", tout + 12 + 10 * self.util_dl + self.st.temp_add[:, site_i] + self.rng.normal(0, 0.3, (T, C)))
        self.put("PEE.MaxTemperature", self.cols["PEE.AvgTemperature"] + self.rng.uniform(1.5, 4, (T, C)))
        volt = np.zeros((T, C), np.float32) + 54.0
        for s, mode in self.st.power_mode.items():
            idx = self.topo.site_cells[s]
            volt[:, idx] = dc_voltage(mode, self.st.soc[s])[:, None]
        self.put("PEE.Voltage", volt + self.rng.normal(0, 0.05, (T, C)))
        self.put("VS.FH.LateCPlanePkt", self.pois(np.full((T, C), 0.05)))
        self.put("VS.FH.LateUPlanePkt", self.pois(np.full((T, C), 0.2)))
        self.put("VS.FH.LostPkt", self.pois(0.1 + st.fh_loss))

        # delays, losses, voice, CA, paging
        self.put("DRB.AirIfDelayDl", self.noise(2 + 10 * self.util_dl ** 2 + 2 * a, 0.05))
        self.put("DRB.AirIfDelayUl", self.noise(4 + 12 * self.util_ul ** 2 + 3 * np.maximum(self.ext_pen, 0) / 3, 0.05))
        self.put("DRB.RlcSduDelayDl", self.noise(3 + 25 * self.util_dl ** 3, 0.05))
        self.put("DRB.RlcDelayUl", self.noise(5 + 15 * self.util_ul ** 2 + np.maximum(self.ext_pen, 0), 0.05))
        uu = 300 + 4000 * sig((2 - self.sinr_ul) / 1.5)
        for q in ("5QI1", "5QI5", "5QI9"):
            self.put(f"DRB.PacketLossRateUu.{q}", self.noise(uu * (0.5 if q == "5QI1" else 1), 0.1))
        self.put("DRB.PacketLossRateUu", self.cols["DRB.PacketLossRateUu.5QI9"])
        self.put("DRB.RlcPacketDropRateDl", self.noise(5 + 3000 * np.maximum(self.util_dl - 0.85, 0), 0.2))
        self.put("VS.VONR.JitterMean", self.noise(4 + 6 * sig((3 - self.sinr_ul) / 1.5) + 4 * self.util_dl ** 3, 0.05))
        self.put("VS.VONR.SilentCall", self.pois(self.cols["RRC.ConnEstabAtt.mo-VoiceCall"] * (0.001 + 0.05 * sig((self.ext_pen - 6) / 2))))
        co_band = c.site_id.map(c.groupby("site_id").band.nunique()).to_numpy() > 1
        ca_att = self.pois(np.where(co_band, U * self.avail * 0.3, 0))
        self.put("VS.CA.SCellConfigAtt", ca_att)
        self.put("VS.CA.SCellConfigSucc", self.binom(ca_att, 0.985))
        self.put("VS.CA.SCellActRatio", np.where(co_band, 60 + 10 * self.util_dl, 0) * np.ceil(self.avail))
        tac = c.tac.to_numpy()
        pages = np.zeros((T, C), np.float32)
        for k in np.unique(tac):
            m = tac == k
            pages[:, m] = (U[:, m].sum(1) * 0.8)[:, None]
        self.page_lam = pages
        self.put("PAG.ReceivedNbr", self.pois(pages * np.ceil(self.avail)))
        self.put("PAG.DiscardedNbr", self.pois(np.full((T, C), 0.02)))

    # ------------------------------------------------------------------ node counters
    def node_counters(self):
        """Node counters: per DU (late HARQ, scheduler latency, slot overruns; raised by load and by a DU overload
        fault),
        per CU-CP (UE context, QoS flows, paging, Xn / NG / SCTP) and per CU-UP (PDCP delays and losses, GTP volumes).
        """
        st, c = self.st, self.cells
        T = self.T
        out = {}

        def agg(mask, arr):
            """Sum a cell-level array over the cells of one node."""
            return arr[:, mask].sum(1)

        for du, g in c.groupby("du_id"):
            m = c.du_id.to_numpy() == du
            load = (self.util_dl[:, m] * self.avail[:, m]).mean(1)
            vran = bool(self.topo.sites.vran[self.topo.sites.du_id == du].iloc[0])
            d = {}
            ov = st.du_overload.get(du, np.zeros(T, np.float32))
            load = load + ov
            d["VS.HARQ.LateUl"] = self.pois(0.2 + (0.3 if vran else 0) + 40 * np.maximum(load - 0.85, 0) + 400 * ov)
            d["VS.HARQ.LateDl"] = self.pois(0.1 + 30 * np.maximum(load - 0.85, 0))
            d["VS.SCHED.LatencyMean"] = self.noise(120 + 260 * load ** 2 + (25 if vran else 0), 0.04)
            d["VS.L1.SlotOverrun"] = self.pois(np.full(T, 0.05 + (0.1 if vran else 0)) + 250 * ov)
            d["VS.AC.ThpLicenseCapTime"] = np.zeros(T, np.float32)
            d["VS.F1.LinkDownTime"] = np.zeros(T, np.float32)
            out[du] = ("GnbDu", d)
        for cu, g in c.groupby("cucp_id"):
            m = c.cucp_id.to_numpy() == cu
            d = {}
            uatt = self.binom(agg(m, self.setup_succ), 0.95)
            d["UECNTX.ConnEstabAtt"] = uatt
            d["UECNTX.ConnEstabSucc"] = self.binom(uatt, 0.998)
            for q in ("5QI1", "5QI5", "5QI9"):
                at = np.zeros(T, np.float32)
                for s in ("eMBB", "URLLC", "mIoT"):
                    at += agg(m, self.cols[f"DRB.EstabAtt.{q}.{s}"])
                su = self.binom(at, 0.997)
                d[f"QF.EstabAttNbr.{q}"] = at
                d[f"QF.EstabSuccNbr.{q}"] = su
                d[f"QF.EstabFailNbr.{q}"] = at - su
                d[f"QF.RelActNbr.{q}"] = agg(m, self.cols[f"DRB.RelActNbr.{q}"])
                d[f"QF.SessionTimeQoS.{q}"] = agg(m, self.cols[f"DRB.SessionTime.{q}"])
            for base in ("QF.EstabAttNbr", "QF.EstabSuccNbr", "QF.EstabFailNbr", "QF.RelActNbr", "QF.SessionTimeQoS"):
                d[base] = sum(d[f"{base}.{q}"] for q in ("5QI1", "5QI5", "5QI9"))
            tacs = np.unique(c.tac[m])
            d["PAG.ReceivedNbrCnInitiated"] = self.pois(sum(self.page_lam[:, np.where(c.tac.to_numpy() == k)[0][0]] for k in tacs))
            d["PAG.DiscardedNbrCnInitiated"] = self.pois(np.full(T, 0.05))
            d["VS.XN.HoFallbackN2"] = self.pois(agg(m, self.ho_inter) * 0.002)
            d["VS.NG.LinkDownTime"] = np.zeros(T, np.float32)
            d["VS.XN.LinkDownTime"] = np.zeros(T, np.float32)
            d["VS.SCTP.Retransmissions"] = self.pois(np.full(T, 2.0))
            out[cu] = ("GnbCuCp", d)
        for cu, g in c.groupby("cuup_id"):
            m = c.cuup_id.to_numpy() == cu
            load = (self.util_dl[:, m]).mean(1)
            d = {}
            for s in ("eMBB", "URLLC", "mIoT"):
                d[f"DRB.GTPUPathFailure.{s}"] = np.zeros(T, np.float32)
                d[f"DRB.PdcpSduDelayDl.{s}"] = self.noise(np.full(T, 1.2 if s != "URLLC" else 0.8) + 2 * load ** 2, 0.05)
            d["DRB.GTPUPathFailure"] = np.zeros(T, np.float32)
            d["DRB.PdcpSduDelayDl"] = d["DRB.PdcpSduDelayDl.eMBB"]
            d["DRB.PdcpF1DelayDl"] = self.noise(np.full(T, 1.0), 0.05)
            d["DRB.F1UPacketLossRateDl"] = self.noise(np.full(T, 5.0), 0.3)
            d["DRB.F1UPacketLossRateUl"] = self.noise(np.full(T, 5.0), 0.3)
            for q in ("5QI1", "5QI5", "5QI9"):
                d[f"DRB.PacketLossRateUl.{q}"] = self.noise(np.full(T, 150.0), 0.2)
            d["DRB.PacketLossRateUl"] = d["DRB.PacketLossRateUl.5QI9"]
            d["DRB.PdcpPacketDropRateDl"] = self.noise(np.full(T, 8.0) + 500 * np.maximum(load - 0.85, 0), 0.2)
            vin = agg(m, self.vol_dl) * 1e6 / 8
            d["GTP.InDataOctNgUgNB"] = vin
            d["GTP.OutDataOctNgUgNB"] = agg(m, self.vol_ul) * 1e6 / 8
            d["GTP.InDataPktPacketLossN3gNB"] = self.pois(vin / 1200 * 2e-6)
            d["DRB.PdcpReordDelayUl"] = self.noise(np.full(T, 2.0), 0.05)
            out[cu] = ("GnbCuUp", d)
        self.nodes = out

    # ------------------------------------------------------------------ tables
    def cell_table(self):
        """pm_cell rows for every (ROP, cell) whose PM was delivered (gaps are missing rows, as in a real collector).
        """
        st = self.st
        mask = st.pm_cell
        tt, cc = np.nonzero(mask)
        df = {"ts": st.ts[tt], "cell_id": self.cells.cell_id.to_numpy()[cc]}
        for k in sorted(self.cols):
            df[k] = self.cols[k][tt, cc]
        return pd.DataFrame(df)

    def node_table(self):
        """pm_node rows for every (ROP, node) whose PM was delivered."""
        st = self.st
        frames = []
        for nid, (ntype, d) in self.nodes.items():
            pres = st.pm_node[nid]
            tt = np.nonzero(pres)[0]
            f = {"ts": st.ts[tt], "node_id": nid, "node_type": ntype}
            for k, v in d.items():
                f[k] = np.asarray(v, np.float32)[tt]
            frames.append(pd.DataFrame(f))
        return pd.concat(frames, ignore_index=True)


def _product(lists):
    """Cartesian product of suffix lists (all sub-counter combinations)."""
    out = [[]]
    for l in lists:
        out = [o + [x] for o in out for x in l]
    return out


# Dimensions reported per instance only: a cell-wide total of per-beam or per-branch values has no meaning.
PER_ONLY = {"ssb", "rx_branch", "prb_group", "ul_symbol"}


def expected_columns():
    """Every column the dictionary implies: expanded names, plus base totals of non-DIST counters with `per`."""
    cols = set()
    for n, spec in dic.counters().items():
        subs = dic.sub_names(n)
        if not subs:
            cols.add(n)
            continue
        for x in _product(subs):
            cols.add(n + "." + ".".join(x))
        if spec["method"] != "DIST" and not {p for p in spec.get("per") or [] if isinstance(p, str)} & PER_ONLY:
            cols.add(n)
    return cols
