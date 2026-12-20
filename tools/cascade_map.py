#!/usr/bin/env python3
"""Build the incident cascade and confusability map from the cards' front matter.

Edges:
  cause -> effect   if the effect is listed in the cause's `effects`, or the cause in the effect's `causes`.
  confusable pair   if either card lists the other in `confused_with`.

Run:
  python3 tools/cascade_map.py           check symmetry and write knowledge/cascade_map.md
  python3 tools/cascade_map.py --fix     first make the front matter symmetric (adds the missing reverse ids)
  python3 tools/cascade_map.py --check   exit 1 if any card is not symmetric (used by lint)

Role in ranRCA: keeps the cards' causes / effects / confused_with lists symmetric (lint_knowledge.py calls
asymmetries()), and writes the map the review and docs show. The harness reads the same lists from the cards directly
(grouping, explain links, cascade gate).
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CARDS = ROOT / "knowledge" / "cards" / "incidents"
OUT = ROOT / "knowledge" / "cascade_map.md"
FM = re.compile(r"^---\n(.*?)\n---\n", re.S)
DOMAINS = ["PWR", "ENV", "TRN", "CMP", "SIG", "CORE", "RAN", "RNX", "SVC"]
LAYER = {"PWR": "Infrastructure", "ENV": "Infrastructure", "TRN": "Transport", "CMP": "Compute",
         "SIG": "Signalling / core boundary", "CORE": "Signalling / core boundary",
         "RAN": "RAN", "RNX": "RAN", "SVC": "Service entry"}


def load():
    """Front matter of every incident card by id, with its file path (for --fix)."""
    cards = {}
    for p in sorted(CARDS.glob("*.md")):
        fm = yaml.safe_load(FM.match(p.read_text()).group(1))
        fm["_path"] = p
        cards[fm["id"]] = fm
    return cards


def graph(cards):
    """Cause -> effect, effect -> cause and confusable adjacency sets, taking both directions of every listed link."""
    eff, conf = defaultdict(set), defaultdict(set)
    for a, f in cards.items():
        for b in f.get("effects") or []:
            eff[a].add(b)
        for b in f.get("causes") or []:
            eff[b].add(a)
        for b in f.get("confused_with") or []:
            conf[a].add(b)
            conf[b].add(a)
    cau = defaultdict(set)
    for a, bs in eff.items():
        for b in bs:
            cau[b].add(a)
    return eff, cau, conf


def asymmetries(cards):
    """(card, list, missing ids) for every causes / effects / confused_with list that lacks the reverse of a link stated
    elsewhere.
    """
    eff, cau, conf = graph(cards)
    out = []
    for a, f in cards.items():
        for key, want in (("causes", cau[a]), ("effects", eff[a]), ("confused_with", conf[a])):
            missing = sorted(want - set(f.get(key) or []))
            if missing:
                out.append((a, key, missing))
    return out


def fix(cards):
    """Append the missing reverse ids to the cards' front matter lines; returns how many were added."""
    n = 0
    for a, key, missing in asymmetries(cards):
        p = cards[a]["_path"]
        text = p.read_text()
        cur = list(cards[a].get(key) or [])
        new = cur + [m for m in missing if m not in cur]
        line = re.compile(rf"^{key}:.*$", re.M)
        if not line.search(text.split("\n---\n", 1)[0] + "\n"):
            raise SystemExit(f"{a}: no `{key}:` line to fix")
        head, body = text.split("\n---\n", 1)
        head = line.sub(f"{key}: [{', '.join(new)}]", head, count=1)
        p.write_text(head + "\n---\n" + body)
        cards[a][key] = new
        n += len(missing)
    return n


def dom(i):
    """The domain prefix of an incident id (RAN, PWR, ...)."""
    return i.split("-")[0]


def mermaid_domains(cards, eff):
    """Mermaid flowchart of cause -> effect link counts between domains."""
    count = defaultdict(int)
    for a, bs in eff.items():
        for b in bs:
            if dom(a) != dom(b):
                count[(dom(a), dom(b))] += 1
    lines = ["```mermaid", "flowchart LR"]
    for d in DOMAINS:
        n = sum(1 for i in cards if dom(i) == d)
        lines.append(f'  {d}["{d} ({n})"]')
    for (a, b), c in sorted(count.items(), key=lambda x: -x[1]):
        lines.append(f"  {a} -->|{c}| {b}")
    lines.append("```")
    return lines


