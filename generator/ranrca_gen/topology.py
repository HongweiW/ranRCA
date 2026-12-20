"""Build the medium synthetic network: sites, cells, processing and transport chains, neighbours.

Role in ranRCA: the network every other generator step writes into, and the topology tables the harness reads
(sites, cells, nodes, links, neighbours). Neighbour weights drive both the simulated traffic displacement (sim.py) and
the harness's neighbour lines and grouping; microwave chains are what makes a transport fault take down downstream
sites (TRN-001).
"""
import math

import numpy as np
import pandas as pd


class Topology:
    """Plain tables plus index helpers. Cell order is the column order of every [T, C] latent array."""

    def __init__(self, sites, cells, nodes, links, nbrs):
        """Keep the tables and build the index maps, the neighbour weight matrix W and the microwave-chain children.
        """
        self.sites, self.cells, self.nodes, self.links, self.nbrs = sites, cells, nodes, links, nbrs
        self.C = len(cells)
        self.cidx = {c: i for i, c in enumerate(cells.cell_id)}
        self.sidx = {s: i for i, s in enumerate(sites.site_id)}
        # neighbour weight matrix W[c, k]: share of c's handovers / displaced UEs that go to k
        self.W = np.zeros((self.C, self.C))
        for r in nbrs.itertuples():
            self.W[self.cidx[r.cell_id], self.cidx[r.nbr_id]] = r.weight
        self.site_cells = {s: [self.cidx[c] for c in g.cell_id] for s, g in cells.groupby("site_id")}
        self.children = {s: list(g.site_id) for s, g in sites[sites.parent_site.notna()].groupby("parent_site")}

    def cells_of_sites(self, sites):
        """Cell indices of a list of sites (column order of the latent arrays)."""
        return [i for s in sites for i in self.site_cells[s]]

    def downstream_sites(self, site):
        """Sites whose transport runs through `site` (microwave chain), not including itself."""
        out, todo = [], list(self.children.get(site, []))
        while todo:
            s = todo.pop()
            out.append(s)
            todo += self.children.get(s, [])
        return out


def _bearing(x1, y1, x2, y2):
    """Compass bearing in degrees from point 1 to point 2."""
    return math.degrees(math.atan2(x2 - x1, y2 - y1)) % 360


