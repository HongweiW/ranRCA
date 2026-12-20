"""ranRCA verification UI: a small JSON API over the generated networks, the saved evaluation runs, the knowledge
cards and the live agent, plus the static single-page app in ui/static.

    PYTHONPATH=. .venv/bin/python ui/server.py [--port 8765] [--host 127.0.0.1]

Standard library only (http.server); the harness does the work. Live runs of the agent use the local LLM
(RANRCA_LLM_URL) and are saved in eval/results/live/<net>/<case>-<mode>.json so the UI can show them again.

Role in ranRCA: the verification side. It shows, for any case, what the detector saw, what the model was sent and
answered, the confidence bands and assessment, the grouping against truth, and the code behind each component, so
the user can check the claims in docs/findings.md case by case. It reads saved runs (the latest run per mode and
network) and can run the agent live on one case.

Layout: JSON helpers -> Net (per network: store, cases, truth, runs) -> API handlers -> routing -> HTTP handler.
"""
import argparse
import json
import math
import re
import sys
import threading
import traceback
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harness import detect  # noqa: E402
from harness import kpi as K  # noqa: E402
from harness.agent import Agent  # noqa: E402
from harness.case import CaseView  # noqa: E402
from harness.cards import all_cards, taxonomy  # noqa: E402
from harness.dictionary import alarms as dict_alarms, telemetry as dict_tel  # noqa: E402
from harness.features import Baselines  # noqa: E402
from harness.store import NetStore  # noqa: E402

DATA = ROOT / "data" / "generated"
RES = ROOT / "eval" / "results"
LIVE = RES / "live"
STATIC = Path(__file__).resolve().parent / "static"
SOURCE_DIRS = ("harness", "ranrca", "eval", "generator", "tools", "docs", "ui", "knowledge")
MODES = ["rules", "bare", "tools", "full", "board"]
_lock = threading.Lock()
_run_lock = threading.Lock()


# ---------------------------------------------------------------------------------------------- JSON helpers
def clean(o):
    """Make numpy/pandas values JSON-safe (NaN -> None)."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp, pd.Timedelta)):
        return str(o)
    if o is pd.NaT:
        return None
    return o


# ---------------------------------------------------------------------------------------------- networks
class Net:
    """One generated network: store, baselines, detected cases, truth, saved runs (lazy)."""

    def __init__(self, name):
        """Open the network's store, baselines and truth; cases and runs load on first use."""
        self.name = name
        self.path = DATA / name
        self.store = NetStore(self.path)
        self.base = Baselines(self.store)
        self.truth = json.loads((self.path / "truth.json").read_text())
        self._cases = None
        self._runs = None

    # saved evaluation runs: for each mode, the latest run of this network that has it
    def runs(self):
        """Saved evaluation runs of this network: for each mode, the newest run file that has it (by file name, so a
        rescored or re-explained run supersedes the one it came from).
        """
        if self._runs is None:
            by_mode = {}
            for p in sorted(RES.glob(f"{self.name}-*.json")):
                if not re.match(rf"{re.escape(self.name)}-\d{{8}}-\d{{6}}", p.stem):
                    continue
                try:
                    o = json.loads(p.read_text())
                except Exception:
                    continue
                if Path(o.get("net", "")).name != self.name:
                    continue
                for m, d in o["modes"].items():
                    by_mode[m] = {"run": p.stem, "cases": o["cases"], "match": o["match"], "score": d["score"],
                                  "results": {r["case"]: r for r in d["results"]}}
            self._runs = by_mode
        return self._runs

    def cases(self):
        """Case dicts: from the latest saved run (the ids the results refer to), else a fresh detector scan."""
        if self._cases is None:
            runs = self.runs()
            if runs:
                latest = max(runs.values(), key=lambda r: r["run"])
                self._cases = {c["cid"]: c for c in latest["cases"]}
                self._match = latest["match"]
            else:
                cs = detect.scan(self.store, self.base)
                self._cases = {c.cid: c.to_dict() for c in cs}
                self._match = {}
        return self._cases

    def match(self):
        """Truth instance id -> case id, from the run the cases came from."""
        self.cases()
        return self._match

    def case_obj(self, cid):
        """Rebuild a detect.Case from the saved case dict (for live runs and case views), priority included."""
        d = self.cases()[cid]
        evs = [detect.Event(e["kind"], e["obj"], self.store.site_of(e["obj"]) or e["obj"], pd.Timestamp(e["t0"]),
                            pd.Timestamp(e["t1"]), e["items"]) for e in d["events"]]
        return detect.Case(d["cid"], pd.Timestamp(d["t0"]), pd.Timestamp(d["t1"]), d["sites"], d["cells"], evs,
                           d.get("priority", "normal"), d.get("priority_reason", ""))

    def truth_of_case(self, cid):
        """Truth instances matched to a case."""
        m = self.match()
        bi = {t["iid"]: t for t in self.truth}
        return [bi[i] for i, c in m.items() if c == cid and i in bi]


