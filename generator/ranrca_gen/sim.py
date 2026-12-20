"""Latent state of the simulated network, baseline demand, and the event / truth recorders.

Role in ranRCA: the hidden physics of the synthetic network. Scenario functions (scenario.py, scenario_m3.py)
write faults into the latent arrays of State (interference, outages, power, sync...), and counters.py / telemetry.py
draw the observable data from them. Nothing here is visible to the harness except through those outputs, which keeps
truth separate from evidence.
"""
import numpy as np
import pandas as pd

from . import dictionary as dic

# Hourly demand profiles (share of busy hour). Business areas peak in office hours, residential in the evening.
BUS_WD = [.08, .05, .04, .04, .05, .10, .25, .50, .80, .95, 1.0, 1.0, .95, .95, .95, .90, .85, .75, .55, .45, .40, .30, .20, .12]
RES_WD = [.20, .12, .08, .06, .06, .10, .25, .45, .50, .45, .45, .50, .55, .50, .50, .55, .65, .80, .92, 1.0, 1.0, .92, .70, .40]
BUS_WE = [.10, .07, .05, .04, .04, .06, .10, .18, .28, .38, .45, .50, .52, .50, .48, .45, .42, .40, .38, .35, .30, .25, .18, .12]
RES_WE = [.30, .20, .12, .08, .06, .07, .12, .25, .45, .60, .70, .78, .80, .78, .75, .75, .78, .85, .92, .98, 1.0, .92, .75, .50]


def _interp(hourly, minutes_of_day):
    """Hourly profile values interpolated to each ROP's minute of day (profile points sit at half past each hour)."""
    h = np.asarray(hourly + hourly[:1])
    x = minutes_of_day / 60.0 - 0.5
    i = np.floor(x).astype(int) % 24
    f = x - np.floor(x)
    return h[i] * (1 - f) + h[(i + 1) % 24] * f


