"""Export the verification UI as one self-contained HTML file that works offline, with no server.

    PYTHONPATH=. .venv/bin/python tools/export_ui_snapshot.py                  # curated example cases
    PYTHONPATH=. .venv/bin/python tools/export_ui_snapshot.py --all            # every case (large, slow)
    PYTHONPATH=. .venv/bin/python tools/export_ui_snapshot.py --nets net1,net2 --out /tmp/ui.html

It calls the UI server's own API handlers (ui/server.py route()) for the overview, the cards, the component source
files, every network's case list and detector view, and, for a chosen set of example cases, the case page and every
KPI series it charts. The answers are embedded as `window.RANRCA_SNAPSHOT`, together with ui/static's CSS and JS,
into one HTML file. app.js sees the snapshot and reads from it instead of fetching /api/; live runs are hidden and
cases outside the snapshot are dimmed in the case list.

Role in ranRCA: the shareable, offline form of the verification UI, which doubles as the detailed explainer next to
docs/explainer/index.html. Re-run it after new evaluation runs or UI changes; it reads the same saved runs the server
does (latest run per mode and network). Live runs from eval/results/live/ are left out unless --live: they are local,
uncommitted and may be older than the saved runs, yet the server would show them in place of the saved ones.

Example cases per network (unless --all): for each truth incident type, the first case where it appears, plus one
where the full mode ranked it 2-3 and one where it missed it; up to 3 cases with no truth; up to 2 low-priority
cases; up to 2 cases linked to an earlier case, with the earlier case; and the explainer's case (FEATURED).
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ui"))

import server as S  # noqa: E402  (ui/server.py)

STATIC = ROOT / "ui" / "static"
OUT = ROOT / "docs" / "explainer" / "ui-snapshot.html"
FEATURED = {"net2": ["C010"]}        # the case docs/explainer/index.html walks through; its footer links to it


def key(path, q=None):
    """The lookup key app.js builds (snapKey): path, then the query sorted by name, values unencoded."""
    if not q:
        return path
    return path + "?" + "&".join(f"{k}={q[k]}" for k in sorted(q))


def get(data, path, q=None):
    """Call the server's handler for GET /api/<path> and store its answer under the app's key."""
    out = S.route("/api/" + path, dict(q or {}), "GET")
    data[key(path, q)] = json.loads(json.dumps(out, default=str))   # what the server would send
    return data[key(path, q)]


def pick_cases(C):
    """The example cases of one network (see the module doc)."""
    rows = C["cases"]
    mode = "full" if "full" in C["modes"] else (C["modes"][0] if C["modes"] else "rules")
    keep = []

    def add(cid):
        if cid and cid not in keep:
            keep.append(cid)

    types = sorted({t["incident"] for r in rows for t in r["truth"]})
    for ty in types:
        withit = [r for r in rows if any(t["incident"] == ty for t in r["truth"])]
        add(withit[0]["cid"])
        rank = lambda r: (r["modes"].get(mode) or {}).get("rank")       # noqa: E731
        add(next((r["cid"] for r in withit if rank(r) in (2, 3)), None))
        add(next((r["cid"] for r in withit if r["modes"].get(mode) and not rank(r)), None))
    for r in [r for r in rows if r["category"] == "no truth"][:3]:
        add(r["cid"])
    for r in [r for r in rows if r["priority"] == "low"][:2]:
        add(r["cid"])
    for r in [r for r in rows if (r["modes"].get(mode) or {}).get("linked_to")][:2]:
        add(r["cid"])
        add(r["modes"][mode]["linked_to"])
    for cid in FEATURED.get(C["net"], []):
        add(cid)
    order = {r["cid"]: k for k, r in enumerate(rows)}
    return sorted((c for c in keep if c in order), key=order.get)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--nets", help="comma-separated networks (default: all in data/generated)")
    ap.add_argument("--all", action="store_true", help="every case, not only the examples")
    ap.add_argument("--live", action="store_true", help="include live runs from eval/results/live/")
    a = ap.parse_args()
    if not a.live:
        S.live_results = lambda n, cid: {}      # the handlers then use the saved runs only

    data = {}
    ov = get(data, "overview")
    nets = a.nets.split(",") if a.nets else [n["name"] for n in ov["nets"]]
    if a.nets:                                   # keep the network selector to what is in the snapshot
        ov["nets"] = [n for n in ov["nets"] if n["name"] in nets]
    cards = get(data, "cards")
    for c in cards:
        get(data, f"cards/{c['id']}")
    files = sorted({f for m in re.finditer(r"files:\s*\[([^\]]*)\]", (STATIC / "components.js").read_text())
                    for f in re.findall(r"'([^']+)'", m.group(1))})
    for f in files:
        get(data, "source", {"path": f})

    snap_cases = []
    for n in nets:
        C = get(data, f"net/{n}/cases")
        get(data, f"net/{n}/detector")
        cids = [r["cid"] for r in C["cases"]] if a.all else pick_cases(C)
        for k, cid in enumerate(cids):
            D = get(data, f"net/{n}/case/{cid}")
            for it in D["chart_items"]:
                get(data, f"net/{n}/series", {"obj": it["obj"], "name": it["name"], "kind": it["kind"],
                                              "t0": D["window"]["t0"], "t1": D["window"]["t1"]})
            snap_cases.append(f"{n}/{cid}")
            print(f"\r{n}: {k + 1}/{len(cids)} cases", end="", file=sys.stderr, flush=True)
        print(file=sys.stderr)

    snap = {"taken": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "n_cases": len(snap_cases),
            "cases": snap_cases, "data": data}
    blob = json.dumps(snap, separators=(",", ":")).replace("</", "<\\/")

    def inline_js(name):
        return "<script>\n" + (STATIC / name).read_text().replace("</script", "<\\/script") + "\n</script>"

    html = (STATIC / "index.html").read_text()
    html = html.replace("<title>ranRCA · verification UI</title>", "<title>ranRCA · verification UI (offline snapshot)</title>")
    html = html.replace('<link rel="stylesheet" href="/style.css">', "<style>\n" + (STATIC / "style.css").read_text() + "\n</style>")
    scripts = ('<script src="/charts.js"></script>\n<script src="/components.js"></script>\n<script src="/app.js"></script>')
    assert scripts in html, "ui/static/index.html script tags changed: update export_ui_snapshot.py"
    html = html.replace(scripts, "<script>window.RANRCA_SNAPSHOT = " + blob + ";</script>\n"
                        + "\n".join(inline_js(f) for f in ("charts.js", "components.js", "app.js")))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(html)
    print(f"{a.out}: {len(snap_cases)} cases on {len(nets)} networks, {len(data)} API answers, "
          f"{a.out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
