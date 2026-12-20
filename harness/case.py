"""One case under analysis: resolve every data item a card can name into a state with its numbers, and compress the
case into an anomaly summary (the text the LLM reads). Tools compute; the cards interpret.

Role in ranRCA: the bridge between data and judgement. A detected case (harness/detect.py) becomes a CaseView;
the shortlist and grouping tools ask it for item states (state / state_any), the agent sends its summary() to the LLM,
the grounding gate checks the model's quotes against its recorded facts, and the explain step reads card signatures
on it. Every number the model sees comes from here, so the model never computes anything itself.

Layout: numeric classification -> CaseView (focus cells, windows) -> item resolution per kind (KPI, node PM, alarm,
change, telemetry) -> fact text and the anomaly summary.
"""
import copy
import numpy as np
import pandas as pd

from . import kpi as K
from .dictionary import alarms, change_types, telemetry
from .features import ALIAS, BOOL_NORMAL, ENUM_NORMAL, HIGH, LOW, NODE_ITEMS, Z_ANOM, z_of

ACTIVE_MAX = pd.Timedelta("2D")
PRE_CHANGE = pd.Timedelta("48h")
PRE_CHANGE_LONG = pd.Timedelta("14D")
LONG_CHANGES = {"HW_REPLACEMENT", "SITE_VISIT", "SITE_INTEGRATION", "SW_UPGRADE"}
SUSTAIN = 3   # ROPs


def _fmt(name, v):
    """A value as the summary prints it, with the KPI's display format from kpi.SPEC; 'n/a' for missing values."""
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "n/a"
    if isinstance(v, str):
        return v
    f = K.SPEC.get(name, (None, None, None, ".2f"))[3]
    return format(v, f)


def _sustained(x, n=SUSTAIN):
    """Rolling median over n ROPs (centered): a value must hold for n ROPs to count."""
    return x.rolling(n, center=True, min_periods=n).median()


def classify(vals, med, spr, name):
    """State of a numeric item over a window. vals/med/spr are aligned Series (NaN = no data).
    Returns (state, info). States: rise high drop low zero normal missing n/a."""
    info = {"rops": int(vals.notna().sum())}
    if info["rops"] == 0:
        return "n/a", info
    z = z_of(vals, med, spr)
    zs = _sustained(z)
    vs = _sustained(vals)
    base = float(np.nanmedian(med)) if med.notna().any() else float("nan")
    info["baseline"] = base
    info["value"] = float(np.nanmedian(vals))
    eps = 1e-6
    bad_dir = K.SPEC.get(name, (None, "both"))[1]
    # zero is a finding only for an item that is clearly non-zero in the baseline (not a count that is often 0 or 1)
    zero_run = _sustained((vals.abs() < eps).astype(float)).eq(1) & (med.abs() > np.maximum(2 * spr.fillna(0), max(eps, 2.0)))
    if bad_dir == "up":          # zero failures / zero interference is not a finding
        zero_run[:] = False
    up, dn = (float(zs.max()) if zs.notna().any() else 0.0), (float(zs.min()) if zs.notna().any() else 0.0)
    if zero_run.any():
        info["value"] = 0.0
        info["held_rops"] = int(zero_run.sum())
        return "zero", info
    hi_thr, lo_thr = HIGH.get(name), LOW.get(name)
    held = max(int((zs >= Z_ANOM).sum()), int((zs <= -Z_ANOM).sum()))
    if max(up, -dn) >= Z_ANOM and held >= 2:
        mask = zs >= Z_ANOM if up >= -dn else zs <= -Z_ANOM
        info["value"] = float(np.nanmedian(vals[mask]))
        info["baseline"] = float(np.nanmedian(med[mask])) if med[mask].notna().any() else base
        info["held_rops"] = int(mask.sum())
        info["z"] = round(up if up >= -dn else dn, 1)
        if up >= -dn:
            st = "high" if hi_thr is not None and info["value"] >= hi_thr else "rise"
        else:
            st = "low" if lo_thr is not None and info["value"] <= lo_thr else "drop"
        return st, info
    if hi_thr is not None and vs.notna().any() and float(vs.max()) >= hi_thr and up >= 2 and not (np.isfinite(base) and base >= hi_thr):
        info["value"] = float(vs.max())
        return "high", info
    if lo_thr is not None and vs.notna().any() and float(vs.min()) <= lo_thr and dn <= -2 and not (np.isfinite(base) and base <= lo_thr):
        info["value"] = float(vs.min())
        return "low", info
    info["z"] = round(up if up >= -dn else dn, 1)
    return "normal", info