class State:
    """The latent [T, C] (per ROP and cell) and [T, sites] arrays every mechanism writes into, plus the FM, change
    log, telemetry and truth recorders. All arrays start at their healthy value; a fault changes them only in its
    window.
    """
    def __init__(self, cfg, topo, rng):
        self.cfg, self.topo, self.rng = cfg, topo, rng
        T, C = cfg.T, topo.C
        self.T, self.C = T, C
        self.ts = pd.date_range(cfg.start, periods=T, freq=f"{cfg.rop_min}min")
        mod = (np.arange(T) * cfg.rop_min) % (24 * 60)
        self.minute_of_day = mod
        self.hour = mod // 60
        self.day = np.arange(T) // cfg.rops_per_day
        hol = set(pd.to_datetime(cfg.holidays).date)
        self.weekend = np.array([(d.weekday() >= 5) or (d.date() in hol) for d in self.ts])
        f32 = np.float32
        self.demand = np.zeros((T, C), f32)
        self.attract = np.ones((T, C), f32)
        self.ul_mult = np.ones((T, C), f32)
        self.dl_sinr_off = np.zeros((T, C), f32)
        self.inr = np.zeros((T, C, 10), f32)          # external interference-to-noise per PRB group (linear)
        self.inr_gp = np.zeros((T, C), f32)           # external INR in the guard period (TDD)
        self.branch_inr = np.zeros((T, C, 4), f32)    # extra INR per RX branch (e.g. PIM on one feeder)
        self.tx_drop_db = np.zeros((T, C), f32)
        self.oos_auto = np.zeros((T, C), f32)         # seconds out of service by fault
        self.oos_manual = np.zeros((T, C), f32)       # seconds locked (planned)
        self.es_sleep = np.zeros((T, C), f32)         # seconds asleep by energy saving
        self.ho_dead_share = np.zeros((T, C), f32)    # share of a cell's HOs aimed at a neighbour that accepts none
        self.ho_target_dead = np.zeros((T, C), bool)  # accepts HO preparation but never completes access
        # M3 latent state (all zero when no fault)
        self.ul_sinr_off = np.zeros((T, C), f32)      # UL SINR offset (RX path loss, power control)
        self.branch_loss_db = np.zeros((T, C, 4), f32)  # RX branch attenuation (dead or weak branch)
        self.phr_off = np.zeros((T, C), f32)          # UE power-headroom offset (power control)
        self.vswr_add = np.zeros((T, C), f32)         # VSWR increase on branch 0
        self.sym_inr = np.zeros((T, C), f32)          # remote interference on the first UL symbols (linear INR)
        self.thp_mult = np.ones((T, C), f32)          # user-plane throughput factor (backhaul limits, losses)
        self.ul_bler_add = np.zeros((T, C), f32)      # extra UL BLER from processing / fronthaul faults
        self.fh_loss = np.zeros((T, C), f32)          # fronthaul lost packets per ROP
        self.es_wakefail = np.zeros((T, C), f32)      # energy-saving wake-up failures
        self.pm_cell = np.ones((T, C), bool)
        self.pm_node = {n: np.ones(T, bool) for n in topo.nodes.node_id}
        nS = len(topo.sites)
        self.site_power_off = np.zeros((T, nS), bool)  # site without power (nothing raised, nothing delivered)
        self.site_mgmt_down = np.zeros((T, nS), bool)  # management path down (alarms not delivered)
        self.temp_add = np.zeros((T, nS), f32)         # shelter temperature rise (HVAC fault)
        self.hvac_fault = np.zeros((T, nS), bool)
        self.rect_lost = np.zeros((T, nS), f32)        # failed rectifier modules
        self.trn_loss = np.zeros((T, nS), f32)         # transport packet loss (%) on the site link
        self.mw_fade_db = np.zeros((T, nS), f32)       # extra microwave fade (misalignment, obstruction)
        self.sync_err_ns = np.zeros((T, nS), f32)      # extra time error (sync loss)
        self.sync_txt = {}                             # site -> array of sync.state text
        self.du_overload = {}                          # du_id -> array[T] extra L1 load (0..1)
        self.node_cpu_add = {}                         # compute node -> array[T] extra CPU %
        self.dynamic = []                              # load-dependent effects applied after the load is known
        self.fm, self.changes, self.truth = [], [], []
        self.tel = {}                                  # (object, series) -> np.ndarray [T] (float) or list (text)
        self.alarm_missed = 0
        # weather baseline: November, mild; region outdoor temperature with a daily cycle, site offsets
        self.outdoor = (9 + 4 * np.sin((self.minute_of_day / 1440 - 0.375) * 2 * np.pi)
                        + rng.normal(0, 1.5, cfg.days)[self.day]).astype(np.float32)
        self.site_toff = rng.normal(0, 0.8, len(topo.sites)).astype(np.float32)
        self._iid = 0

    # ------------------------------------------------------------------ helpers
    def t_of(self, day, hour, minute=0):
        """ROP index of a day / hour / minute."""
        return int((day * 24 * 60 + hour * 60 + minute) // self.cfg.rop_min)

    def minute(self, t):
        """Minutes from the start of a ROP index."""
        return t * self.cfg.rop_min

    def new_iid(self, kind):
        """Next truth instance id, e.g. RAN-003-007."""
        self._iid += 1
        return f"{kind}-{self._iid:03d}"

    def site_i(self, site):
        """Row index of a site in the per-site arrays."""
        return self.topo.sidx[site]

    def delivered(self, site, minute):
        """Can an alarm raised at the site at this minute reach the OSS?"""
        if site is None:
            return True
        t = min(int(minute // self.cfg.rop_min), self.T - 1)
        i = self.site_i(site)
        return not (self.site_power_off[t, i] or self.site_mgmt_down[t, i])

    def alarm(self, name, obj, start_min, end_min=None, site=None, force=False, note=""):
        """Raise an alarm subject to dictionary reliability, delay and delivery. Returns True if raised."""
        if not force and self.rng.random() > dic.alarm_reliability(name):
            self.alarm_missed += 1
            return False
        raised = start_min + dic.alarm_delay_minutes(name, self.rng)
        if raised >= self.T * self.cfg.rop_min or (end_min is not None and raised >= end_min):
            return False
        if not self.delivered(site, raised):
            return False
        cleared = None if end_min is None or end_min >= self.T * self.cfg.rop_min else end_min + self.rng.uniform(0, 2)
        self.fm.append(dict(raised_min=raised, cleared_min=cleared, object_id=obj, alarm=name,
                            severity=dic.alarm_severity(name), note=note))
        return True

    def change(self, ctype, obj, minute, detail=""):
        """Log a change-log entry (type must exist in the dictionary)."""
        assert ctype in dic.change_types(), ctype
        self.changes.append(dict(minute=minute, object_id=obj, change_type=ctype, detail=detail))

    def tel_series(self, obj, series, fill=np.nan):
        """The [T] telemetry array of an object and series, created on first use (series must exist in the dictionary).
        """
        assert series in dic.telemetry(), series
        k = (obj, series)
        if k not in self.tel:
            self.tel[k] = np.full(self.T, fill, np.float32)
        return self.tel[k]


def baseline_demand(st):
    """Healthy users per ROP and cell: business / residential daily profiles (weekday, weekend and holiday) mixed
    per cell, with day-to-day and ROP-to-ROP lognormal noise and a slight upward trend.
    """
    cfg, cells, rng = st.cfg, st.topo.cells, st.rng
    mod = st.minute_of_day.astype(float)
    wd_b, wd_r, we_b, we_r = (_interp(p, mod) for p in (BUS_WD, RES_WD, BUS_WE, RES_WE))
    bus = np.where(st.weekend, we_b, wd_b)[:, None]
    res = np.where(st.weekend, we_r, wd_r)[:, None]
    mix = cells.business_mix.to_numpy()[None, :]
    prof = mix * bus + (1 - mix) * res
    daily = rng.lognormal(0, 0.06, (cfg.days, st.C))[st.day]
    ropn = rng.lognormal(0, 0.08, (st.T, st.C))
    trend = (1 + 0.002 * st.day)[:, None]
    st.demand[:] = np.maximum(cells.busy_users.to_numpy()[None, :] * prof * daily * ropn * trend, 0.3)


def energy_saving(st):
    """Capacity layer (n78) at sites with an n28 coverage layer sleeps at night when its load is low (benign)."""
    cells = st.topo.cells
    cap = cells.index[(cells.band == "n78") & cells.site_id.isin(st.topo.sites.site_id[st.topo.sites.has_n28 == 1])]
    night = (st.hour >= 1) & (st.hour < 5)
    for c in cap:
        low = night & (st.demand[:, c] < 0.25 * cells.busy_users[c])
        st.es_sleep[low, c] = st.cfg.rop_min * 60
        st.attract[low, c] = np.minimum(st.attract[low, c], 0.0)


def redistribute(st, absorb_eff=0.85):
    """Users of a cell that takes no UEs move to its neighbours by neighbour weight x their attractiveness."""
    W = st.topo.W
    served = st.demand * st.attract
    absorbed = np.zeros_like(served)
    lost_users = np.zeros(st.T, np.float32)
    rows = np.where((st.attract < 1).any(axis=1))[0]
    for t in rows:
        a = st.attract[t]
        lost = st.demand[t] * (1 - a)
        Wt = W * a[None, :]
        rs = Wt.sum(axis=1, keepdims=True)
        share = np.divide(Wt, rs, out=np.zeros_like(Wt), where=rs > 0)
        moved = (lost[:, None] * share).sum(axis=0) * absorb_eff
        absorbed[t] = moved
        lost_users[t] = lost.sum() - moved.sum()
    st.served = served + absorbed
    st.absorbed_frac = np.divide(absorbed, st.served, out=np.zeros_like(absorbed), where=st.served > 0)
    st.lost_users = lost_users