def build(cfg, rng):
    """Build the network: sites on a jittered grid in 4 hub quadrants (urban centre), feature draws (n28 layer,
    massive MIMO, vRAN host, generator, battery), transport (fiber or microwave, the farthest sites chained to a
    nearer
    one), 3 sectors per site and band with their radio parameters, 6 neighbours per cell weighted by distance and
    antenna facing, and the DU / CU / compute nodes.
    """
    # ---------------------------------------------------------------- sites on a jittered grid
    ncol = math.ceil(math.sqrt(cfg.n_sites * 1.6))
    sp = 2.4
    pos = []
    for i in range(cfg.n_sites):
        r, c = divmod(i, ncol)
        pos.append((c * sp + (r % 2) * sp / 2 + rng.normal(0, 0.35), r * sp * 0.87 + rng.normal(0, 0.35)))
    pos = np.array(pos)
    cx, cy = pos[:, 0].mean(), pos[:, 1].mean()
    # hubs: quadrants around the centre
    hub = ((pos[:, 0] > cx).astype(int) + 2 * (pos[:, 1] > cy).astype(int)) % cfg.n_hubs
    site_ids = [f"S{i + 1:02d}" for i in range(cfg.n_sites)]
    sites = pd.DataFrame({"site_id": site_ids, "x_km": pos[:, 0].round(3), "y_km": pos[:, 1].round(3),
                          "hub_id": [f"H{h + 1}" for h in hub]})
    dcent = np.hypot(pos[:, 0] - cx, pos[:, 1] - cy)
    sites["urban"] = (dcent < np.percentile(dcent, 40)).astype(int)
    order = rng.permutation(cfg.n_sites)
    n28 = set(order[:cfg.n28_sites])
    mimo = set(rng.permutation(cfg.n_sites)[:round(cfg.mimo_share * cfg.n_sites)])
    vran = set(rng.permutation(cfg.n_sites)[:cfg.vran_sites])
    gen = set(rng.permutation(cfg.n_sites)[:round(cfg.generator_share * cfg.n_sites)])
    sites["has_n28"] = [int(i in n28) for i in range(cfg.n_sites)]
    sites["mimo"] = [int(i in mimo) for i in range(cfg.n_sites)]
    sites["vran"] = [int(i in vran) for i in range(cfg.n_sites)]
    sites["has_generator"] = [int(i in gen) for i in range(cfg.n_sites)]
    sites["battery_ah"] = rng.choice([200, 300, 400, 600], cfg.n_sites)
    sites["du_id"] = [f"DU-{s}" for s in site_ids]
    sites["host_node"] = [f"EC-N{1 + (k % 2)}" if i in vran else "" for k, i in enumerate(range(cfg.n_sites))]
    sites["cucp_id"] = [f"CUCP-{h}" for h in sites.hub_id]
    sites["cuup_id"] = [f"CUUP-{h}" for h in sites.hub_id]
    sites["sync"] = ["PTP" if v else "GNSS" for v in sites.vran]
    sites["tac"] = [int(h[1:]) for h in sites.hub_id]
    sites["azimuth0"] = rng.uniform(0, 120, cfg.n_sites).round(1)

    # ---------------------------------------------------------------- transport: fiber, microwave, chains
    hub_xy = {h: pos[sites.hub_id == h].mean(axis=0) for h in sites.hub_id.unique()}
    parent, medium = [None] * cfg.n_sites, ["fiber"] * cfg.n_sites
    for h, g in sites.groupby("hub_id"):
        idx = list(g.index)
        d = {i: np.hypot(*(pos[i] - hub_xy[h])) for i in idx}
        far = sorted(idx, key=lambda i: -d[i])[:max(1, round(cfg.chained_share * len(idx)))]
        for i in far:
            cand = [j for j in idx if j not in far]
            j = min(cand, key=lambda j: np.hypot(*(pos[i] - pos[j])))
            parent[i], medium[i] = site_ids[j], "microwave"
        for i in idx:
            if parent[i] is None and rng.random() < 0.15:
                medium[i] = "microwave"
    sites["parent_site"] = parent
    sites["link_medium"] = medium
    links = pd.DataFrame({"link_id": [f"L-{s}" for s in site_ids], "site_id": site_ids,
                          "to": [p if p else h for p, h in zip(parent, sites.hub_id)],
                          "medium": medium, "capacity_mbps": [10000 if m == "fiber" else 2000 for m in medium]})

    # ---------------------------------------------------------------- cells
    rows = []
    pci = 0
    for i, s in sites.iterrows():
        for k in range(3):
            az = (s.azimuth0 + 120 * k) % 360
            bands = ["n78"] + (["n28"] if s.has_n28 else [])
            for b in bands:
                m = b == "n78" and bool(s.mimo)
                scale = rng.lognormal(math.log(70 if b == "n78" else 45), 0.4) * (1.35 if s.urban else 0.85)
                rows.append(dict(
                    cell_id=f"{s.site_id}-{k + 1}-{b}", site_id=s.site_id, sector=k + 1, band=b,
                    duplex="TDD" if b == "n78" else "FDD", n_prb=273 if b == "n78" else 106,
                    scs_khz=30 if b == "n78" else 15, mimo=int(m), n_ssb=8 if m else 2,
                    n_rx=4 if b == "n78" else 2, layers_dl=8 if m else (4 if b == "n78" else 2),
                    layers_ul=4 if m else (2 if b == "n78" else 1),
                    max_tx_dbm=53.0 if m else (49.0 if b == "n78" else 46.0),
                    active_trx=64 if m else (4 if b == "n78" else 2),
                    azimuth=round(az, 1), tilt_deg=round(float(rng.uniform(2, 8)), 1),
                    pci=None, tac=int(s.tac), x_km=s.x_km, y_km=s.y_km,
                    busy_users=round(scale, 1), business_mix=round(float(rng.beta(2, 2)), 2),
                    sinr_base_db=round(float(rng.normal(13 if b == "n78" else 11, 1.8)), 2),
                    ul_sinr_base_db=round(float(rng.normal(11, 1.5)), 2),
                    rsrp_base_dbm=round(float(rng.normal(-90 if b == "n28" else -95, 3)), 1),
                    radius_km=round(1.0 if s.urban else 1.6, 2) * (1.6 if b == "n28" else 1.0),
                    vswr=round(float(rng.uniform(1.1, 1.3)), 2),
                    rx_offset=[round(float(v), 2) for v in rng.normal(0, 0.4, 4)],
                    du_id=s.du_id, ru_id=f"RU-{s.site_id}-{k + 1}-{b}", cucp_id=s.cucp_id, cuup_id=s.cuup_id))
    cells = pd.DataFrame(rows)
    # PCI: per band, mod 3 by sector, reused far apart
    for b, g in cells.groupby("band"):
        cells.loc[g.index, "pci"] = [(i // 3) * 3 + (sec - 1) for i, sec in zip(range(len(g)), g.sector)]
    cells["pci"] = cells.pci.astype(int)

    # ---------------------------------------------------------------- neighbours (6 per cell)
    nb = []
    P = cells[["x_km", "y_km"]].to_numpy()
    for i, c in cells.iterrows():
        cand = []
        for j, k in cells.iterrows():
            if i == j:
                continue
            d = float(np.hypot(*(P[i] - P[j])))
            if c.site_id == k.site_id:
                w = 0.45 if c.sector == k.sector else 0.10
            else:
                if d > 6:
                    continue
                facing = 0.25 + 0.75 * max(0.0, math.cos(math.radians(_bearing(c.x_km, c.y_km, k.x_km, k.y_km) - c.azimuth)))
                back = 0.4 + 0.6 * max(0.0, math.cos(math.radians(_bearing(k.x_km, k.y_km, c.x_km, c.y_km) - k.azimuth)))
                w = facing * back / (d + 0.4) ** 2
                if k.band != c.band:
                    w *= 0.6
            cand.append((w, k.cell_id, int(c.site_id == k.site_id), round(d, 3)))
        cand.sort(reverse=True)
        co = [x for x in cand if x[2]][:2]
        top = sorted(co + [x for x in cand if not x[2]][:6 - len(co)], reverse=True)
        tot = sum(w for w, *_ in top)
        nb += [dict(cell_id=c.cell_id, nbr_id=k, weight=round(w / tot, 4), co_site=cs, dist_km=d) for w, k, cs, d in top]
    nbrs = pd.DataFrame(nb)

    # ---------------------------------------------------------------- nodes
    nd = []
    for s in sites.itertuples():
        nd.append(dict(node_id=s.du_id, node_type="GnbDu", site_id=s.site_id, hub_id=s.hub_id, host=s.host_node or "PHY"))
    for h in sorted(sites.hub_id.unique()):
        nd.append(dict(node_id=f"CUCP-{h}", node_type="GnbCuCp", site_id="", hub_id=h, host="HUB"))
        nd.append(dict(node_id=f"CUUP-{h}", node_type="GnbCuUp", site_id="", hub_id=h, host="HUB"))
    for n in ("EC-N1", "EC-N2"):
        nd.append(dict(node_id=n, node_type="ComputeNode", site_id="", hub_id="", host="EC"))
    nodes = pd.DataFrame(nd)
    return Topology(sites, cells, nodes, links, nbrs)