def mermaid_roots(cards, eff, roots):
    """The cascades below a few root incidents, two levels deep."""
    lines = ["```mermaid", "flowchart LR"]
    seen, edges = set(), set()
    for r in roots:
        frontier = [r]
        for _ in range(2):
            nxt = []
            for a in frontier:
                for b in sorted(eff[a]):
                    edges.add((a, b))
                    nxt.append(b)
            frontier = nxt
    for a, b in sorted(edges):
        for x in (a, b):
            if x not in seen:
                seen.add(x)
                lines.append(f'  {x.replace("-", "_")}["{x} {cards[x]["name"]}"]')
        lines.append(f'  {a.replace("-", "_")} --> {b.replace("-", "_")}')
    lines.append("```")
    return lines


def write_map(cards):
    """Write knowledge/cascade_map.md: domain view, example cascades, roots and leaves, the per-incident table and
    cross-layer confusable pairs.
    """
    eff, cau, conf = graph(cards)
    roles = defaultdict(list)
    for i, f in cards.items():
        roles[f["role"]].append(i)
    n_eff = sum(len(v) for v in eff.values())
    n_conf = sum(len(v) for v in conf.values()) // 2
    L = ["# Cascade and confusability map",
         "",
         "*Generated by `tools/cascade_map.py` from the cards' front matter. Do not edit; edit the cards.*",
         "",
         f"{len(cards)} incidents, {n_eff} cause → effect links, {n_conf} confusable pairs.",
         "",
         "How the RCA engine uses it:",
         "- **Grouping.** When several incidents are active together, an incident whose cause is also active is grouped",
         "  under that cause (\"cell down → many impacts\"). The root is the active incident with no active cause.",
         "- **Shortlist expansion.** A signature match on a symptom pulls its causes into the shortlist; a match on any",
         "  incident pulls in what it is confused with, so the discriminating tests get asked.",
         "",
         "## Domain view",
         "",
         "Number of cause → effect links between domains (links inside a domain not shown).",
         ""]
    L += mermaid_domains(cards, eff)
    L += ["", "## Example cascades", "",
          "Two levels below some infrastructure roots.", ""]
    L += mermaid_roots(cards, eff, ["PWR-001", "TRN-001", "CMP-003"])
    L += ["", "Two levels below some silent RAN roots.", ""]
    L += mermaid_roots(cards, eff, ["RNX-001", "RNX-002", "RNX-018"])
    L += ["", "## Roots and leaves", ""]
    roots = sorted(i for i in cards if not cau[i])
    leaves = sorted(i for i in cards if not eff[i])
    hubs = sorted(cards, key=lambda i: -(len(cau[i]) + len(eff[i])))[:10]
    L += [f"- **No known cause (pure roots):** {', '.join(roots)}",
          f"- **No effect inside ranRCA (leaves):** {', '.join(leaves)}",
          f"- **Most connected:** {', '.join(f'{i} ({len(cau[i])} in, {len(eff[i])} out)' for i in hubs)}",
          "", "## Per incident", "",
          "| ID | Name | Role | Caused by | Leads to | Confused with |",
          "|---|---|---|---|---|---|"]
    for d in DOMAINS:
        for i in sorted(x for x in cards if dom(x) == d):
            f = cards[i]
            L.append(f"| {i} | {f['name']} | {f['role']} | {', '.join(sorted(cau[i])) or '-'} | "
                     f"{', '.join(sorted(eff[i])) or '-'} | {', '.join(sorted(conf[i])) or '-'} |")
    L += ["", "## Most-confused pairs across domains", "",
          "Pairs whose cards sit in different layers: the hardest boundaries, worth a discriminating test each.", "",
          "| Pair | Layers |", "|---|---|"]
    pairs = sorted({tuple(sorted((a, b))) for a, bs in conf.items() for b in bs if LAYER[dom(a)] != LAYER[dom(b)]})
    for a, b in pairs:
        L.append(f"| {a} {cards[a]['name']} ↔ {b} {cards[b]['name']} | {LAYER[dom(a)]} / {LAYER[dom(b)]} |")
    OUT.write_text("\n".join(L) + "\n")
    return n_eff, n_conf


def main():
    """- -fix adds reverse links, --check fails on asymmetric lists; otherwise rebuild the map."""
    cards = load()
    if "--fix" in sys.argv:
        print(f"added {fix(cards)} reverse ids")
        cards = load()
    asym = asymmetries(cards)
    if "--check" in sys.argv:
        for a, key, missing in asym:
            print(f"ERROR: {a}.md: `{key}` misses reverse links {missing}")
        sys.exit(1 if asym else 0)
    n_eff, n_conf = write_map(cards)
    print(f"wrote {OUT.relative_to(ROOT)}: {n_eff} links, {n_conf} confusable pairs; {len(asym)} asymmetric lists")


if __name__ == "__main__":
    main()