@lru_cache(None)
def net(name):
    """The Net object of a generated network, created once per server process; KeyError if there is no such network.
    """
    if not (DATA / name / "manifest.json").exists():
        raise KeyError(name)
    with _lock:
        return Net(name)


def net_names():
    """Names of the generated networks under data/generated."""
    return sorted(p.name for p in DATA.iterdir() if (p / "manifest.json").exists())


def live_results(n, cid):
    """Live runs of a case saved by api_run, by mode."""
    out = {}
    d = LIVE / n
    for p in sorted(d.glob(f"{cid}-*.json")) if d.exists() else []:
        out[p.stem.split("-", 1)[1]] = json.loads(p.read_text())
    return out


# ---------------------------------------------------------------------------------------------- API
def api_overview(q):
    """GET /api/overview: networks with their size and fault types, the results summary table, card counts."""
    nets = []
    for n in net_names():
        man = json.loads((DATA / n / "manifest.json").read_text())
        cfg = man["config"]
        truth = json.loads((DATA / n / "truth.json").read_text())
        nets.append({"name": n, "sites": cfg.get("n_sites"), "days": cfg.get("days"), "start": cfg.get("start"),
                     "preset": cfg.get("name"), "truth": len(truth),
                     "faults": sum(1 for t in truth if t["role"] == "root"),
                     "types": sorted({t["incident"] for t in truth if t["role"] == "root"})})
    summary = []
    p = RES / "summary.csv"
    if p.exists():
        summary = pd.read_csv(p).replace({np.nan: None}).to_dict("records")
    return {"nets": nets, "summary": summary, "cards": len(all_cards()), "taxonomy": len(taxonomy())}


def rank_of(roots, incident):
    """1-based rank of incident in the first 3 causes, None if absent."""
    for k, r in enumerate(roots[:3]):
        if r == incident:
            return k + 1
    return None


