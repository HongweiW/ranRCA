"""Network-wide detector: scan every cell for KPI deviations, missing PM and lasting alarms, and cluster them into
cases (one case = one suspected incident with its spatial and time extent). This is the trigger that the demo's
incident_classifier.py did with four alarm rules; here it only says *where and when* something is off. *What* it is,
is decided later by the agent.

Role in ranRCA: step one of every run. eval/run_eval.py, ui/server.py and ranrca.api.scan call scan(); each Case
it returns is diagnosed separately by the agent (harness/agent.py) and later linked to earlier cases
(harness/linking.py). Case ids (C000...) are in onset order and must stay stable: saved runs, the UI and the offline
tools (regroup, reexplain) match results to cases by id and onset. A fault the detector misses can never be
diagnosed, so its recall is reported apart (detected faults).

Layout: Event / Case -> run finding -> per-cell episodes -> KPI flags -> scan (KPI, PM-gap and alarm events) ->
adjacency, fronts and clustering into cases (with the transient, MINOR-alarm and low-priority rules).
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import kpi as K
from .features import Z_ANOM

MIN_ROPS = 3            # an event needs 3 anomalous ROPs (each held for 2 consecutive ROPs)
GAP_ROPS = 2            # runs separated by up to 2 quiet ROPs are one event
ONSET_TOL = pd.Timedelta("2h")
EPISODE_GAP_ROPS = 72   # 18 h
EARLY = pd.Timedelta("12h")
ALARM_MIN = pd.Timedelta("15min")
SKIP_ALARMS = {"CELL_ADMIN_LOCKED", "DOOR_OPEN"}   # operator actions and visits, not triggers on their own


@dataclass
class Event:
    """One anomaly on one object: a KPI episode of a cell, a PM gap of cells or a site, or a lasting alarm."""
    kind: str                 # kpi | pm_missing | alarm
    obj: str                  # cell or site
    site: str
    t0: pd.Timestamp
    t1: pd.Timestamp
    items: dict = field(default_factory=dict)   # name -> ROP count or alarm name


@dataclass
class Case:
    """One suspected incident: its window, sites, anomalous cells (most anomalous first) and the events it was built
    from. priority is set by cluster(); to_dict() is what saved runs and the UI store.
    """
    cid: str
    t0: pd.Timestamp
    t1: pd.Timestamp
    sites: list
    cells: list               # anomalous cells, most anomalous first
    events: list
    priority: str = "normal"  # "low": one cell, KPIs only, short (user decision 2026-12-20: open it, at low priority)
    priority_reason: str = ""

    def to_dict(self):
        """JSON-safe form, stored in every saved run so the UI and offline tools can rebuild the case list."""
        return {"cid": self.cid, "t0": str(self.t0), "t1": str(self.t1), "sites": self.sites, "cells": self.cells,
                "priority": self.priority, "priority_reason": self.priority_reason,
                "events": [{"kind": e.kind, "obj": e.obj, "t0": str(e.t0), "t1": str(e.t1), "items": e.items}
                           for e in self.events]}


def _runs(mask, ts):
    """Contiguous True runs (allowing GAP_ROPS gaps) of at least MIN_ROPS True ROPs -> [(i0, i1_inclusive, n_true)]."""
    idx = np.flatnonzero(mask)
    if len(idx) == 0:
        return []
    out, s, last, n = [], idx[0], idx[0], 1
    for i in idx[1:]:
        if i - last <= GAP_ROPS + 1:
            last, n = i, n + 1
        else:
            out.append((s, last, n))
            s, last, n = i, i, 1
    out.append((s, last, n))
    return [r for r in out if r[2] >= MIN_ROPS]


def _episodes(runs, items_of, max_gap=EPISODE_GAP_ROPS):
    """Merge runs of one cell that recur within max_gap ROPs and show the same main items (a fault that shows every
    busy hour is one episode; a different anomaly on the same cell the next day is not)."""
    out = []
    for r in runs:
        it = items_of(r)
        main = {k for k, v in it.items() if v >= 0.5 * max(it.values())}
        if out and r[0] - out[-1][0][1] <= max_gap and main & out[-1][1]:
            (a, b, n), m = out[-1]
            out[-1] = ((a, r[1], n + r[2]), m | main)
        else:
            out.append((r, main))
    return [r for r, _ in out]


def kpi_flags(store, base, start):
    """name -> bool DataFrame (ts x cell) of ROPs that deviate in the bad direction, held for 2 ROPs."""
    flags = {}
    for name in K.DETECT:
        w, med, spr = base.kpi(name)
        z = (w - med) / spr
        bad = K.SPEC[name][1]
        f = z > Z_ANOM if bad == "up" else (z < -Z_ANOM if bad == "down" else z.abs() > Z_ANOM + 0.5)
        if name in K.VOLUME_GATE:
            vcol, vmin = K.VOLUME_GATE[name]
            f &= base.wide(vcol) >= vmin
        if name in K.REL_GATE:
            f &= (w - med).abs() >= K.REL_GATE[name] * med.abs()
        f = f & (f.shift(1, fill_value=False) | f.shift(-1, fill_value=False))
        f.loc[f.index < start] = False
        flags[name] = f
    return flags


def scan(store, base, start=None):
    """Find every case in a network. The first quiet_days (7) only build baselines and open nothing. Events:
    KPI episodes per cell (kpi_flags over kpi.DETECT), PM gaps (2+ consecutive missing ROPs per cell), and alarms that
    last 15 min or more (not WARNING, not operator actions). cluster() turns them into cases.
    """
    start = start or store.start + pd.Timedelta(days=store.manifest["config"].get("quiet_days", 7))
    ts = store.ts_all
    events = []
    flags = kpi_flags(store, base, start)
    pres = store.presence
    for cell in store.cells.cell_id:
        anyf = np.zeros(len(ts), bool)
        for f in flags.values():
            anyf |= f[cell].reindex(ts, fill_value=False).to_numpy()
        cols = {n: f[cell].reindex(ts, fill_value=False).to_numpy() for n, f in flags.items()}

        def items_of(r, cols=cols):
            return {n: int(v[r[0]:r[1] + 1].sum()) for n, v in cols.items() if v[r[0]:r[1] + 1].any()}

        for i0, i1, _ in _episodes(_runs(anyf, ts), items_of):
            items = items_of((i0, i1))
            events.append(Event("kpi", cell, store.cell_site[cell], ts[i0], ts[i1] + store.rop, items))
    # missing PM: a cell that delivered rows before but not now (outage or collection failure; not decided here)
    miss = ~pres.to_numpy()
    miss[ts < start] = False
    for site, cells in store.site_cells.items():
        cols = [store.cells.cell_id.tolist().index(c) for c in cells]
        m = miss[:, cols]
        # a gap counts only where a cell misses 2 consecutive ROPs: scattered single lost rows (collector hiccups)
        # are not an event (3 % random row loss opened 229 cases on net2-lossy)
        prev = np.vstack([np.zeros((1, m.shape[1]), bool), m[:-1]])
        nxt = np.vstack([m[1:], np.zeros((1, m.shape[1]), bool)])
        m = m & (prev | nxt)
        for i0, i1, n in _runs(m.any(axis=1), ts):
            who = [c for c, j in zip(cells, cols) if m[i0:i1 + 1, cells.index(c)].any()]
            obj = site if len(who) == len(cells) else who[0]
            events.append(Event("pm_missing", obj, site, ts[i0], ts[i1] + store.rop, {"cells_missing": len(who)}))
    # lasting alarms
    fm = store.fm
    end = ts[-1] + store.rop
    for _, a in fm.iterrows():
        if a.alarm in SKIP_ALARMS or a.severity == "WARNING" or a.raised < start:
            continue
        cl = a.cleared if pd.notna(a.cleared) else end
        if cl - a.raised < ALARM_MIN:
            continue
        site = store.site_of(a.object_id)
        if site is None:
            continue
        events.append(Event("alarm", a.object_id, site, a.raised.floor("15min"), cl, {a.alarm: 1}))
    return cluster(store, events)


def _adjacent_sites(store):
    """Site -> set of sites that are neighbours by cell relations or by the microwave chain (parent site)."""
    adj = {s: {s} for s in store.site_info.index}
    n = store.nbrs
    for a, b in zip(n.cell_id.map(store.cell_site), n.nbr_id.map(store.cell_site)):
        adj[a].add(b)
        adj[b].add(a)
    for s, p in store.sites[["site_id", "parent_site"]].itertuples(index=False):
        if p:
            adj[s].add(p)
            adj[p].add(s)
    return adj


TRAFFIC_ITEMS = {"cell_availability", "RRC.ConnMean", "traffic_share_vs_neighbours", "cells_missing"}
OUTAGE_ALARMS = {"AC_MAINS_FAIL", "BATTERY_DISCHARGING", "DC_LOW_VOLTAGE", "CELL_OUT_OF_SERVICE", "GNB_NE_UNREACHABLE",
                 "LINK_DOWN", "DU_HW_FAULT", "RU_LINK_LOST", "F1_LINK_DOWN", "DU_RESTART"}


def _displaces(e):
    """Can this event push traffic or failures onto neighbours (so that their later anomalies are its cascade)?
    Traffic loss must be a main item of the event, not an incidental one."""
    if set(e.items) & OUTAGE_ALARMS:
        return True
    tr = [v for k, v in e.items.items() if k in TRAFFIC_ITEMS and isinstance(v, int)]
    top = max([v for v in e.items.values() if isinstance(v, int)] or [0])
    return bool(tr) and max(tr) >= 0.5 * top


FRONT_SITES = 4
MINOR_ALONE = pd.Timedelta("4h")
TRANSIENT = pd.Timedelta("2h")
LOW_PRIORITY = pd.Timedelta("4h")


def _cell_of(obj):
    return obj[3:] if obj.startswith("RU-") else obj


def _minor(e):
    from .dictionary import alarms
    return all(alarms().get(a, {}).get("severity", "MAJOR") in ("MINOR", "WARNING") for a in e.items)

FRONT_REPEAT = pd.Timedelta("30h")


def _main_item(e):
    """The item that fired in most ROPs of an event (its main anomaly); the event kind for alarms."""
    ints = {k: v for k, v in e.items.items() if isinstance(v, int)}
    return max(ints, key=ints.get) if ints else e.kind


def _fronts(events, order, hub):
    """Front id per event (None if local). A front: KPI or PM-gap events of one hub with the same main item, starting
    within an hour of each other, on at least FRONT_SITES sites (ducting, rain, collector gaps)."""
    front, starts = [None] * len(events), {}
    for a, i in enumerate(order):
        ei = events[i]
        if ei.kind not in ("kpi", "pm_missing") or front[i] is not None:
            continue
        mi = _main_item(ei)
        grp = [i]
        for j in order[a + 1:]:
            ej = events[j]
            if ej.t0 - ei.t0 > pd.Timedelta("1h"):
                break
            if ej.kind == ei.kind and hub[ej.site] == hub[ei.site] and _main_item(ej) == mi and front[j] is None:
                grp.append(j)
        if len({events[k].site for k in grp}) >= FRONT_SITES:
            fid = f"{hub[ei.site]}:{ei.kind}:{i}"
            for f0, (h0, k0, t0) in starts.items():     # the same front coming back (next night, next shower)
                if h0 == hub[ei.site] and k0 == ei.kind and ei.t0 - t0 <= FRONT_REPEAT:
                    fid = f0
            starts[fid] = (hub[ei.site], ei.kind, ei.t0)
            for k in grp:
                front[k] = fid
    return front


def cluster(store, events):
    """Union events that are on the same or adjacent sites and start together, or where one starts inside the other
    on the same site, or that are site-wide PM gaps of one hub starting together (collector failure).

    Union-find over the events in onset order, then per group: drop one-cell KPI transients under 2 h and
    short MINOR-only alarms, rank the cells (an alarmed or silent site outranks a busy neighbour), and set low
    priority
    for a one-cell KPI-only case under 4 h (user decision 2026-12-20). Area-wide fronts stay apart from local faults.
    """
    adj = _adjacent_sites(store)
    hub = store.site_info["hub_id"].to_dict()
    n = len(events)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    order = sorted(range(n), key=lambda i: events[i].t0)
    front = _fronts(events, order, hub)
    for a_i, i in enumerate(order):
        ei = events[i]
        for j in order[a_i + 1:]:
            ej = events[j]
            if ej.t0 - ei.t0 > pd.Timedelta("3D"):
                break
            close = abs(ej.t0 - ei.t0) <= ONSET_TOL
            inside = ei.t0 <= ej.t0 <= min(ei.t1, ei.t0 + EARLY)   # starts while i is young: likely its cascade
            near = ej.site in adj[ei.site]
            gaps = ei.kind == ej.kind == "pm_missing" and hub[ei.site] == hub[ej.site] and abs(ej.t0 - ei.t0) <= pd.Timedelta("30min")
            same_obj = _cell_of(ei.obj) == _cell_of(ej.obj) and ei.t0 <= ej.t0 <= ei.t1   # an RU is its cell
            if front[i] != front[j]:         # an area-wide front and a local fault stay apart
                link = same_obj and ei.items.keys() & ej.items.keys()
            elif front[i] is not None:       # the front itself: one case per front
                link = front[i] == front[j]
            else:
                link = (near and (close or (inside and _displaces(ei)))) or gaps or same_obj
            if link:
                parent[find(j)] = find(i)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(events[i])
    cases = []
    for evs in groups.values():
        if all(e.kind == "kpi" for e in evs) and len({e.obj for e in evs}) == 1 and \
                max(e.t1 for e in evs) - min(e.t0 for e in evs) < TRANSIENT:
            continue      # one cell, KPIs only, under 2 h, no alarm or gap: a transient, not a case
        if all(e.kind == "alarm" for e in evs) and all(_minor(e) for e in evs) and \
                max(e.t1 - e.t0 for e in evs) < MINOR_ALONE:
            continue      # short MINOR alarms with no KPI impact: no case of their own (they join KPI cases)
        score = {}
        for e in evs:
            obj = e.obj[3:] if e.obj.startswith("RU-") else e.obj     # an RU alarm names its cell
            if obj in store.cell_site:
                targets, w = [obj], (sum(v for v in e.items.values() if isinstance(v, int)) if e.kind == "kpi" else 20)
            elif e.kind == "pm_missing" or (e.kind == "alarm" and not _minor(e)):
                # a site that lost PM or raised a MAJOR alarm is more likely the origin than a busy neighbour
                targets, w = store.site_cells.get(e.site, []), 60
            else:
                targets, w = store.site_cells.get(e.site, []), 3
            for c in targets:
                score[c] = score.get(c, 0) + w
        cells = sorted(score, key=lambda c: -score[c])
        t0, t1 = min(e.t0 for e in evs), max(e.t1 for e in evs)
        sites = sorted({e.site for e in evs})
        case = Case("", t0, t1, sites, cells, sorted(evs, key=lambda e: e.t0))
        if all(e.kind == "kpi" for e in evs) and len({e.obj for e in evs}) == 1 and t1 - t0 < LOW_PRIORITY:
            # one cell, KPIs only, 2-4 h, no alarm, gap or neighbour: could be traffic noise; opened, but at low
            # priority (net1's two remaining false alarms were of this kind)
            case.priority = "low"
            case.priority_reason = (f"one cell ({evs[0].obj}), KPI deviation only for "
                                    f"{(t1 - t0).total_seconds() / 3600:.1f} h, no alarm, no neighbour affected")
        cases.append(case)
    cases.sort(key=lambda c: c.t0)
    for k, c in enumerate(cases):
        c.cid = f"C{k:03d}"
    return cases
