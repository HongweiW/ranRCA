"""Read-only access to one generated (or real) network: topology, KPIs per cell and ROP, node PM, FM, change log,
telemetry. KPIs are computed once from pm_cell and cached under <net>/cache/.

The store only fetches and reshapes data. Interpretation lives in the cards.

Role in ranRCA: the bottom of the data path. Every later step (detector, baselines, case view, grouping, the
UI's charts) reads the network through a NetStore, so the same harness runs on the generator's networks and on any
real data written in the same layout (topology/, pm_cell, pm_node, fm, changes, telemetry parquet). Without it each
tool would parse files on its own.

Layout: loading and topology tables -> cached KPI / telemetry tables -> topology helpers -> series access.
"""
import json
from functools import cached_property
from pathlib import Path

import numpy as np
import pandas as pd

from . import kpi as K


class NetStore:
    """One network on disk, loaded once and shared by every tool of a run (eval, UI, ranrca.api)."""
    def __init__(self, path):
        """Load the manifest (ROP length, start, days), the topology tables, FM and the change log.
        PM and telemetry are large and load lazily through the cached properties below. Builds the cell -> site and
        site -> cells maps used everywhere.
        """
        self.path = Path(path)
        self.manifest = json.loads((self.path / "manifest.json").read_text())
        cfg = self.manifest["config"]
        self.rop = pd.Timedelta(minutes=cfg["rop_min"])
        self.start = pd.Timestamp(cfg["start"])
        self.ts_all = pd.date_range(self.start, periods=cfg["days"] * 24 * 60 // cfg["rop_min"], freq=self.rop)
        topo = self.path / "topology"
        self.sites = pd.read_parquet(topo / "sites.parquet")
        self.cells = pd.read_parquet(topo / "cells.parquet")
        self.nodes = pd.read_parquet(topo / "nodes.parquet")
        self.links = pd.read_parquet(topo / "links.parquet")
        self.nbrs = pd.read_parquet(topo / "neighbours.parquet")
        self.fm = pd.read_parquet(self.path / "fm.parquet")
        self.changes = pd.read_parquet(self.path / "changes.parquet")
        self.cell_site = self.cells.set_index("cell_id")["site_id"].to_dict()
        self.site_cells = self.cells.groupby("site_id")["cell_id"].apply(list).to_dict()
        self.cell_info = self.cells.set_index("cell_id")
        self.site_info = self.sites.set_index("site_id")

    # ------------------------------------------------------------------ cached tables
    @cached_property
    def kpi(self):
        """Cell KPIs per ROP (harness/kpi.py formulas over pm_cell, plus the neighbour traffic share).
        Computing them takes about a minute on net2, so the result is cached in <net>/cache/kpi_cell.parquet and
        rebuilt
        only when pm_cell is newer than the cache.
        """
        cache = self.path / "cache" / "kpi_cell.parquet"
        src = self.path / "pm_cell.parquet"
        if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
            return pd.read_parquet(cache)
        pm = pd.read_parquet(src)
        k = K.add_neighbour_share(K.compute(pm, self.cells), self.nbrs)
        cache.parent.mkdir(exist_ok=True)
        k.to_parquet(cache, index=False)
        return k

    @cached_property
    def kpi_idx(self):
        """The KPI table indexed by (cell, ts), for fast per-cell series lookups (kpi_series)."""
        return self.kpi.set_index(["cell_id", "ts"]).sort_index()

    @cached_property
    def pm_node(self):
        """Node-level PM (DU, compute node counters), read on first use by the case view's node items."""
        return pd.read_parquet(self.path / "pm_node.parquet")

    @cached_property
    def telemetry(self):
        """Long-format infrastructure telemetry (power, environment, sync, transport, compute, external)."""
        t = pd.read_parquet(self.path / "telemetry.parquet")
        return t

    @cached_property
    def tel_num(self):
        """(object_id, series) -> Series of numeric values indexed by ts."""
        t = self.telemetry
        out = {}
        for (o, s), g in t.groupby(["object_id", "series"], sort=False):
            if g["value"].notna().any():
                out[(o, s)] = g.set_index("ts")["value"]
            else:
                out[(o, s)] = g.set_index("ts")["text"]
        return out

    @cached_property
    def presence(self):
        """ts x cell bool matrix: was a PM row delivered?

        Used by the detector to find PM gaps (a cell that stopped reporting) and by the case view to
        tell "missing" from "normal". Missing rows are False.
        """
        p = self.kpi[["ts", "cell_id"]].assign(v=True).pivot(index="ts", columns="cell_id", values="v")
        return p.reindex(index=self.ts_all, columns=self.cells.cell_id).fillna(False).astype(bool)

    # ------------------------------------------------------------------ topology helpers
    def site_of(self, obj):
        """Site id of any object: cell, RU, DU, link, site; None for hubs, areas, cloud nodes."""
        if obj in self.site_info.index:
            return obj
        if obj in self.cell_site:
            return self.cell_site[obj]
        for pre in ("RU-", "DU-", "L-"):
            if obj.startswith(pre):
                rest = obj[len(pre):]
                return self.cell_site.get(rest, rest if rest in self.site_info.index else None)
        return None

    def neighbours(self, cell, co_site=None):
        """First-tier neighbour cells of a cell, strongest relation first (co_site 1/0
        filters co-sited ones). Used by the detector to join adjacent events, by the case view's neighbour lines and
        by the
        grouping tool to grow co-victims.
        """
        g = self.nbrs[self.nbrs.cell_id == cell]
        if co_site is not None:
            g = g[g.co_site == int(co_site)]
        return g.sort_values("weight", ascending=False).nbr_id.tolist()

    def chained_children(self, site):
        """Sites whose transport runs through this site (microwave chain), recursively."""
        out, todo = [], [site]
        while todo:
            s = todo.pop()
            kids = self.sites[self.sites.parent_site == s].site_id.tolist()
            out += kids
            todo += kids
        return out

    def objects_of_site(self, site):
        """Every object id that belongs to a site (for alarms, changes, telemetry)."""
        si = self.site_info.loc[site]
        objs = {site, f"DU-{site}", f"L-{site}", si.du_id}
        for c in self.site_cells.get(site, []):
            objs |= {c, f"RU-{c}"}
        return objs

    def area_of(self, site):
        """The hub area id of a site (AREA-H1...): where area telemetry such as the ducting index lives."""
        return f"AREA-{self.site_info.loc[site, 'hub_id']}"

    # ------------------------------------------------------------------ series access
    def kpi_series(self, cell, name, t0=None, t1=None):
        """One KPI of one cell as a ts-indexed Series, optionally cut to [t0, t1); empty if unknown."""
        try:
            s = self.kpi_idx.loc[cell][name]
        except KeyError:
            return pd.Series(dtype=float)
        if t0 is not None:
            s = s[(s.index >= t0) & (s.index < t1)]
        return s

    def tel(self, obj, series, t0=None, t1=None):
        """One telemetry series of one object, optionally cut to [t0, t1); None if the object does not report it."""
        s = self.tel_num.get((obj, series))
        if s is None:
            return None
        if t0 is not None:
            s = s[(s.index >= t0) & (s.index < t1)]
        return s

    def alarms_in(self, objs, t0, t1):
        """FM rows on any of objs that were active at some point in [t0, t1) (an uncleared alarm counts as active)."""
        f = self.fm
        cleared = f.cleared.fillna(pd.Timestamp.max)
        m = f.object_id.isin(objs) & (f.raised < t1) & (cleared > t0)
        return f[m].sort_values("raised")

    def changes_in(self, objs, t0, t1):
        """Change-log entries on any of objs with a timestamp in [t0, t1), oldest first."""
        c = self.changes
        m = c.object_id.isin(objs) & (c.ts >= t0) & (c.ts < t1)
        return c[m].sort_values("ts")


def hour_class(ts, holidays):
    """Baseline bucket: (weekday-or-weekend, hour)."""
    ts = pd.DatetimeIndex(ts)
    hol = set(pd.to_datetime(holidays).date) if holidays else set()
    we = np.array([(d.weekday() >= 5) or (d.date() in hol) for d in ts])
    return we.astype(int) * 100 + ts.hour.to_numpy()
