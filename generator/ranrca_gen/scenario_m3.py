"""M3 incident mechanisms: more incident types across RAN, power, environment, transport and compute.

Same rules as scenario.py: a mechanism changes latent state and records what the physical situation would raise
(alarms with dictionary reliability and delay, change-log entries, telemetry). It never reads the cards.

Role in ranRCA: the 16 incident types added for M3 (net2, the main test network). Each one carries the
cascade a real fault would have: symptom members (e.g. TDD cells out after GNSS holdover expires, sites behind a cut
fiber) and, for ducting, co-victims with a light / strong severity that the grouping is scored against. MECH tells
scenario.schedule() how to place each type.
"""
import numpy as np

from .scenario import _truth

ROP_S = 900


def _cell(st, i):
    """Cell id of a cell index."""
    return st.topo.cells.cell_id[i]


def _out(st, t0, t1, idx, auto=True):
    """Cells out of service (fault): no UEs, availability 0; PM rows still delivered."""
    t1 = min(t1, st.T)
    for i in idx:
        (st.oos_auto if auto else st.oos_manual)[t0:t1, i] = ROP_S
        st.attract[t0:t1, i] = 0


# ---------------------------------------------------------------------- RAN-002 sector outage (RU hardware)
def ran002(st, t0, t1, cell):
    """RAN-002 sector outage from RU hardware: the cell is out of service with RU and cell alarms; the RU is replaced at
    the end.
    """
    c = st.topo.cells
    site = c.site_id[cell]
    _out(st, t0, t1, [cell])
    m0, m1 = st.minute(t0) + st.rng.uniform(0, 10), st.minute(t1)
    st.alarm("RU_HW_FAULT", c.ru_id[cell], m0, m1, site=site)
    st.alarm("CELL_OUT_OF_SERVICE", _cell(st, cell), m0, m1, site=site)
    if t1 < st.T:
        st.change("HW_REPLACEMENT", c.ru_id[cell], m1 - 5, "RU replaced")
    _truth(st, "RAN-002", "root", _cell(st, cell), "NRCellDU", t0, t1, [], variant="ru_hw")


# ---------------------------------------------------------------------- RAN-004 wideband UL noise (RX chain / wideband source)
def ran004(st, t0, t1, cell):
    """RAN-004 wideband UL noise (LNA fault or a wideband source): every PRB group rises by 7-14 dB, unlike RAN-003's
    narrow band.
    """
    c = st.topo.cells
    lvl = st.rng.uniform(7, 14)
    st.inr[t0:t1, cell, :] += 10 ** (lvl / 10)
    variant = st.rng.choice(["lna_fault", "wideband_source"])
    st.alarm("RX_HIGH_RTWP", _cell(st, cell), st.minute(t0), st.minute(t1), site=c.site_id[cell])
    _truth(st, "RAN-004", "root", _cell(st, cell), "NRCellDU", t0, t1, [], level_db=round(lvl, 1), variant=variant)