def api_cases(name, q):
    """GET /api/net/<n>/cases: one row per case with its truth, priority, and per mode the top 3, the rank of the
    truth, the top band, the assessment kind and any link to an earlier case; plus the scores of each run.
    """
    N = net(name)
    runs = N.runs()
    tax = taxonomy()
    rows = []
    for cid, c in N.cases().items():
        tr = N.truth_of_case(cid)
        prim = [t for t in tr if t["role"] in ("root", "benign", "process")]
        row = {"cid": cid, "t0": c["t0"], "t1": c["t1"], "sites": c["sites"], "n_cells": len(c["cells"]),
               "priority": c.get("priority", "normal"), "priority_reason": c.get("priority_reason", ""),
               "kinds": sorted({e["kind"] for e in c["events"]}),
               "truth": [{"iid": t["iid"], "incident": t["incident"], "role": t["role"],
                          "name": tax.get(t["incident"], ("?",))[0]} for t in prim],
               "category": ("fault" if any(t["role"] == "root" for t in prim) else
                            "benign" if prim else "no truth"), "modes": {}}
        live = live_results(name, cid)
        for m in MODES:
            r = (live.get(m) or {}).get("answer") and live[m] or (runs.get(m) or {}).get("results", {}).get(cid)
            if not r:
                continue
            roots = [x["incident"] for x in r["answer"]["ranked_roots"]]
            want = [t["incident"] for t in prim]
            ranks = [rank_of(roots, w) for w in want]
            best = min([x for x in ranks if x], default=None)
            a = r["answer"]
            row["modes"][m] = {"top": roots[:3], "rank": best, "live": m in live,
                               "band": (a["ranked_roots"][0].get("band") if a["ranked_roots"] else None),
                               "assessment": (a.get("assessment") or {}).get("kind"),
                               "linked_to": (a.get("linked_to") or {}).get("case"),
                               "priority": r.get("priority")}
        rows.append(row)
    types = sorted({t["incident"] for r in rows for t in r["truth"]})
    return {"net": name, "cases": rows, "types": [{"id": t, "name": tax.get(t, ("?",))[0]} for t in types],
            "modes": [m for m in MODES if m in runs], "runs": {m: r["run"] for m, r in runs.items()},
            "scores": {m: {k: v for k, v in r["score"].items() if k not in ("rows", "false_alarms")} for m, r in runs.items()},
            "missed": [{"iid": t["iid"], "incident": t["incident"], "start": t["start"], "object": t["object_id"]}
                       for t in N.truth if t["role"] == "root" and not N.match().get(t["iid"])]}


def chart_items(N, view, answers, truth):
    """KPIs and telemetry worth plotting for a case: what the detector fired on, then the signature items of the
    true incident and of the top answers."""
    s = N.store
    cards = all_cards()
    kcols = set(s.kpi.columns)
    tel = set(dict_tel())
    items = []
    for e in view.case.events:
        if e.kind == "kpi":
            for name in e.items:
                items.append((e.obj, name, "kpi", "detector"))
    ids = [t["incident"] for t in truth] + [i for a in answers for i in a[:1]]
    for i in dict.fromkeys(ids):
        c = cards.get(i)
        for sig in (c.meta.get("signature") if c else None) or []:
            n = sig["name"]
            if n in kcols:
                items.append((view.focus[0], n, "kpi", f"{i} expects {sig['expect']}"))
            elif n in tel:
                obj = view._tel_obj(n, s.cell_site[view.focus[0]])
                if obj and s.tel(obj, n) is not None:
                    items.append((obj, n, "tel", f"{i} expects {sig['expect']}"))
    out, seen = [], set()
    for o, n, k, why in items:
        if (o, n) not in seen:
            seen.add((o, n))
            out.append({"obj": o, "name": n, "kind": k, "why": why})
    return out[:14]


def api_case(name, cid, q):
    """GET /api/net/<n>/case/<cid>: everything the case page shows: the case, focus cells, truth, every saved and
    live result, alarms and changes around it, names of every incident mentioned, and the KPIs worth charting.
    """
    N = net(name)
    s = N.store
    c = N.cases()[cid]
    case = N.case_obj(cid)
    view = CaseView(s, N.base, case)
    tax = taxonomy()
    truth = N.truth_of_case(cid)
    results = {}
    for m, r in N.runs().items():
        if cid in r["results"]:
            results[m] = {**r["results"][cid], "source": r["run"]}
    for m, r in live_results(name, cid).items():
        results[m] = {**r, "source": "live"}
    objs = set()
    for st in view.sites:
        objs |= s.objects_of_site(st)
    t0, t1 = pd.Timestamp(c["t0"]), pd.Timestamp(c["t1"])
    pad = pd.Timedelta("6h")
    al = s.alarms_in(objs, t0 - pad, t1 + pad)
    objs2 = set(objs)
    for f in view.focus:
        objs2 |= set(s.neighbours(f))
    ch = s.changes_in(objs2, t0 - pd.Timedelta("48h"), t1 + pad)
    answers = [[x["incident"] for x in r["answer"]["ranked_roots"]] for r in results.values()]
    ids = {t["incident"] for t in truth} | {i for a in answers for i in a[:3]}
    for r in results.values():
        ids |= set(r.get("shortlist") or []) | {x["id"] for x in r.get("signature_scores") or []}
        ids |= {g["incident"] for k in ("grouped_symptoms", "groups_from_model", "groups_dropped_by_gate")
                for g in r["answer"].get(k) or []}
    ids |= {m["incident"] for t in truth for m in t.get("members") or []}
    return clean({
        "net": name, "case": c, "focus": view.focus, "sites": view.sites, "truth": truth,
        "results": results,
        "alarms": al.to_dict("records"), "changes": ch.to_dict("records"),
        "names": {i: {"name": tax.get(i, ("?", "?"))[0], "role": tax.get(i, ("?", "?"))[1]} for i in ids},
        "chart_items": chart_items(N, view, answers, truth),
        "window": {"t0": str(t0 - pad), "t1": str(min(t1, t0 + pd.Timedelta("3D")) + pad)},
    })


