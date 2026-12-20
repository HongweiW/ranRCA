"""Infrastructure telemetry (long table, one sample per ROP) derived from the same latent state as the PM counters.

Samples are missing whenever the management path is down or the site has no power: telemetry shares the OSS path.

Role in ranRCA: telemetry.parquet, the non-PM evidence the harness's case view and the cards use for power,
environment, transport, sync, compute and data-observability questions (e.g. battery SOC during PWR-001, sync.state
during RAN-010, obs.pm_file_received telling a data gap from an outage).
"""
import numpy as np
import pandas as pd

from .counters import dc_voltage


def build(st, gen):
    """Build the long telemetry table: per site power (AC, DC bus, battery, rectifiers, generator), environment
    (temperatures, HVAC, humidity, door), its transport link (utilisation, latency, loss, state, microwave RSL and
    modulation), sync (satellites, time error, state) and observability flags; per compute node CPU, memory and L1
    load.
    Samples of a site are dropped while it is unreachable, except hub-side transport readings.
    """
    topo, rng, T = st.topo, st.rng, st.T
    num, txt = st.tel, {}
    rng2 = np.random.default_rng(st.cfg.seed + 2000)   # own stream for series added in M3 (older networks stay identical)
    for si, s in enumerate(topo.sites.itertuples()):
        site = s.site_id
        sc = topo.site_cells[site]
        mode = st.power_mode.get(site, np.array(["mains"] * T, dtype=object))
        soc = st.soc.get(site, np.ones(T, np.float32))
        load = 900 + gen.ru_power[:, sc].sum(1)
        load = np.where(mode == "off", 0, load)
        ac = np.where(np.isin(mode, ["battery", "off", "generator"]), 0.0, 230 + rng.normal(0, 1.5, T))
        num[(site, "pwr.ac_input_voltage")] = ac
        num[(site, "pwr.dc_bus_voltage")] = dc_voltage(mode, soc) + rng.normal(0, 0.05, T)
        num[(site, "pwr.battery_soc_pct")] = 100 * soc
        cur = np.where(mode == "battery", -load / 48, np.where(mode == "recharge", 15.0, 0.3))
        num[(site, "pwr.battery_current")] = cur + rng.normal(0, 0.2, T)
        num[(site, "pwr.site_load_w")] = load * rng.lognormal(0, 0.01, T)
        nrect = np.maximum(3 - st.rect_lost[:, si], 0)
        num[(site, "pwr.rectifier_ok_count")] = np.where(np.isin(mode, ["battery", "off"]), 0, nrect).astype(float)
        num[(site, "pwr.rectifier_load_pct")] = np.where(np.isin(mode, ["battery", "off"]), 0, np.minimum(load / (np.maximum(nrect, 0.5) * 3000) * 100 + (cur > 1) * 20, 100))
        tout = st.outdoor + st.site_toff[si]
        num[(site, "env.outdoor_temp")] = tout + rng.normal(0, 0.2, T)
        num[(site, "env.shelter_temp")] = np.where(mode == "off", tout + 4, 24 + 0.0008 * load) + st.temp_add[:, si] + rng.normal(0, 0.3, T)
        num[(site, "env.hvac_power_w")] = np.where(st.hvac_fault[:, si] | (mode == "off"), 0.0, 600 + 300 * np.sin(st.minute_of_day / 1440 * 6.28) + rng2.normal(0, 40, T))
        num[(site, "env.humidity_pct")] = np.clip(70 + 10 * np.cos((st.minute_of_day / 1440) * 2 * np.pi) + rng.normal(0, 2, T), 30, 99)
        num[(site, "pwr.battery_temp")] = 22 + 0.02 * np.abs(cur) + rng.normal(0, 0.2, T)
        txt[(site, "env.hvac_state")] = np.where(st.hvac_fault[:, si], "fault", np.where(mode == "off", "off", np.where(mode == "battery", "eco", "cooling")))
        door = np.array(["closed"] * T, dtype=object)
        for a in st.fm:
            if a["alarm"] == "DOOR_OPEN" and a["object_id"] == site:
                t0 = int(a["raised_min"] // st.cfg.rop_min)
                t1 = int((a["cleared_min"] or a["raised_min"] + 60) // st.cfg.rop_min) + 1
                door[t0:t1] = "open"
        txt[(site, "env.door_state")] = door
        if s.has_generator:
            gen_state = np.array(["standby"] * T, dtype=object)
            gen_state[mode == "generator"] = "running"
            for r in st.truth:
                if r["incident"] == "PWR-001" and r["object_id"] == site and r["notes"]["generator"] == "failed":
                    a = int(r["start_min"] // st.cfg.rop_min)
                    gen_state[a:int(r["end_min"] // st.cfg.rop_min)] = "fault"
            txt[(site, "pwr.generator_state")] = gen_state
            fuel = 90 - np.cumsum(mode == "generator") * 0.6
            num[(site, "pwr.generator_fuel_pct")] = fuel
        # transport
        link = topo.links.iloc[si]
        rain = st.rain_db.get(site, np.zeros(T, np.float32))
        up = mode != "off"
        num[(link.link_id, "trn.link_util_pct")] = np.where(up, 100 * gen.vol_dl[:, sc].sum(1) / 900 / link.capacity_mbps + 1, 0)
        num[(link.link_id, "trn.latency_ms")] = np.where(up, (1.2 if link.medium == "fiber" else 2.0) + rng.normal(0, 0.05, T), np.nan)
        up = up & (st.trn_loss[:, si] < 100)
        num[(link.link_id, "trn.packet_loss_pct")] = np.where(up, np.abs(rng.normal(0, 0.002, T)) + st.trn_loss[:, si], np.nan)
        txt[(link.link_id, "trn.link_state")] = np.where(up, "up", "down")
        if link.medium == "microwave":
            fade = rain + st.mw_fade_db[:, si]
            num[(link.link_id, "trn.mw_rsl_dbm")] = -42 - fade + rng.normal(0, 0.3, T)
            num[(link.link_id, "trn.mw_modulation")] = np.where(fade > 26, 16, np.where(fade > 18, 256, np.where(fade > 10, 1024, 4096))).astype(float)
        # sync
        if s.sync == "GNSS":
            sats = np.round(np.clip(11 + rng.normal(0, 1.5, T), 5, 16))
            if site in st.sync_txt:
                sats = np.where(st.sync_txt[site] != "locked", 0, sats)
            num[(site, "sync.gnss_satellites")] = sats
        num[(site, "sync.time_error_ns")] = np.abs(rng.normal(0, 25 if s.sync == "GNSS" else 40, T)) + st.sync_err_ns[:, si]
        txt[(site, "sync.state")] = st.sync_txt.get(site, np.array(["locked"] * T, dtype=object))
        # observability
        gap = st.gap_sites.get(site, np.zeros(T, bool))
        num[(site, "obs.pm_file_received")] = (~(gap | st.site_power_off[:, si])).astype(float)
        num[(site, "obs.mgmt_link_up")] = (~(st.site_mgmt_down[:, si] | st.site_power_off[:, si])).astype(float)
    # compute nodes (vRAN edge clusters)
    for node in sorted({h for h in topo.sites.host_node if h}):
        num[(node, "cmp.node_cpu_pct")] = np.minimum(35 + 10 * gen.util_dl.mean(1) + st.node_cpu_add.get(node, 0) + rng.normal(0, 1.5, T), 100)
        num[(node, "cmp.node_mem_pct")] = 52 + rng.normal(0, 0.5, T)
        num[(node, "cmp.vdu_l1_core_util_pct")] = np.minimum(40 + 35 * gen.util_dl.mean(1) + 1.2 * st.node_cpu_add.get(node, 0) + rng.normal(0, 2, T), 100)
        num[(node, "cmp.node_ready")] = np.ones(T)
    # assemble; samples are lost when the OSS cannot reach the object
    rows = []
    obj_site = {}
    for si, s in enumerate(topo.sites.itertuples()):
        obj_site[s.site_id] = si
        obj_site[topo.links.link_id[si]] = si
    for (obj, ser), v in list(num.items()) + list(txt.items()):
        isnum = (obj, ser) in num
        keep = np.ones(T, bool)
        if obj in obj_site and not ser.startswith("obs."):
            j = obj_site[obj]
            keep = ~(st.site_mgmt_down[:, j] | st.site_power_off[:, j])
            if ser.startswith("trn.") and obj.startswith("L-"):
                keep = np.ones(T, bool)   # transport telemetry comes from the hub-side router
        v = np.asarray(v)
        if isnum:
            keep &= ~np.isnan(v.astype(float))
        tt = np.nonzero(keep)[0]
        rows.append(pd.DataFrame({"ts": st.ts[tt], "object_id": obj, "series": ser,
                                  "value": v[tt].astype(np.float32) if isnum else np.float32(np.nan),
                                  "text": None if isnum else v[tt].astype(str)}))
    return pd.concat(rows, ignore_index=True).sort_values(["ts", "object_id", "series"], kind="stable")