# ---------------------------------------------------------------------- RAN-005 congestion from organic growth
def ran005(st, t0, t1, cell):
    """RAN-005 congestion from organic growth: demand ramps up to 1.8-2.6x over days with no event or alarm."""
    c = st.topo.cells
    m = st.rng.uniform(1.8, 2.6)
    n = t1 - t0
    ramp = np.minimum(1, np.arange(n) / max(1, n // 4))
    st.demand[t0:t1, cell] *= (1 + (m - 1) * ramp)
    _truth(st, "RAN-005", "root", _cell(st, cell), "NRCellDU", t0, t1, [], multiplier=round(m, 2),
           variant="new housing / demand growth, no event")


# ---------------------------------------------------------------------- RAN-007 VSWR
def ran007(st, t0, t1, cell):
    """RAN-007 high VSWR on the antenna line: TX loss, attenuation on branch 0, lower UL SINR and a VSWR alarm, sometimes
    after antenna work.
    """
    c = st.topo.cells
    site = c.site_id[cell]
    add = st.rng.uniform(0.6, 1.3)
    st.vswr_add[t0:t1, cell] += add
    st.tx_drop_db[t0:t1, cell] += st.rng.uniform(2, 4)
    st.branch_loss_db[t0:t1, cell, 0] += st.rng.uniform(2, 5)
    st.ul_sinr_off[t0:t1, cell] -= 1.0
    st.attract[t0:t1, cell] = np.minimum(st.attract[t0:t1, cell], 0.85)
    vswr = float(c.vswr[cell] + add)
    st.alarm("RU_VSWR_MAJOR" if vswr > 2.0 else "RU_VSWR_MINOR", c.ru_id[cell], st.minute(t0), st.minute(t1), site=site)
    trig = st.rng.random() < .4
    if trig:
        st.change("SITE_VISIT", site, st.minute(t0) - st.rng.uniform(20, 90), "antenna work")
    _truth(st, "RAN-007", "root", _cell(st, cell), "RU", t0, t1, [], vswr=round(vswr, 2), after_visit=trig)


# ---------------------------------------------------------------------- RAN-010 GNSS loss -> holdover -> TDD cells off
def ran010(st, t0, t1, site):
    """RAN-010 GNSS loss: holdover for 2-6 h with growing time error, then the TDD cells go off (RAN-002 symptoms) once
    holdover expires.
    """
    topo, c = st.topo, st.topo.cells
    si = st.site_i(site)
    hold = int(st.rng.uniform(2, 6) * 60 / st.cfg.rop_min)
    t1 = min(t1, st.T)
    txt = st.sync_txt.setdefault(site, np.array(["locked"] * st.T, dtype=object))
    txt[t0:min(t0 + hold, t1)] = "holdover"
    txt[min(t0 + hold, t1):t1] = "freerun"
    n = np.arange(t1 - t0)
    st.sync_err_ns[t0:t1, si] += 1600 * n / max(hold, 1)
    st.alarm("GNSS_SIGNAL_LOST", site, st.minute(t0), st.minute(t1), site=site)
    members = []
    if t0 + hold < t1:
        st.alarm("SYNC_HOLDOVER_EXPIRED", site, st.minute(t0 + hold), st.minute(t1), site=site)
        tdd = [i for i in topo.site_cells[site] if c.duplex[i] == "TDD"]
        _out(st, t0 + hold, t1, tdd)
        for i in tdd:
            st.alarm("CELL_OUT_OF_SERVICE", _cell(st, i), st.minute(t0 + hold) + 1, st.minute(t1), site=site)
            members.append(dict(incident="RAN-002", object_id=_cell(st, i), role="symptom"))
    _truth(st, "RAN-010", "root", site, "Site", t0, t1, members, holdover_h=round(hold * st.cfg.rop_min / 60, 1))


# ---------------------------------------------------------------------- RAN-012 DU hardware fault
def ran012(st, t0, t1, site):
    """RAN-012 DU hardware fault: every cell of the site out and the DU's PM missing (a RAN-001 site-outage symptom); the
    board is replaced at the end.
    """
    topo = st.topo
    sc = topo.site_cells[site]
    du = topo.sites.du_id[st.site_i(site)]
    _out(st, t0, t1, sc)
    st.pm_node[du][t0:min(t1, st.T)] = False
    st.alarm("DU_HW_FAULT", du, st.minute(t0), st.minute(t1), site=site)
    for i in sc:
        st.alarm("CELL_OUT_OF_SERVICE", _cell(st, i), st.minute(t0) + 1, st.minute(t1), site=site)
    if t1 < st.T:
        st.change("HW_REPLACEMENT", du, st.minute(t1) - 5, "baseband board replaced")
    _truth(st, "RAN-012", "root", du, "GnbDu", t0, t1, [dict(incident="RAN-001", object_id=site, role="symptom")])


# ---------------------------------------------------------------------- RNX-002 ducting (night, area-wide, TDD)
def rnx002(st, t0, t1, hub):
    """RNX-002 atmospheric ducting: night-time remote interference on the first UL symbols over every TDD cell of a
    hub area, with a ducting forecast spike. Cells hit above 10 dB are co-victims, cells at 4-10 dB are light
    co-victims
    (user decision 2026-12-20); a few strong cells raise RTWP alarms.
    """
    topo, c = st.topo, st.topo.cells
    area = f"AREA-{hub}"
    night = (st.hour >= 22) | (st.hour < 7)
    on = np.zeros(st.T, bool)
    on[t0:t1] = True
    on &= night
    sites = list(topo.sites.site_id[topo.sites.hub_id == hub])
    idx = [i for i in topo.cells_of_sites(sites) if c.duplex[i] == "TDD"]
    lvl = st.rng.uniform(8, 16)
    hit, light = [], []         # cells hit above 10 dB, and lightly affected cells (4-10 dB, user decision 2026-12-20)
    for i in idx:
        f = st.rng.uniform(0.3, 1.0)
        db = lvl - 6 * (1 - f)
        lin = 10 ** (db / 10)
        prof = np.where(on, lin * (0.6 + 0.4 * np.sin(np.pi * ((st.minute_of_day / 60 - 22) % 24) / 9)), 0)
        st.sym_inr[:, i] += prof.astype(np.float32)
        if db > 10:
            hit.append((i, db))
        elif db > 4:
            light.append((i, db))
    duct = st.tel_series(area, "ext.ducting_index", 0.0)
    duct[t0:t1] = np.maximum(duct[t0:t1], np.where(on[t0:t1], st.rng.uniform(2.5, 4.0), 1.2))
    for i, _ in hit[:6]:
        ts = np.where(on[:, ] & (np.arange(st.T) >= t0))[0]
        if len(ts):
            st.alarm("RX_HIGH_RTWP", _cell(st, i), st.minute(ts[0]), st.minute(ts[min(len(ts) - 1, 30)]), site=c.site_id[i])
    _truth(st, "RNX-002", "root", area, "Area", t0, t1,
           [dict(incident="RNX-002", object_id=_cell(st, i), role="co-victim", level_db=round(db, 1)) for i, db in hit]
           + [dict(incident="RNX-002", object_id=_cell(st, i), role="co-victim", level_db=round(db, 1), severity="light")
              for i, db in light], level_db=round(lvl, 1))


# ---------------------------------------------------------------------- RNX-007 RX branch fault
def rnx007(st, t0, t1, cell):
    """RNX-007 RX branch fault: one branch loses gain, giving a branch imbalance and diversity alarm, sometimes after a
    site visit.
    """
    c = st.topo.cells
    site = c.site_id[cell]
    b = int(st.rng.integers(0, int(c.n_rx[cell])))
    st.branch_loss_db[t0:t1, cell, b] += st.rng.uniform(12, 25)
    st.ul_sinr_off[t0:t1, cell] -= 3.0 if c.n_rx[cell] <= 2 else 1.8
    st.alarm("RU_RX_DIVERSITY_IMBALANCE", c.ru_id[cell], st.minute(t0), st.minute(t1), site=site)
    trig = st.rng.choice(["site_visit", "hw_replacement", "none"], p=[.3, .2, .5])
    if trig == "site_visit":
        st.change("SITE_VISIT", site, st.minute(t0) - st.rng.uniform(20, 90), "jumper rework")
    elif trig == "hw_replacement":
        st.change("HW_REPLACEMENT", c.ru_id[cell], st.minute(t0) - st.rng.uniform(10, 60), "RU swapped")
    _truth(st, "RNX-007", "root", _cell(st, cell), "RU", t0, t1, [], branch=f"Br{b}", trigger=trig)


# ---------------------------------------------------------------------- RNX-008 TX power drop / PA degradation
def rnx008(st, t0, t1, cell):
    """RNX-008 TX power drop from PA degradation: lower DL power and SINR with a PA alarm."""
    c = st.topo.cells
    drop = st.rng.uniform(4, 9)
    st.tx_drop_db[t0:t1, cell] += drop
    st.attract[t0:t1, cell] = np.minimum(st.attract[t0:t1, cell], max(0.35, 1 - drop / 12))
    st.alarm("RU_PA_DEGRADED", c.ru_id[cell], st.minute(t0), st.minute(t1), site=c.site_id[cell])
    _truth(st, "RNX-008", "root", _cell(st, cell), "RU", t0, t1, [], drop_db=round(drop, 1))


# ---------------------------------------------------------------------- RNX-018 DU / L1 processing overload (vRAN)
def rnx018(st, t0, t1, site):
    """Two physical causes, labelled as the cascade map has them: a workload scheduled onto the DU's compute node
    without CPU isolation (root CMP-008 compute exhaustion, RNX-018 its symptom), or the DU itself undersized for the
    busy hour (root RNX-018, node CPU of other tenants unchanged)."""
    topo = st.topo
    si = st.site_i(site)
    du, host = topo.sites.du_id[si], topo.sites.host_node[si]
    sc = topo.site_cells[site]
    busy = (st.hour >= 8) & (st.hour < 23)
    on = np.zeros(st.T, bool)
    on[t0:t1] = True
    on &= busy
    contention = bool(host) and st.rng.random() < .6
    ov = np.where(on, st.rng.uniform(0.25, 0.5), 0).astype(np.float32)
    st.du_overload[du] = st.du_overload.get(du, np.zeros(st.T, np.float32)) + ov
    for i in sc:
        st.ul_bler_add[on, i] += st.rng.uniform(0.06, 0.15)
        st.thp_mult[on, i] *= 0.7
    if contention:
        st.node_cpu_add[host] = st.node_cpu_add.get(host, np.zeros(st.T, np.float32)) + np.where(on, st.rng.uniform(35, 55), 0)
        st.change("K8S_DEPLOYMENT", host, st.minute(t0) - st.rng.uniform(5, 30), "new workload scheduled on node (no CPU isolation)")
        _truth(st, "CMP-008", "root", host, "ComputeNode", t0, t1,
               [dict(incident="RNX-018", object_id=du, role="symptom")], trigger="k8s_deployment")
    else:
        _truth(st, "RNX-018", "root", du, "GnbDu", t0, t1, [], trigger="busy-hour load on an undersized DU")


# ---------------------------------------------------------------------- RNX-027 energy saving does not wake the cell
def rnx027(st, t0, t1, cell):
    """RNX-027 energy saving fails to wake a capacity cell: it stays asleep in the morning with wake-up failures,
    sometimes after a feature activation.
    """
    c = st.topo.cells
    t1 = min(t1, st.T)
    st.es_sleep[t0:t1, cell] = ROP_S
    st.attract[t0:t1, cell] = 0
    wake = (st.hour[t0:t1] >= 6)
    st.es_wakefail[t0:t1, cell] = np.where(wake, st.rng.poisson(3, t1 - t0), 0)
    trig = st.rng.random() < .6
    if trig:
        st.change("FEATURE_ACTIVATION", _cell(st, cell), st.minute(t0) - st.rng.uniform(60, 600),
                  "energy saving: cell sleep threshold changed (new ES profile)")
    _truth(st, "RNX-027", "root", _cell(st, cell), "NRCellDU", t0, t1, [], trigger="feature_activation" if trig else "none")


# ---------------------------------------------------------------------- RNX-031 UL power control misconfiguration
def rnx031(st, t0, t1, cell):
    """RNX-031 UL power control misconfiguration: a p0 change in the log, then lower UL SINR, power headroom shift and
    higher UL BLER.
    """
    p0 = int(st.rng.choice([-104, -106, -108]))
    d = -90 - p0
    st.ul_sinr_off[t0:t1, cell] -= 0.55 * d
    st.phr_off[t0:t1, cell] += 0.7 * d
    st.change("PARAM_CHANGE", _cell(st, cell), st.minute(t0) - st.rng.uniform(0, 15), f"p0-NominalPUSCH -90 -> {p0} dBm")
    if t1 < st.T:
        st.change("PARAM_CHANGE", _cell(st, cell), st.minute(t1), f"p0-NominalPUSCH {p0} -> -90 dBm (reverted)")
    _truth(st, "RNX-031", "root", _cell(st, cell), "NRCellDU", t0, t1, [], p0=p0)


# ---------------------------------------------------------------------- TRN-001 fiber cut
def trn001(st, t0, t1, site):
    """TRN-001 fiber cut on a site link: the site and every site chained behind it lose transport (cells out, PM and
    alarms not delivered); members are those sites.
    """
    topo = st.topo
    si = st.site_i(site)
    t1c = min(t1, st.T)
    down = [site] + topo.downstream_sites(site)
    st.trn_loss[t0:t1c, si] = 100
    st.alarm("LINK_DOWN", topo.links.link_id[si], st.minute(t0), st.minute(t1), site=None)
    members = []
    for s2 in down:
        j = st.site_i(s2)
        st.site_mgmt_down[t0:t1c, j] = True
        _out(st, t0, t1, topo.site_cells[s2])
        for i in topo.site_cells[s2]:
            st.pm_cell[t0:t1c, i] = False
        st.pm_node[topo.sites.du_id[j]][t0:t1c] = False
        st.alarm("GNB_NE_UNREACHABLE", s2, st.minute(t0) + 2, st.minute(t1) + 5, site=None)
        members.append(dict(incident="RAN-001", object_id=s2, role="symptom", via="transport"))
    _truth(st, "TRN-001", "root", topo.links.link_id[si], "TransportLink", t0, t1, members)


# ---------------------------------------------------------------------- TRN-002 microwave degradation
def trn002(st, t0, t1, site):
    """TRN-002 microwave degradation: fade lowers the link capacity (adaptive modulation downshift), throttling
    throughput and adding loss on the site and its children.
    """
    topo = st.topo
    si = st.site_i(site)
    fade = st.rng.uniform(14, 30)
    st.mw_fade_db[t0:t1, si] += fade
    cap = 0.3 if fade > 26 else (0.6 if fade > 18 else 0.85)
    loss = 2.5 if fade > 26 else (0.6 if fade > 18 else 0.05)
    st.trn_loss[t0:t1, si] += loss
    sites = [site] + topo.downstream_sites(site)
    for s2 in sites:
        for i in topo.site_cells[s2]:
            st.thp_mult[t0:t1, i] *= cap
    st.alarm("MW_ADAPTIVE_MOD_DOWNSHIFT", topo.links.link_id[si], st.minute(t0), st.minute(t1), site=None)
    _truth(st, "TRN-002", "root", topo.links.link_id[si], "TransportLink", t0, t1,
           [dict(incident="RAN-011", object_id=s2, role="symptom") for s2 in sites], fade_db=round(fade, 1))


# ---------------------------------------------------------------------- ENV-002 HVAC fault -> high temperature
def env002(st, t0, t1, site):
    """ENV-002 HVAC fault: the shelter warms up over a few hours; above 35 C a high-temperature alarm (an ENV-001
    symptom member), and for a large rise the radios also derate 2 dB with RU over-temperature alarms.
    """
    topo = st.topo
    si = st.site_i(site)
    t1 = min(t1, st.T)
    st.hvac_fault[t0:t1, si] = True
    top = st.rng.uniform(14, 24)
    n = np.arange(t1 - t0)
    rise = top * (1 - np.exp(-n / 8))
    st.temp_add[t0:t1, si] += rise
    st.alarm("HVAC_FAIL", site, st.minute(t0), st.minute(t1), site=site)
    hot = np.where(24 + rise > 35)[0]
    members = []
    if len(hot):
        th = t0 + hot[0]
        st.alarm("HIGH_TEMPERATURE", site, st.minute(th), st.minute(t1), site=site)
        members.append(dict(incident="ENV-001", object_id=site, role="symptom"))
        if top > 20:   # radios derate their output when the shelter is too hot
            for i in topo.site_cells[site]:
                st.tx_drop_db[th:t1, i] += 2.0
                st.alarm("RU_OVER_TEMPERATURE", topo.cells.ru_id[i], st.minute(th) + 30, st.minute(t1), site=site)
    _truth(st, "ENV-002", "root", site, "Site", t0, t1, members, rise_c=round(top, 1))


# ---------------------------------------------------------------------- PWR-002 rectifier fault
def pwr002(st, t0, t1, site):
    """PWR-002 rectifier fault: one or two rectifier modules fail; the others carry the load with no radio impact."""
    si = st.site_i(site)
    k = int(st.rng.choice([1, 2], p=[.6, .4]))
    st.rect_lost[t0:t1, si] += k
    st.alarm("RECTIFIER_FAIL", site, st.minute(t0), st.minute(t1), site=site)
    _truth(st, "PWR-002", "root", site, "Site", t0, t1, [], modules_lost=k)


MECH = {  # type -> (function, object kind, duration hours, hours of day for onset or None)
    "RAN-002": (ran002, "cell", (2, 12), None),
    "RAN-004": (ran004, "cell", (12, 72), None),
    "RAN-005": (ran005, "cell", (72, 160), (0, 6)),
    "RAN-007": (ran007, "cell", (12, 96), None),
    "RAN-010": (ran010, "gnss_site", (3, 10), None),
    "RAN-012": (ran012, "site", (2, 8), None),
    "RNX-002": (rnx002, "hub", (30, 60), (20, 22)),
    "RNX-007": (rnx007, "cell", (24, 120), None),
    "RNX-008": (rnx008, "cell", (12, 96), None),
    "RNX-018": (rnx018, "vran_site", (24, 72), (7, 9)),
    "RNX-027": (rnx027, "es_cell", (6, 30), (1, 4)),
    "RNX-031": (rnx031, "cell", (12, 72), (8, 17)),
    "TRN-001": (trn001, "fiber_site", (2, 10), None),
    "TRN-002": (trn002, "mw_site", (6, 48), None),
    "ENV-002": (env002, "site", (4, 16), (9, 15)),
    "PWR-002": (pwr002, "site", (12, 72), None),
}