def api_series(name, q):
    """GET /api/net/<n>/series: one KPI or telemetry series with its baseline median and spread over a window (state
    series as change points).
    """
    N = net(name)
    s = N.store
    obj, item, kind = q["obj"], q["name"], q.get("kind", "kpi")
    t0, t1 = pd.Timestamp(q["t0"]), pd.Timestamp(q["t1"])
    if kind == "kpi":
        w, med, spr = N.base.kpi(item)
        if obj not in w.columns:
            return {"points": []}
        v, m_, sp = w[obj], med[obj], spr[obj]
        unit = K.SPEC.get(item, ("",))[0]
    else:
        ser = s.tel(obj, item)
        if ser is None:
            return {"points": []}
        if ser.dtype == object:          # a state series (e.g. sync.state): its value at each change
            ser = ser[(ser.index >= t0) & (ser.index < t1)]
            ser = ser[ser.ne(ser.shift())]
            return {"obj": obj, "name": item, "kind": "text", "t0": str(t0), "t1": str(t1),
                    "points": [[str(ts), str(v)] for ts, v in ser.items()]}
        ser = ser[~ser.index.duplicated()]
        v, m_, sp = N.base.series(ser.astype(float))
        unit = (dict_tel().get(item) or {}).get("unit", "")
    sel = (v.index >= t0) & (v.index < t1)
    pts = [[str(ts), clean(a), clean(b), clean(c)] for ts, a, b, c in zip(v.index[sel], v[sel], m_[sel], sp[sel])]
    return {"obj": obj, "name": item, "unit": unit, "points": pts}


def api_run(name, cid, q):
    """POST /api/net/<n>/case/<cid>/run?mode=: run the agent live on one case and save the result. LLM runs are
    serialised (one at a time).
    """
    mode = q.get("mode", "rules")
    if mode not in MODES:
        raise KeyError(mode)
    N = net(name)
    with _run_lock if mode != "rules" else threading.Lock():
        r = Agent(N.store, N.base, mode).run(N.case_obj(cid))
    r = clean(dict(r))
    d = LIVE / name
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{cid}-{mode}.json").write_text(json.dumps(r, default=str))
    return r


def api_cards(q):
    """GET /api/cards: id, name, role, scope and family of every card."""
    return [{"id": c.id, "name": c.name, "role": c.role, "scope": c.meta.get("scope"),
             "family": c.id.split("-")[0]} for c in all_cards().values()]


def api_card(cid, q):
    """GET /api/cards/<id>: one card's front matter and body."""
    c = all_cards()[cid]
    return clean({"id": c.id, "name": c.name, "role": c.role, "meta": c.meta, "body": c.body,
                  "path": str(c.path.relative_to(ROOT))})


