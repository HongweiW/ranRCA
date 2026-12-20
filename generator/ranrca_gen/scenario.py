"""Incident mechanisms and benign confounders, and the scheduler that places them in time and space.

Each mechanism changes the latent state (never counters directly), records the alarms, changes and telemetry the
physical situation would produce, and writes a ground-truth record. Load-dependent effects (PIM) register a
`dynamic` hook that runs once the load is known.

Role in ranRCA: where the truth comes from. Each mechanism here (M2: RAN-003, RAN-016, RNX-001, PWR-001, RNX-029,
plus the benign confounders) and in scenario_m3.py (16 more types) writes the truth.json record that eval/run_eval.py
scores against, and the evidence the harness must find. Mechanisms follow the physics and the cascade map, not the
cards' wording (brief decision 7).

Layout: truth and booking helpers -> fault mechanisms -> benign confounders and noise -> schedule().
"""
import math

import numpy as np

ROPS_H = 4  # 15-min ROPs per hour (recomputed from cfg where it matters)


def _truth(st, itype, role, obj, obj_type, t0, t1, members=None, **notes):
    """Append one ground-truth record (incident, role, object, window, cascade members, mechanism notes) and return it.
    """
    rec = dict(iid=st.new_iid(itype), incident=itype, role=role, object_id=obj, object_type=obj_type,
               start_min=st.minute(t0), end_min=st.minute(t1), members=members or [], notes=notes)
    st.truth.append(rec)
    return rec


def _cells(st, idx):
    """Cell ids of cell indices."""
    return [st.topo.cells.cell_id[i] for i in idx]


def _free(st, busy, key, t0, t1, pad):
    """True if nothing is booked on key (a site, an area) within pad of [t0, t1): instances do not overlap on one object.
    """
    for a, b in busy.get(key, []):
        if t0 < b + pad and t1 > a - pad:
            return False
    return True


def _book(busy, key, t0, t1):
    """Book [t0, t1) on key."""
    busy.setdefault(key, []).append((t0, t1))


# ====================================================================== RAN-003 external UL interference
def ran003(st, t0, t1, cell):
    """RAN-003 external UL interference: a narrowband source (1-2 PRB groups) in front of an n78 cell, with a
    continuous, business-hours or intermittent duty cycle; INR falls with distance to nearby cells, which become
    members.
    RX_HIGH_RTWP where it is strong.
    """
    rng, cells, ph = st.rng, st.topo.cells, st.cfg.rop_min
    c0 = cells.loc[cell]
    # source in front of the cell, 0.3-1.2 km away
    d = rng.uniform(0.3, 1.2)
    b = math.radians(c0.azimuth + rng.normal(0, 25))
    sx, sy = c0.x_km + d * math.sin(b), c0.y_km + d * math.cos(b)
    peak_db = rng.uniform(10, 22)                 # INR at the first cell
    g0, w = int(rng.integers(0, 9)), int(rng.choice([1, 1, 2]))
    duty = rng.choice(["continuous", "business", "intermittent"], p=[.45, .35, .2])
    on = np.zeros(st.T, bool)
    on[t0:t1] = True
    if duty == "business":
        on &= (~st.weekend) & (st.hour >= 8) & (st.hour < 19)
    elif duty == "intermittent":
        x, s = rng.random() < .5, []
        for _ in range(st.T):
            x = x if rng.random() < .85 else not x
            s.append(x)
        on &= np.array(s)
    if on.sum() < 4:                               # the duty pattern never overlaps the window: run continuously
        on[t0:t1], duty = True, "continuous"
    affected = []
    for k in cells.index[cells.band == "n78"]:
        ck = cells.loc[k]
        dk = max(math.hypot(ck.x_km - sx, ck.y_km - sy), 0.1)
        brg = math.degrees(math.atan2(sx - ck.x_km, sy - ck.y_km))
        facing = 12 * (1 - math.cos(math.radians(brg - ck.azimuth))) / 2
        inr_db = peak_db - 35 * math.log10(dk / d) - facing
        if inr_db < -6:
            continue
        lin = 10 ** (inr_db / 10)
        st.inr[on, k, g0:g0 + w] += lin
        st.inr_gp[on, k] += lin * w / 10
        affected.append((k, inr_db))
    affected.sort(key=lambda x: -x[1])
    for k, inr_db in affected:
        if inr_db + 10 * math.log10(w / 10) > 1.5 and on.any():   # wideband RTWP threshold crossed
            ts = np.where(on)[0]
            st.alarm("RX_HIGH_RTWP", cells.cell_id[k], st.minute(ts[0]), st.minute(ts[-1] + 1),
                     site=cells.site_id[k])
    members = [dict(incident="RAN-003", object_id=cells.cell_id[k], role="co-victim", inr_db=round(v, 1))
               for k, v in affected[1:] if v > 3]
    _truth(st, "RAN-003", "root", cells.cell_id[affected[0][0]], "NRCellDU", t0, t1, members,
           duty=duty, prb_groups=f"G{g0}-G{g0 + w - 1}", peak_inr_db=round(affected[0][1], 1),
           source_xy=[round(sx, 2), round(sy, 2)])