MISSING_RUN = 4   # consecutive missing ROPs (1 h): a counter gap long enough to be an outage (grouping view)


def _longest_run(a):
    """Length of the longest run of True values (the longest PM gap in ROPs)."""
    best = cur = 0
    for x in a:
        cur = cur + 1 if x else 0
        best = max(best, cur)
    return best


class CaseView:
    """The data of one case as item states. Analysis covers at most the first ACTIVE_MAX (2 days) of a case, so a
    week-long ducting episode does not dilute its onset. Facts are recorded as items are read: the grounding gate in
    harness/agent.py checks the model's evidence against them.
    """
    def __init__(self, store, base, case):
        self.s, self.b, self.case = store, base, case
        self.t0 = case.t0
        self.t1 = min(case.t1, case.t0 + ACTIVE_MAX)
        cells = [c for c in case.cells if c in store.cell_site]
        self.focus = self._diverse(cells, case) or [c for s in case.sites for c in store.site_cells.get(s, [])][:3]
        self.sites = list(dict.fromkeys([store.cell_site[c] for c in self.focus] + case.sites))
        self.facts = {}        # item name -> list of fact dicts (for grounding)
        self._cache = {}
        self.gap_run = None    # consecutive missing ROPs that also make a counter "missing" (grouping only)

    def _diverse(self, cells, case, k=4):
        """Most anomalous cell first; then cells that add a different site or a different main anomaly."""
        main = {}
        for e in case.events:
            obj = e.obj[3:] if e.obj.startswith("RU-") else e.obj
            if obj in self.s.cell_site:
                main.setdefault(obj, set()).update(e.items)
        out, seen_sites, seen_items = [], {}, []
        for c in cells:
            st, it = self.s.cell_site[c], frozenset(main.get(c, ()))
            new_site = seen_sites.get(st, 0) < 1
            new_item = it and all(len(it & x) < max(1, len(it) // 2) for x in seen_items)
            if not out or new_site or new_item:
                out.append(c)
                seen_sites[st] = seen_sites.get(st, 0) + 1
                seen_items.append(it)
            if len(out) >= k:
                break
        return out

    # ------------------------------------------------------------------ windows
    def win(self, pad_before=pd.Timedelta(0)):
        """The analysis window (t0 - pad_before, t1)."""
        return self.t0 - pad_before, self.t1

    def _grid(self):
        """The ROP timestamps inside the analysis window."""
        ts = self.s.ts_all
        return ts[(ts >= self.t0) & (ts < self.t1)]

    # ------------------------------------------------------------------ item resolution
    def variant(self, **kw):
        """A copy with its own cache and facts and some settings changed (e.g. gap_run for the grouping tool)."""
        v = copy.copy(self)
        v._cache, v.facts = {}, {}
        v.__dict__.update(kw)
        return v

    def state(self, name, cell=None):
        cell = cell or self.focus[0]
        key = (name, cell)
        if key not in self._cache:
            self._cache[key] = self._resolve(name, cell)
            st, info = self._cache[key]
            self.facts.setdefault(name, []).append({"object": info.get("object", cell), "state": st, **info})
        return self._cache[key]

    def state_any(self, name):
        """A cell KPI on the focus cell; a site-level item (alarm, change, telemetry, node counter) on the case's
        sites, focus sites first: the first abnormal reading, else the focus cell's."""
        kname = ALIAS.get(name, name)
        if kname in self.s.kpi.columns:
            return self.state(name, self.focus[0])
        first = None
        for cell in self.tel_cells(k=6):
            st, info = self.state(name, cell)
            first = first or (st, info)
            if st not in ("normal", "n/a", "absent"):
                return st, info
        return first

    def _resolve(self, name, cell):
        """Dispatch an item name to the reader for its kind (KPI or alias, node PM, alarm, change, telemetry).
        A name no reader knows is "n/a" with the reason "not measured in this network", which the summary and the
        explain
        step's data fit show as missing data rather than as evidence.
        """
        site = self.s.cell_site.get(cell, self.sites[0])
        kname = ALIAS.get(name, name)
        if kname in self.s.kpi.columns and kname not in ("ts", "cell_id"):
            return self._kpi_state(kname, cell, shown=name)
        if name in NODE_ITEMS:
            return self._node_state(name, site)
        if name in alarms():
            return self._alarm_state(name, site, cell)
        if name in change_types():
            return self._change_state(name, site, cell)
        if name in telemetry():
            return self._tel_state(name, site)
        return "n/a", {"object": cell, "why": "not measured in this network"}

    def _kpi_state(self, name, cell, shown=None):
        """State of a cell KPI over the window; 'missing' when most PM rows are absent (or one outage-long gap in the
        grouping view).
        """
        grid = self._grid()
        w, med, spr = self.b.kpi(name)
        pres = self.s.presence[cell].reindex(grid)
        miss = (~pres).astype(float)
        run = _longest_run(~pres.to_numpy(dtype=bool))
        # mostly missing: the counters are missing, not changed. With gap_run set (the grouping tool's view), one
        # outage-long gap counts too: a site down for a few hours inside a case of days (net2 TRN-001 cascades) is
        # "normal" by the half-window rule alone. Not for ranking: an unrelated PM collection gap merged into a case
        # then outranks its real root (net2 C017, C060 in rules mode).
        if miss.mean() >= 0.5 or (self.gap_run and run >= self.gap_run):
            n_miss = int((~pres).sum())
            return "missing", {"object": cell, "missing_rops": n_miss, "of_rops": len(grid), "longest_gap_rops": run}
        st, info = classify(w[cell].reindex(grid), med[cell].reindex(grid), spr[cell].reindex(grid), name)
        info["object"] = cell
        if shown and shown != name:
            info["computed_as"] = name
        return st, info

    def _node_state(self, name, site):
        """State of a node PM item (DU / CU counters) of the site's node, against its own series baseline."""
        ntype, cols = NODE_ITEMS[name]
        si = self.s.site_info.loc[site]
        node = {"GnbDu": si.du_id, "GnbCuCp": si.cucp_id, "GnbCuUp": si.cuup_id}[ntype]
        pm = self.s.pm_node
        g = pm[pm.node_id == node].set_index("ts")
        if not len(g) or any(c not in g.columns for c in cols):
            return "n/a", {"object": node}
        ser = g[cols].sum(axis=1, min_count=1)
        v, m, sp = self.b.series(ser, floor=max(1.0, 0.05 * float(np.nanmedian(np.abs(ser))) if ser.notna().any() else 1.0))
        grid = self._grid()
        st, info = classify(v.reindex(grid), m.reindex(grid), sp.reindex(grid), name)
        info["object"] = node
        return st, info

    def _site_objs(self, site, cell):
        """Every object whose alarms or changes count for a site: its cells, RUs, DU, link, CU nodes, hub, area, compute
        host.
        """
        si = self.s.site_info.loc[site]
        objs = self.s.objects_of_site(site) | {si.cucp_id, si.cuup_id, si.hub_id, self.s.area_of(site)}
        if si.host_node:
            objs.add(si.host_node)
        return objs

    def _alarm_state(self, name, site, cell):
        """'present' (with raised / cleared times) if the alarm, or its MINOR/MAJOR variant, was active on any
        involved site from 2 h before onset; else 'absent'.
        """
        objs = set()
        for s in self.sites:
            objs |= self._site_objs(s, cell)
        a = self.s.alarms_in(objs, self.t0 - pd.Timedelta("2h"), self.t1)
        fam = name.rsplit("_", 1)[0] if name.endswith(("_MINOR", "_MAJOR")) else name
        a = a[(a.alarm == name) | (a.alarm.isin([fam + "_MINOR", fam + "_MAJOR"]))]
        if len(a):
            r = a.iloc[0]
            return "present", {"object": r.object_id, "raised": str(r.raised)[:16],
                               "cleared": str(r.cleared)[:16] if pd.notna(r.cleared) else "active", "count": len(a)}
        return "absent", {"object": site}

    def _change_state(self, name, site, cell):
        """'present' if such a change was logged on the involved sites or the focus cells' neighbours shortly before
        or during the case: 48 h before onset, 14 days for upgrades, hardware swaps and site visits (faults they cause
        can
        show days later).
        """
        objs = set()
        for s in self.sites:
            objs |= self._site_objs(s, cell)
        for c in self.focus:
            objs |= set(self.s.neighbours(c))
        pre = PRE_CHANGE_LONG if name in LONG_CHANGES else PRE_CHANGE
        ch = self.s.changes_in(objs, self.t0 - pre, self.t1)
        ch = ch[ch.change_type == name]
        if len(ch):
            r = ch.iloc[0]
            return "present", {"object": r.object_id, "time": str(r.ts)[:16], "detail": r.detail, "count": len(ch)}
        return "absent", {"object": site}

    def _tel_obj(self, name, site):
        """The object that reports a telemetry series for a site: the site, its link, its hub area, its compute host or
        its DU (by name prefix).
        """
        si = self.s.site_info.loc[site]
        pre = name.split(".")[0]
        if pre in ("pwr", "env", "sync", "obs"):
            return site
        if pre == "trn":
            return f"L-{site}"
        if pre == "ext":
            return self.s.area_of(site)
        if pre == "cmp":
            return si.host_node or None
        if pre == "fh":
            return f"DU-{site}"
        return site

    def _tel_state(self, name, site):
        """State of a telemetry series: enum series (sync state, HVAC) and booleans (PM file received) against
        their normal values, numeric series against their baseline; absolute HIGH thresholds and any external event
        value
        ('ext.*') can make them high / present on their own.
        """
        obj = self._tel_obj(name, site)
        ser = self.s.tel(obj, name) if obj else None
        if ser is None:
            return "n/a", {"object": obj or site, "why": "no such series here"}
        grid = self._grid()
        if ser.dtype == object:
            normal = ENUM_NORMAL.get(name, set())
            w = ser.reindex(grid)
            bad = w[~w.isin(normal) & w.notna()]
            if len(bad):
                return "present", {"object": obj, "value": str(bad.iloc[0]), "since": str(bad.index[0])[:16], "rops": len(bad)}
            return "normal", {"object": obj, "value": str(w.dropna().iloc[0]) if w.notna().any() else "n/a"}
        if name in BOOL_NORMAL and BOOL_NORMAL[name] is not None:
            w = ser.reindex(grid)
            badm = (w != BOOL_NORMAL[name]) & w.notna()
            held = _sustained(badm.astype(float)).eq(1)
            if held.any():
                st = "missing" if BOOL_NORMAL[name] == 1.0 else "present"
                return st, {"object": obj, "value": float(w[badm].iloc[0]), "since": str(w[badm].index[0])[:16], "rops": int(badm.sum())}
            return "normal", {"object": obj, "value": BOOL_NORMAL[name]}
        floor = max(0.5, 0.08 * float(np.nanmedian(np.abs(ser)))) if ser.notna().any() else 0.5
        if ser.notna().any() and ser.dropna().nunique() <= 8 and np.allclose(ser.dropna() % 1, 0):
            floor = 0.25            # small integer counts (modules, satellites, links): a step of one is a change
        v, m, sp = self.b.series(ser.astype(float), floor=floor)
        st, info = classify(v.reindex(grid), m.reindex(grid), sp.reindex(grid), name)
        info["object"] = obj
        vg = v.reindex(grid).fillna(0)
        if name in HIGH and float(vg.max()) > HIGH[name]:
            st, info["value"], info["since"] = "high", float(vg.max()), str(vg[vg > HIGH[name]].index[0])[:16]
        elif name.startswith("ext.") and name not in HIGH and vg.max() > 0 and st in ("normal", "rise", "high"):
            st, info["value"], info["since"] = "present", float(vg.max()), str(vg[vg > 0].index[0])[:16]
        return st, info

    # ------------------------------------------------------------------ summary
    def kpi_lines(self, cell, names, only_abnormal=True):
        """Fact lines for a cell's KPIs, by default only the abnormal ones (the summary's per-cell block)."""
        out = []
        for n in names:
            st, info = self.state(n, cell)
            if only_abnormal and st in ("normal", "n/a"):
                continue
            out.append(self.fact_text(n, st, info))
        return out

    @staticmethod
    def fact_text(name, st, info):
        unit = K.SPEC.get(name, ("",))[0]
        if st == "missing":
            if "missing_rops" in info:
                return f"{name}: MISSING (no PM rows in {info['missing_rops']} of {info['of_rops']} ROPs)"
            return f"{name}: MISSING since {info.get('since', '?')} ({info.get('rops', '?')} ROPs)"
        if st in ("present", "absent") and "raised" in info:
            return f"{name} on {info['object']}: raised {info['raised']}, cleared {info['cleared']}"
        if st == "present" and "time" in info:
            return f"{name} on {info['object']} at {info['time']}: {info.get('detail', '')}".rstrip(": ")
        if st == "present":
            return f"{name} on {info['object']}: {info.get('value', '')} since {info.get('since', '?')}"
        if st == "absent":
            return f"{name}: none"
        if st == "n/a":
            return f"{name}: no data"
        val, base = info.get("value"), info.get("baseline")
        txt = f"{name}: {st.upper()} {_fmt(name, val)} vs baseline {_fmt(name, base)} {unit}".rstrip()
        if "computed_as" in info:
            txt += f" (from {info['computed_as']})"
        if info.get("held_rops"):
            txt += f", held {info['held_rops']} ROPs"
        return txt

    def neighbour_lines(self, cell, k=6):
        """One line per first-tier neighbour with its abnormal load and quality KPIs: where displaced traffic
        shows (outage, sleeping cell) and how far an interferer reaches.
        """
        lines = []
        for n in self.s.neighbours(cell)[:k]:
            parts = []
            for nm in ("RRC.ConnMean", "dl_prb_util", "ho_exec_sr", "rrc_setup_sr", "far_ue_share", "VS.UL.IoTMean",
                       "cell_availability"):
                st, info = self.state(nm, n)
                if st == "missing":
                    parts = ["PM MISSING"]
                    break
                if st not in ("normal", "n/a"):
                    parts.append(f"{nm} {st} {_fmt(nm, info.get('value'))} (base {_fmt(nm, info.get('baseline'))})")
            co = "co-sited" if self.s.cell_site[n] == self.s.cell_site[cell] else "neighbour"
            lines.append(f"  - {n} ({co}): " + ("; ".join(parts) if parts else "normal"))
        return lines

    def tel_cells(self, k=4):
        """One representative cell per involved site (focus sites first)."""
        out, seen = [], set()
        for c in self.focus + [c for st in self.sites for c in self.s.site_cells.get(st, [])[:1]]:
            st = self.s.cell_site[c]
            if st not in seen:
                seen.add(st)
                out.append(c)
        return out[:k]

    def summary(self, extra_items=()):
        """The anomaly summary: the only view of the data the LLM gets (about 2-4k tokens). Sections: window and
        sites, what the detector fired on, per focus cell its abnormal KPIs, its normal discriminators and its
        neighbours,
        infrastructure telemetry per site, alarms, changes, and the items the shortlisted cards ask about
        (extra_items,
        resolved on the focus cell or the involved sites). The section headings are part of the prompt; tests and
        gates
        rely on the item names and numbers appearing verbatim.
        """
        s, c = self.s, self.case
        dur = c.t1 - c.t0
        out = [f"ANOMALY SUMMARY case {c.cid}",
               f"Window: onset {str(c.t0)[:16]}, last anomalous ROP {str(c.t1)[:16]} (duration {dur}); 15-min ROPs. "
               f"Baseline = same 15-min slot on earlier days of the same day type (up to 21 days). Analysis uses the "
               f"first {min(dur, ACTIVE_MAX)}.",
               f"Sites involved: {', '.join(self.sites[:8])}{' ...' if len(self.sites) > 8 else ''}; "
               f"anomalous cells: {len(c.cells)}"]
        # detector view: which cells and items fired
        fired = {}
        for e in c.events:
            if e.kind == "kpi":
                fired.setdefault(e.obj, set()).update(e.items)
            elif e.kind == "pm_missing":
                fired.setdefault(e.obj, set()).add("PM rows missing")
        if fired:
            out.append("Detector fired on: " + "; ".join(f"{o} [{', '.join(sorted(v))}]" for o, v in list(fired.items())[:10])
                       + (" ..." if len(fired) > 10 else ""))
        core = [n for n in K.SPEC if n not in ("OEU.CellOOSTimeTotal",)]
        for cell in self.focus:
            ci = s.cell_info.loc[cell]
            out.append(f"\nFocus cell {cell} ({ci.band} {ci.duplex}, {ci.n_prb} PRB, {ci.n_rx} RX branches, "
                       f"{'massive MIMO' if ci.mimo else 'non-MIMO'}, site {ci.site_id}):")
            if self.state("RRC.ConnMean", cell)[0] == "missing":
                info = self.state("RRC.ConnMean", cell)[1]
                out.append(f"- ALL PM COUNTERS MISSING: no PM rows in {info['missing_rops']} of {info['of_rops']} ROPs")
                for n in core:
                    self.state(n, cell)
            else:
                pres = s.presence[cell].reindex(self._grid())
                if (~pres).any():
                    first = pres[~pres].index[0]
                    out.append(f"- PM rows missing in {int((~pres).sum())} of {len(pres)} ROPs (first at {str(first)[:16]})")
                    self.facts.setdefault("PM rows missing", []).append({"object": cell, "state": "missing"})
                ab = self.kpi_lines(cell, core)
                out += [f"- {x}" for x in ab] or ["- no KPI outside its baseline"]
            norm = [n for n in ("cell_availability", "VS.UL.NoiseFloor", "rx_branch_spread", "dl_cqi_mean", "RRC.ConnMean",
                                "iot_narrowband_index", "VS.UL.IoTLoadCorr") if self.state(n, cell)[0] == "normal"]
            if norm:
                out.append("- normal: " + ", ".join(f"{n} {_fmt(n, self.state(n, cell)[1].get('value'))}" for n in norm))
            out.append("Neighbours (first tier, by HO weight):")
            out += self.neighbour_lines(cell)
        # infrastructure, alarms, changes
        out.append("\nInfrastructure telemetry (site power/environment/sync/collection, transport link, area, compute):")
        seen = set()
        for cell in self.tel_cells():
            site = s.cell_site[cell]
            tel_lines = []
            for name in telemetry():
                st, info = self.state(name, cell)
                if st not in ("normal", "n/a", "absent"):
                    t = self.fact_text(name, st, info)
                    if (name, info.get("object")) not in seen:
                        seen.add((name, info.get("object")))
                        tel_lines.append(t)
            out.append(f"- site {site}: " + ("; ".join(tel_lines) if tel_lines else "all normal"))
        objs = set()
        for st_ in self.sites:
            objs |= self._site_objs(st_, self.focus[0])
        al = s.alarms_in(objs, self.t0 - pd.Timedelta("2h"), self.t1)
        out.append("Alarms (involved sites, from 2 h before onset): " + ("none" if not len(al) else ""))
        for _, r in al.head(15).iterrows():
            out.append(f"- {r.alarm} ({r.severity}) on {r.object_id}: raised {str(r.raised)[:16]}, "
                       f"cleared {str(r.cleared)[:16] if pd.notna(r.cleared) else 'active'}")
        for _, r in al.iterrows():
            self.facts.setdefault(r.alarm, []).append({"object": r.object_id, "state": "present"})
        for c_ in self.focus:
            objs |= set(s.neighbours(c_))
        ch = s.changes_in(objs, self.t0 - PRE_CHANGE_LONG, self.t1)
        ch = ch[(ch.ts >= self.t0 - PRE_CHANGE) | ch.change_type.isin(LONG_CHANGES)]
        out.append("Changes (48 h before onset to end; 14 days for upgrades, hardware, visits): " + ("none" if not len(ch) else ""))
        for _, r in ch.head(15).iterrows():
            out.append(f"- {str(r.ts)[:16]} {r.change_type} on {r.object_id}: {r.detail}")
        for _, r in ch.iterrows():
            self.facts.setdefault(r.change_type, []).append({"object": r.object_id, "state": "present"})
        if extra_items:
            lines = []
            for n in extra_items:
                st, info = self.state_any(n)
                lines.append(self.fact_text(n, st, info))
            out.append("\nItems the candidate cards ask about (cell items on focus cell " + self.focus[0] +
                       "; site items on the involved sites, the abnormal one if any):")
            out += [f"- {x}" for x in dict.fromkeys(lines)]
        return "\n".join(out)