def api_source(q):
    """GET /api/source?path=: a source file of the repo (only code, docs and knowledge folders) with its defs and
    constants, for the component pages.
    """
    rel = q["path"]
    p = (ROOT / rel).resolve()
    if not str(p).startswith(str(ROOT)) or p.parts[len(ROOT.parts)] not in SOURCE_DIRS or p.suffix not in (".py", ".md", ".yaml", ".sh"):
        raise PermissionError(rel)
    text = p.read_text()
    defs = [{"line": i + 1, "name": m.group(2), "kind": m.group(1)}
            for i, line in enumerate(text.splitlines()) for m in [re.match(r"\s*(def|class) (\w+)", line)] if m]
    consts = [{"line": i + 1, "text": line} for i, line in enumerate(text.splitlines())
              if re.match(r"^[A-Z][A-Z_0-9]+ = ", line)]
    return {"path": rel, "text": text, "defs": defs, "constants": consts}


def api_detector(name, q):
    """Network-wide view of what the detector found: cases over time, by kind of trigger."""
    N = net(name)
    rows = []
    for cid, c in N.cases().items():
        rows.append({"cid": cid, "t0": c["t0"], "t1": c["t1"], "sites": len(c["sites"]), "cells": len(c["cells"]),
                     "events": len(c["events"]), "kinds": sorted({e["kind"] for e in c["events"]}),
                     "truth": [t["incident"] for t in N.truth_of_case(cid)]})
    cfg = N.store.manifest["config"]
    return {"net": name, "start": cfg["start"], "days": cfg["days"], "cases": rows,
            "sites": clean(N.store.sites[["site_id", "x_km", "y_km", "hub_id", "parent_site", "link_medium"]].to_dict("records"))}


def route(path, q, method):
    """Map an /api/ path to its handler; KeyError (404) for anything else."""
    parts = [p for p in path.split("/") if p][1:]           # drop "api"
    if parts == ["overview"]:
        return api_overview(q)
    if parts == ["cards"]:
        return api_cards(q)
    if len(parts) == 2 and parts[0] == "cards":
        return api_card(parts[1], q)
    if parts == ["source"]:
        return api_source(q)
    if len(parts) >= 2 and parts[0] == "net":
        n = parts[1]
        if parts[2:] == ["cases"]:
            return api_cases(n, q)
        if parts[2:] == ["series"]:
            return api_series(n, q)
        if parts[2:] == ["detector"]:
            return api_detector(n, q)
        if len(parts) == 4 and parts[2] == "case":
            return api_case(n, parts[3], q)
        if len(parts) == 5 and parts[2] == "case" and parts[4] == "run" and method == "POST":
            return api_run(n, parts[3], q)
    raise KeyError(path)


class Handler(BaseHTTPRequestHandler):
    """Serves /api/ as JSON (404 / 403 / 500 with an error message) and everything else from ui/static (unknown paths get
    the app).
    """
    def log_message(self, fmt, *a):
        """Silence the per-request access log."""
        pass

    def _send(self, code, body, ctype):
        """Send one response with no caching (the app always shows the newest runs)."""
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _api(self, method):
        """Parse the query, route it, and turn exceptions into HTTP errors."""
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            out = route(u.path, q, method)
            self._send(200, json.dumps(out, default=str).encode(), "application/json")
        except (KeyError, FileNotFoundError) as e:
            self._send(404, json.dumps({"error": f"not found: {e}"}).encode(), "application/json")
        except PermissionError as e:
            self._send(403, json.dumps({"error": f"not allowed: {e}"}).encode(), "application/json")
        except Exception as e:
            traceback.print_exc()
            self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json")

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api("GET")
        rel = urlparse(self.path).path.lstrip("/") or "index.html"
        p = (STATIC / rel).resolve()
        if not str(p).startswith(str(STATIC)) or not p.is_file():
            p = STATIC / "index.html"
        ctype = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}.get(
            p.suffix, "application/octet-stream")
        self._send(200, p.read_bytes(), ctype + "; charset=utf-8")

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._api("POST")
        self._send(404, b"", "text/plain")


def main():
    """Start the threaded server (default 127.0.0.1:8765)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"ranRCA UI on http://{a.host}:{a.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