# ====================================================================== RAN-016 PIM on an n28 feeder
def ran016(st, t0, t1, cell):
    """RAN-016 PIM on an n28 feeder: interference on the low PRB groups of branch 0 (a quarter on branch 1)
    that scales with the cell's own DL load (load-dependent hook), sometimes after a site visit.
    """
    rng, cells = st.rng, st.topo.cells
    level = rng.uniform(9, 17)                     # INR on the faulty branch at 50 % DL load
    gshape = np.array([1.0, .6, .35, .15, 0, 0, 0, 0, 0, 0])
    mech = 0.6 + 0.4 * rng.random(st.cfg.days * 24)  # hourly mechanical variation (wind, temperature)
    trigger = "site_visit" if rng.random() < .4 else "none"
    site = cells.site_id[cell]
    if trigger == "site_visit":
        m = st.minute(t0) - rng.uniform(10, 60)
        st.change("SITE_VISIT", site, m, "antenna line inspection")
        st.alarm("DOOR_OPEN", site, m, m + rng.uniform(40, 120), site=site, force=True)

    def hook(st, load):
        """Runs once the DL load is known (Gen.load): adds the load-dependent PIM interference and its alarms."""
        util = load["dl_util"][t0:t1, cell]
        inr_db = level + 3 * 10 * np.log10(np.maximum(util, 0.005) / 0.5)
        lin = 10 ** (inr_db / 10) * mech[(np.arange(t0, t1) * st.cfg.rop_min) // 60]
        st.inr[t0:t1, cell, :] += (lin[:, None] * gshape[None, :]) * 0.625     # branch average (1 + 0.25) / 2
        st.branch_inr[t0:t1, cell, 0] += lin * gshape.mean()
        st.branch_inr[t0:t1, cell, 1] += 0.25 * lin * gshape.mean()
        busy = np.where(lin * gshape.mean() * 0.625 > 1.0)[0]
        if len(busy):
            st.alarm("RX_HIGH_RTWP", cells.cell_id[cell], st.minute(t0 + busy[0]), st.minute(t0 + busy[-1] + 1), site=site)
        imb = np.where(lin * gshape.mean() > 3.0)[0]
        if len(imb):
            st.alarm("RU_RX_DIVERSITY_IMBALANCE", cells.ru_id[cell], st.minute(t0 + imb[0]), st.minute(t1), site=site)

    st.dynamic.append(hook)
    _truth(st, "RAN-016", "root", cells.cell_id[cell], "NRCellDU", t0, t1, [], level_db=round(level, 1),
           trigger=trigger, branch="Br0")


# ====================================================================== RNX-001 sleeping cell
def rnx001(st, t0, t1, cell):
    """RNX-001 sleeping cell: the cell takes almost no UEs with no fault alarm, either still transmitting (HOs to it
    fail) or with TX dropped, optionally after an upgrade or parameter change, ended by a lock/unlock, a DU restart or
    by
    itself.
    """
    rng, topo, cells = st.rng, st.topo, st.topo.cells
    variant = "tx_on" if rng.random() < .7 else "tx_off"
    trigger = rng.choice(["sw_upgrade", "param_change", "none"], p=[.3, .25, .45])
    end = rng.choice(["lock_unlock", "du_restart", "self"], p=[.5, .3, .2])
    site, du = cells.site_id[cell], cells.du_id[cell]
    dcells = topo.site_cells[site]
    rop_s = st.cfg.rop_min * 60
    if trigger == "sw_upgrade":
        m = st.minute(t0) - rng.uniform(5, 40)
        st.change("SW_UPGRADE", du, m, "DU software 24.3.1 -> 24.3.2")
        st.alarm("DU_RESTART", du, m + 1, m + 8, site=site)
        tr = int(m // st.cfg.rop_min)
        st.oos_auto[tr, dcells] += 0.5 * rop_s
    elif trigger == "param_change":
        m = st.minute(t0) - rng.uniform(0, 20)
        st.change("PARAM_CHANGE", cells.cell_id[cell], m, rng.choice(
            ["ssb-PositionsInBurst 11111111 -> 11110000", "prach-ConfigurationIndex 159 -> 160",
             "maxNrofUE 400 -> 420", "drx-InactivityTimer 100 -> 80 ms"]))
    st.attract[t0:t1, cell] = np.minimum(st.attract[t0:t1, cell], 0.02)
    if variant == "tx_off":
        st.tx_drop_db[t0:t1, cell] += 30
    else:
        st.ho_target_dead[t0:t1, cell] = True
        for k in np.where(topo.W[:, cell] > 0)[0]:
            st.ho_dead_share[t0:t1, k] += topo.W[k, cell]
    if end == "lock_unlock":
        m = st.minute(t1) + rng.uniform(0, 10)
        st.change("CELL_LOCK", cells.cell_id[cell], m, "operator: reset sleeping cell")
        st.change("CELL_UNLOCK", cells.cell_id[cell], m + 3, "")
        st.alarm("CELL_ADMIN_LOCKED", cells.cell_id[cell], m, m + 3, site=site)
        if t1 < st.T:
            st.oos_manual[t1, cell] += 180
    elif end == "du_restart":
        m = st.minute(t1) + rng.uniform(0, 10)
        st.alarm("DU_RESTART", du, m, m + 6, site=site)
        if t1 < st.T:
            st.oos_auto[t1, dcells] += 360
    _truth(st, "RNX-001", "root", cells.cell_id[cell], "NRCellDU", t0, t1, [], variant=variant, trigger=trigger, end=end)


# ====================================================================== PWR-001 mains failure
IDLE_W = {"mimo": 350, "n78": 250, "n28": 180}
SLOPE_W = {"mimo": 700, "n78": 350, "n28": 250}


def site_load_est(st, site, t, alive):
    """Estimated site power draw in W at ROP t from its live cells' load (for battery discharge)."""
    cells = st.topo.cells
    w = 900.0
    for i in st.topo.site_cells[site]:
        if not alive[i]:
            continue
        kind = "mimo" if cells.mimo[i] else cells.band[i]
        u = min(1.0, st.demand[t, i] * st.attract[t, i] / (cells.busy_users[i] / 0.55))
        w += IDLE_W[kind] + SLOPE_W[kind] * u
    return w


def pwr001(st, t0, t1, site):
    """PWR-001 AC mains failure: generator (if any, 80 % start) or battery discharge with load shedding of the
    capacity layer, then site off when the battery is empty, cutting PM, alarms and chained sites; boot time after
    mains
    returns. Members are the cascade symptoms (battery, shedding, outages).
    """
    rng, topo, cells = st.rng, st.topo, st.topo.cells
    si = st.site_i(site)
    srow = topo.sites.iloc[si]
    rop_h = st.cfg.rop_min / 60
    has_gen = bool(srow.has_generator)
    gen_ok = has_gen and rng.random() < .8
    cap_wh = srow.battery_ah * 48 * 0.85
    mode = st.power_mode.setdefault(site, np.array(["mains"] * st.T, dtype=object))
    soc = st.soc.setdefault(site, np.ones(st.T, np.float32))
    sc = topo.site_cells[site]
    shed = [i for i in sc if cells.band[i] == "n78"] if srow.has_n28 else []
    alive = {i: True for i in sc}
    s, t_shed, t_off = 1.0, None, None
    m0 = st.minute(t0) + rng.uniform(0, st.cfg.rop_min)
    st.alarm("AC_MAINS_FAIL", site, m0, st.minute(t1), site=site)
    if has_gen:
        st.alarm("GENERATOR_RUNNING" if gen_ok else "GENERATOR_FAIL", site, m0 + 1, st.minute(t1), site=site)
    if not gen_ok:
        st.alarm("BATTERY_DISCHARGING", site, m0 + 0.5, st.minute(t1), site=site)
    for t in range(t0, min(t1, st.T)):
        if gen_ok and t > t0:
            mode[t] = "generator"
            s = min(1.0, s + 0.15)
        else:
            mode[t] = "battery" if t_off is None else "off"
            if t_off is None:
                s -= site_load_est(st, site, t, alive) * rop_h / cap_wh
                if s < 0.4 and t_shed is None and shed:
                    t_shed = t
                    for i in shed:
                        alive[i] = False
                if s < 0.06:
                    t_off = t
                    s = 0.05
        soc[t] = max(s, 0.0)
    t_end = min(t1, st.T)
    # consequences of shedding and of the low-voltage disconnect
    if t_shed is not None:
        st.alarm("BATTERY_LOW", site, st.minute(t_shed) - 20, st.minute(t1), site=site)
        st.alarm("LOAD_SHED_ACTIVE", site, st.minute(t_shed), st.minute(t1), site=site)
        for i in shed:
            st.oos_auto[t_shed:t_end, i] = st.cfg.rop_min * 60
            st.attract[t_shed:t_end, i] = 0
            st.alarm("CELL_OUT_OF_SERVICE", cells.cell_id[i], st.minute(t_shed) + 1, st.minute(t1), site=site)
    down_sites = []
    if t_off is not None:
        st.alarm("DC_LOW_VOLTAGE", site, st.minute(t_off) - 10, st.minute(t1), site=site)
        down_sites = [site] + topo.downstream_sites(site)
        for s2 in down_sites:
            j = st.site_i(s2)
            if s2 == site:
                st.site_power_off[t_off:t_end, j] = True
            else:
                st.site_mgmt_down[t_off:t_end, j] = True
            for i in topo.site_cells[s2]:
                st.oos_auto[t_off:t_end, i] = st.cfg.rop_min * 60
                st.attract[t_off:t_end, i] = 0
                st.pm_cell[t_off:t_end, i] = False
            st.pm_node[topo.sites.du_id[j]][t_off:t_end] = False
            st.alarm("GNB_NE_UNREACHABLE", s2, st.minute(t_off), st.minute(t1) + 10)
        st.alarm("LINK_DOWN", topo.links.link_id[si], st.minute(t_off), st.minute(t1) + 8)
    # recovery: mains back at t1, boot, recharge
    if t1 < st.T:
        boot = int(rng.integers(1, 3)) if t_off is not None else 0
        for i in sc:
            if t_off is not None:
                st.oos_auto[t1:t1 + boot, i] = st.cfg.rop_min * 60
                st.attract[t1:t1 + boot, i] = 0
                st.pm_cell[t1:t1 + boot, i] = False
        if t_off is not None:
            st.pm_node[srow.du_id][t1:t1 + boot] = False
            st.site_power_off[t1:t1 + boot, si] = True
        s_end = soc[t1 - 1] if t1 > 0 else 1.0
        n_rec = int(6 / rop_h)
        for k, t in enumerate(range(t1, min(t1 + n_rec, st.T))):
            soc[t] = min(1.0, s_end + (1 - s_end) * (k + 1) / n_rec)
            mode[t] = "recharge" if soc[t] < 1 else "mains"
    members = []
    if not gen_ok:
        members.append(dict(incident="PWR-003", object_id=site, role="symptom"))
    if has_gen and not gen_ok:
        members.append(dict(incident="PWR-004", object_id=site, role="contributing"))
    if t_shed is not None:
        members += [dict(incident="RAN-002", object_id=cells.cell_id[i], role="symptom", start_min=st.minute(t_shed)) for i in shed]
    for s2 in down_sites:
        members.append(dict(incident="RAN-001", object_id=s2, role="symptom", start_min=st.minute(t_off),
                            via="power" if s2 == site else "transport chain"))
    _truth(st, "PWR-001", "root", site, "Site", t0, t1, members, generator=("ok" if gen_ok else "failed") if has_gen else "none",
           battery_ah=int(srow.battery_ah), shed_at_min=st.minute(t_shed) if t_shed else None,
           site_off_at_min=st.minute(t_off) if t_off else None)


# ====================================================================== RNX-029 PM data gap
def rnx029(st, t0, t1, site):
    """RNX-029 PM data gap (benign): PM and node counters missing for a site, a hub or a collector, with no radio impact.
    """
    rng, topo = st.rng, st.topo
    variant = rng.choice(["mgmt_link", "collector", "file"], p=[.4, .35, .25])
    si = st.site_i(site)
    hub = topo.sites.hub_id[si]
    sites = list(topo.sites.site_id[topo.sites.hub_id == hub]) if variant == "collector" else [site]
    for s2 in sites:
        j = st.site_i(s2)
        for i in topo.site_cells[s2]:
            st.pm_cell[t0:t1, i] = False
        st.pm_node[topo.sites.du_id[j]][t0:t1] = False
        st.gap_sites.setdefault(s2, np.zeros(st.T, bool))[t0:t1] = True
        if variant == "mgmt_link":
            st.site_mgmt_down[t0:t1, j] = True
            st.alarm("GNB_NE_UNREACHABLE", s2, st.minute(t0), st.minute(t1))
    if variant == "collector":
        for n in (f"CUCP-{hub}", f"CUUP-{hub}"):
            st.pm_node[n][t0:t1] = False
    obj, otype = (hub, "Hub") if variant == "collector" else (site, "Site")
    _truth(st, "RNX-029", "benign", obj, otype, t0, t1, [], variant=variant, sites=sites)


# ====================================================================== confounders
def rnx025(st, t0, t1, cell):
    """RNX-025 special event (benign): a demand surge with more UL on a cell and its neighbours for a few evening hours,
    logged as an external event.
    """
    rng, topo, cells = st.rng, st.topo, st.topo.cells
    cl = [cell] + [int(k) for k in np.argsort(-topo.W[cell])[:int(rng.integers(3, 6))] if topo.W[cell, k] > 0]
    m = rng.uniform(2.5, 5.0)
    ramp = np.ones(t1 - t0)
    ramp[0] = ramp[-1] = 0.5
    for k in cl:
        st.demand[t0:t1, k] *= (1 + (m - 1) * ramp * (1.0 if k == cell else rng.uniform(.4, .9)))
        st.ul_mult[t0:t1, k] *= 2.2
    area = f"AREA-{topo.sites.hub_id[st.site_i(cells.site_id[cell])]}"
    crowd = st.tel_series(area, "ext.event_crowd", 0.0)
    crowd[t0:t1] = np.maximum(crowd[t0:t1], round(m * 4000, -2))
    known = rng.random() < .7
    if known:
        st.change("EXTERNAL_EVENT", area, st.minute(t0) - 60, f"concert near {cells.site_id[cell]}, about {int(m * 4000)} people")
    _truth(st, "RNX-025", "benign", cells.cell_id[cell], "NRCellDU", t0, t1,
           [dict(incident="RNX-025", object_id=cells.cell_id[k], role="co-affected") for k in cl[1:]],
           multiplier=round(m, 2), in_calendar=known)


def svc004(st, t0, t1, site):
    """SVC-004 planned maintenance (process): a night window with a planned upgrade (DU restart), cell locks or a site
    visit.
    """
    rng, topo, cells = st.rng, st.topo, st.topo.cells
    si = st.site_i(site)
    du = topo.sites.du_id[si]
    sc = topo.site_cells[site]
    st.change("MAINTENANCE_WINDOW", site, st.minute(t0), f"planned work {st.ts[t0]:%H:%M}-{st.ts[min(t1, st.T - 1)]:%H:%M}")
    action = rng.choice(["upgrade", "lock"])
    rop_s = st.cfg.rop_min * 60
    if action == "upgrade":
        m = st.minute(t0) + rng.uniform(10, 60)
        st.change("SW_UPGRADE", du, m, "DU software 24.3.1 -> 24.3.2 (planned)")
        st.alarm("DU_RESTART", du, m + 1, m + 9, site=site)
        tr = int(m // st.cfg.rop_min)
        st.oos_manual[tr, sc] += min(rop_s, rng.uniform(360, 600))
    else:
        for i in rng.choice(sc, int(rng.integers(1, 4)), replace=False):
            m = st.minute(t0) + rng.uniform(5, 60)
            dur = rng.uniform(20, 60)
            st.change("CELL_LOCK", cells.cell_id[i], m, "planned")
            st.change("CELL_UNLOCK", cells.cell_id[i], m + dur, "")
            st.alarm("CELL_ADMIN_LOCKED", cells.cell_id[i], m, m + dur, site=site)
            a, b = int(m // st.cfg.rop_min), int((m + dur) // st.cfg.rop_min)
            for t in range(a, b + 1):
                lo, hi = max(m, st.minute(t)), min(m + dur, st.minute(t + 1))
                st.oos_manual[t, i] += max(0, hi - lo) * 60
                if hi - lo > st.cfg.rop_min / 2:
                    st.attract[t, i] = 0
    if rng.random() < .3:
        st.change("SITE_VISIT", site, st.minute(t0), "maintenance crew")
        st.alarm("DOOR_OPEN", site, st.minute(t0) + 2, st.minute(t1), site=site, force=True)
    _truth(st, "SVC-004", "process", site, "Site", t0, t1, [], action=action)


def rnx030(st, t0, t1, hub):
    """RNX-030 rain over a hub area (benign): a small DL SINR loss on the area's cells, logged as weather."""
    rng, topo, cells = st.rng, st.topo, st.topo.cells
    peak = rng.uniform(5, 30)
    x = np.linspace(-1.6, 1.6, t1 - t0)
    rain = peak * np.exp(-x ** 2)
    st.tel_series(f"AREA-{hub}", "ext.rain_rate_mmh", 0.0)[t0:t1] = rain.round(1)
    area_sites = list(topo.sites.site_id[topo.sites.hub_id == hub])
    idx = [i for i in topo.cells_of_sites(area_sites) if cells.band[i] == "n78"]
    st.dl_sinr_off[t0:t1, idx] -= (0.04 * rain)[:, None]
    for s in area_sites:
        st.rain_db.setdefault(s, np.zeros(st.T, np.float32))[t0:t1] += 0.45 * rain
    if rng.random() < .6:
        st.change("WEATHER", f"AREA-{hub}", st.minute(t0), f"rain, peak {peak:.0f} mm/h")
    _truth(st, "RNX-030", "benign", f"AREA-{hub}", "Area", t0, t1, [], peak_mmh=round(peak, 1))


PARAMS = ["a3-Offset 3 -> 2 dB", "timeToTrigger 320 -> 256 ms", "p0-NominalPUSCH -90 -> -92 dBm", "maxNrofUE 400 -> 420",
          "qRxLevMin -124 -> -122 dBm", "drx-InactivityTimer 100 -> 80 ms", "cellIndividualOffset 0 -> 1 dB",
          "inactivityTimer 10 -> 15 s"]


def benign_change(st, t, cell):
    """A harmless parameter change, SON action or neighbour change (change-log noise the agent must not blame)."""
    rng, cells = st.rng, st.topo.cells
    kind = rng.choice(["PARAM_CHANGE", "SON_ACTION", "NEIGHBOUR_CHANGE"], p=[.6, .25, .15])
    detail = {"PARAM_CHANGE": rng.choice(PARAMS), "SON_ACTION": rng.choice(["MLB offset +1 dB", "ANR added relation", "CCO tilt hold"]),
              "NEIGHBOUR_CHANGE": "relation added by ANR"}[kind]
    st.change(kind, cells.cell_id[cell], st.minute(t) + rng.uniform(0, st.cfg.rop_min), detail)


NOISE = [("RU_VSWR_MINOR", "ru", 2, 6), ("FH_LATE_PACKETS", "ru", 3, 12), ("RX_HIGH_RTWP", "cell", 3, 8),
         ("CELL_DEGRADED", "cell", 2, 5), ("SCTP_PATH_FAILURE", "cucp", 1, 3), ("IF_CRC_ERRORS", "link", 5, 20),
         ("PTP_SYNC_DEGRADED", "vran_site", 2, 10), ("HIGH_HUMIDITY", "site", 60, 180)]


def alarm_noise(st, t, cell):
    """A short random alarm (VSWR minor, late FH packets, CRC errors...): FM noise without a fault."""
    rng, topo, cells = st.rng, st.topo, st.topo.cells
    name, kind, lo, hi = NOISE[int(rng.integers(len(NOISE)))]
    c = cells.loc[cell]
    obj = {"ru": c.ru_id, "cell": c.cell_id, "cucp": c.cucp_id, "link": f"L-{c.site_id}", "site": c.site_id}.get(kind)
    if kind == "vran_site":
        vs = topo.sites.site_id[topo.sites.vran == 1].tolist()
        obj = vs[int(rng.integers(len(vs)))]
    m = st.minute(t) + rng.uniform(0, st.cfg.rop_min)
    st.alarm(name, obj, m, m + rng.uniform(lo, hi), site=c.site_id, force=True, note="noise")


def site_visit(st, t, site):
    """A routine site visit: a change-log entry and a door-open alarm, no fault."""
    rng = st.rng
    m = st.minute(t) + rng.uniform(0, 60)
    dur = rng.uniform(40, 180)
    st.change("SITE_VISIT", site, m, rng.choice(["preventive maintenance", "battery check", "HVAC filter", "survey"]))
    st.alarm("DOOR_OPEN", site, m + 2, m + dur, site=site, force=True)


# ====================================================================== scheduler
def schedule(st):
    """Place every incident and confounder of the config in time and space: no injected incident in the quiet
    days, at most one instance per object at a time (4 h apart), mechanism-specific object pools (GNSS sites, vRAN
    sites,
    fiber or microwave sites, hubs...) and hours. Also writes the background ducting forecast of every hub.
    """
    cfg, rng, topo, cells = st.cfg, st.rng, st.topo, st.topo.cells
    R = cfg.rops_per_day
    rh = R // 24
    q0 = cfg.quiet_days * R
    st.power_mode, st.soc, st.gap_sites, st.rain_db = {}, {}, {}, {}
    busy = {}

    def place(n, dur_h, key_of, choose, hours=None, tries=200):
        """Draw n (start, end, object) placements with durations in hours, optionally starting within given hours of a
        day, avoiding booked objects.
        """
        out = []
        for _ in range(n):
            for _ in range(tries):
                d = int(round(rng.uniform(*dur_h) * rh))
                if hours is None:
                    t0 = int(rng.integers(q0, cfg.T - 2))
                else:
                    day = int(rng.integers(cfg.quiet_days, cfg.days))
                    t0 = day * R + int(rng.uniform(*hours) * rh)
                t1 = min(t0 + max(d, 1), cfg.T)
                obj = choose()
                key = key_of(obj)
                if _free(st, busy, key, t0, t1, 4 * rh):
                    _book(busy, key, t0, t1)
                    out.append((t0, t1, obj))
                    break
        return out

    n78 = cells.index[cells.band == "n78"].to_numpy()
    n28 = cells.index[cells.band == "n28"].to_numpy()
    allc = cells.index.to_numpy()
    site_of = lambda i: cells.site_id[i]
    sites = topo.sites.site_id.to_numpy()
    parents = list(topo.children)
    inc = cfg.incidents
    # incidents
    for t0, t1, c in place(inc.get("RAN-003", 0), (12, 96), site_of, lambda: int(rng.choice(n78))):
        ran003(st, t0, t1, c)
    for t0, t1, c in place(inc.get("RAN-016", 0), (48, 192), site_of, lambda: int(rng.choice(n28))):
        ran016(st, t0, t1, c)
    for t0, t1, c in place(inc.get("RNX-001", 0), (4, 40), site_of, lambda: int(rng.choice(allc)), hours=(6, 20)):
        rnx001(st, t0, t1, c)
    pick_site = lambda: str(rng.choice(parents)) if rng.random() < .4 else str(rng.choice(sites))
    for t0, t1, s in place(inc.get("PWR-001", 0), (1, 10), lambda s: s, pick_site):
        pwr001(st, t0, t1, s)
    for t0, t1, s in place(inc.get("RNX-029", 0), (1, 10), lambda s: s, lambda: str(rng.choice(sites))):
        rnx029(st, t0, t1, s)
    # M3 mechanisms
    from .scenario_m3 import MECH
    S = topo.sites
    pools = {
        "cell": lambda: int(rng.choice(allc)),
        "site": lambda: str(rng.choice(sites)),
        "gnss_site": lambda: str(rng.choice(S.site_id[S.sync == "GNSS"].to_numpy())),
        "vran_site": lambda: str(rng.choice(S.site_id[S.vran == 1].to_numpy())),
        "fiber_site": lambda: str(rng.choice(S.site_id[S.link_medium == "fiber"].to_numpy())),
        "mw_site": lambda: str(rng.choice(S.site_id[S.link_medium == "microwave"].to_numpy())),
        "es_cell": lambda: int(rng.choice(cells.index[(cells.band == "n78") & cells.site_id.isin(S.site_id[S.has_n28 == 1])].to_numpy())),
        "hub": lambda: str(rng.choice(sorted(S.hub_id.unique()))),
    }
    for itype, (fn, kind, dur, hours) in MECH.items():
        n = inc.get(itype, 0)
        if not n:
            continue
        key = (lambda o: "area-" + o) if kind == "hub" else ((lambda o: site_of(o)) if "cell" in kind else (lambda o: o))
        for t0, t1, o in place(n, dur, key, pools[kind], hours=hours):
            fn(st, t0, t1, o)
    for h in sorted(topo.sites.hub_id.unique()):   # ducting forecast exists everywhere (low when nothing happens)
        d = st.tel_series(f"AREA-{h}", "ext.ducting_index", 0.0)
        r2 = np.random.default_rng(cfg.seed + 1000 + int(h[1:]))   # own stream: keeps older networks reproducible
        d[:] = np.maximum(d, np.clip(0.4 + 0.3 * np.sin(st.minute_of_day / 1440 * 2 * np.pi) + r2.normal(0, 0.1, st.T), 0, 1))
    # confounders
    con = cfg.confounders
    for t0, t1, c in place(con.get("RNX-025", 0), (3, 5), site_of, lambda: int(rng.choice(allc)), hours=(17, 20)):
        rnx025(st, t0, t1, c)
    for t0, t1, s in place(con.get("SVC-004", 0), (2.5, 4), lambda s: s, lambda: str(rng.choice(sites)), hours=(0.5, 1.5)):
        svc004(st, t0, t1, s)
    hubs = sorted(topo.sites.hub_id.unique())
    for t0, t1, h in place(con.get("RNX-030", 0), (2, 8), lambda h: "rain-" + h, lambda: str(rng.choice(hubs))):
        rnx030(st, t0, t1, h)
    for _ in range(con.get("benign_change", 0)):
        day = int(rng.integers(0, cfg.days))
        benign_change(st, day * R + int(rng.uniform(8, 18) * rh), int(rng.choice(allc)))
    for _ in range(con.get("alarm_noise", 0)):
        alarm_noise(st, int(rng.integers(0, cfg.T)), int(rng.choice(allc)))
    for _ in range(con.get("site_visit", 0)):
        day = int(rng.integers(0, cfg.days))
        site_visit(st, day * R + int(rng.uniform(8, 15) * rh), str(rng.choice(sites)))
