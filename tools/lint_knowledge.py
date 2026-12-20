#!/usr/bin/env python3
"""Consistency checks for the knowledge base (dictionary + cards).

Run: python3 tools/lint_knowledge.py            exits 1 if any error was found
Checks:
  dictionary  every file parses; every `per` names a known expansion; KPI formulas only use known counters;
              reports the expanded counter count per cell (target: about 300).
  cards       front matter parses; every counter / KPI / alarm / change / telemetry name a card uses exists in the
              dictionary; every incident referenced (cascade links, rule-outs) exists in the taxonomy;
              every incident of the taxonomy has a card.

Role in ranRCA: the guard on the source of truth. Every name a card cites must exist in the dictionary, since the case
view can only resolve dictionary names; run it after any card or dictionary edit (it also runs the cascade symmetry
check).
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
K = ROOT / "knowledge"
D = K / "dictionary"
errors, warnings = [], []


def load(name):
    """Parse one YAML file of knowledge/dictionary."""
    return yaml.safe_load((D / name).read_text())


def expand(name, spec, expansions):
    """Expanded sub-counter names of one counter (the counter itself if it has no `per`)."""
    names = [name]
    for p in spec.get("per", []) or []:
        if isinstance(p, dict):
            (_, values), = p.items()
        else:
            if p not in expansions:
                errors.append(f"pm_counters: {name}: unknown expansion {p!r}")
                continue
            values = expansions[p]
        names = [f"{n}.{v}" for n in names for v in values]
    return names


def dictionary():
    """The dictionary with every counter expanded over its dimensions (per bin, per branch...), and the per-cell /
    per-node counts.
    """
    pm = load("pm_counters.yaml")
    exp, counters = pm["expansions"], pm["counters"]
    expanded = {}
    for n, spec in counters.items():
        for e in expand(n, spec, exp):
            expanded[e] = n
    cell_scopes = {"NRCellDU", "NRCellCU"}
    per_cell = sum(1 for e, n in expanded.items() if counters[n]["scope"] in cell_scopes)
    per_node = len(expanded) - per_cell
    kpis = load("kpis.yaml")["kpis"]
    alarms = load("fm_alarms.yaml")["alarms"]
    changes = load("change_events.yaml")["events"]
    tel = load("telemetry.yaml")["telemetry"]
    names = set(counters) | set(expanded)
    return {"counters": counters, "expanded": expanded, "kpis": kpis, "alarms": alarms, "changes": changes,
            "telemetry": tel, "per_cell": per_cell, "per_node": per_node}


def taxonomy_ids():
    """Incident ids in the order of knowledge/taxonomy.md."""
    ids = re.findall(r"^\| ((?:RAN|SVC|PWR|ENV|TRN|CMP|SIG|CORE|RNX)-\d{3}) \|", (K / "taxonomy.md").read_text(), re.M)
    return ids


def known_name(tok, d):
    """Exact match: a KPI, alarm, change, telemetry series, base counter or expanded sub-counter.
    A sub-counter that sums over the remaining dimensions is allowed (e.g. DRB.EstabSucc.5QI1 for
    DRB.EstabSucc per 5QI and S-NSSAI)."""
    if tok in d["kpis"] or tok in d["alarms"] or tok in d["changes"] or tok in d["telemetry"]:
        return True
    if tok in d["counters"] or tok in d["expanded"]:
        return True
    parts = tok.split(".")
    for n in d["counters"]:
        if tok.startswith(n + "."):
            want = tok[len(n) + 1:].split(".")
            return any(e.startswith(n + ".") and all(w in e[len(n) + 1:].split(".") for w in want)
                       for e in d["expanded"])
    return False


def cards(d, ids):
    """Check every incident card: front matter parses, id in the taxonomy, every cited dictionary name, check card and
    incident id exists, signature items and expectations are valid. Errors and warnings go to the module lists.
    """
    cdir = K / "cards" / "incidents"
    have = {}
    for p in sorted(cdir.glob("*.md")):
        text = p.read_text()
        m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        if not m:
            errors.append(f"{p.name}: no front matter")
            continue
        try:
            fm = yaml.safe_load(m.group(1))
        except yaml.YAMLError as e:
            errors.append(f"{p.name}: front matter: {e}")
            continue
        have[fm.get("id")] = (p, fm, text)
    for i in ids:
        if i not in have:
            warnings.append(f"no card yet for {i}")
    for i, (p, fm, text) in have.items():
        if i not in ids:
            errors.append(f"{p.name}: id {i} not in taxonomy")
        # every `name` in backticks that looks like a dictionary item must exist
        for tok in set(re.findall(r"`([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_\-]+)+|[A-Z][A-Z0-9_]{3,}|[a-z][a-z0-9_]+_[a-z0-9_]+)`", text)):
            looks_dict = (re.match(r"^(VS|RRC|DRB|RRU|TB|CARR|MR|L1M|RACH|MM|HO|PAG|PEE|OEU|QF|UECNTX|GTP)\.", tok)
                          or re.match(r"^(pwr|env|trn|fh|sync|cmp|obs|ext)\.", tok)
                          or re.match(r"^[A-Z][A-Z0-9]+(_[A-Z0-9]+)+$", tok))
            if looks_dict and not known_name(tok, d):
                errors.append(f"{p.name}: unknown dictionary name `{tok}`")
        for chk in set(re.findall(r"\b(CHK-[A-Z0-9-]+[A-Z0-9])\b", text)) | set(fm.get("checks") or []):
            if not (K / "cards" / "checks" / f"{chk}.md").exists():
                errors.append(f"{p.name}: references unknown check {chk}")
        for key in ("causes", "effects", "confused_with"):
            for ref in fm.get(key) or []:
                if ref not in ids:
                    errors.append(f"{p.name}: {key}: unknown incident {ref}")
        for ref in set(re.findall(r"\b((?:RAN|SVC|PWR|ENV|TRN|CMP|SIG|CORE|RNX)-\d{3})\b", text)):
            if ref not in ids:
                errors.append(f"{p.name}: references unknown incident {ref}")
        for key in ("evidence", "role", "name"):
            if key not in fm:
                errors.append(f"{p.name}: front matter misses `{key}`")
        for sig in fm.get("signature") or []:
            if not known_name(sig.get("name", ""), d):
                errors.append(f"{p.name}: signature: unknown `{sig.get('name')}`")
            if sig.get("expect") not in {"high", "low", "rise", "drop", "zero", "present", "absent", "normal", "missing"}:
                errors.append(f"{p.name}: signature: bad expect {sig.get('expect')!r} for {sig.get('name')}")
        for kind in ("kpis", "counters", "alarms", "changes", "telemetry"):
            for tok in (fm.get("evidence") or {}).get(kind, []) or []:
                if not known_name(tok, d):
                    errors.append(f"{p.name}: evidence.{kind}: unknown `{tok}`")
    return have


def main():
    """Run all checks, print the dictionary and taxonomy counts, exit 1 on any error."""
    d = dictionary()
    for k, v in d["kpis"].items():
        f = v["formula"].split("#")[0]
        for tok in re.findall(r"\b(?:[A-Z][A-Za-z0-9]*|VS)\.[A-Za-z0-9.\-]+", f):
            if not known_name(tok.rstrip("."), d):
                errors.append(f"kpis: {k}: unknown counter {tok}")
    ids = taxonomy_ids()
    have = cards(d, ids)
    print(f"dictionary: {len(d['counters'])} counters, {d['per_cell']} per cell after expansion, "
          f"{d['per_node']} per node; {len(d['kpis'])} KPIs, {len(d['alarms'])} alarms, "
          f"{len(d['changes'])} change types, {len(d['telemetry'])} telemetry series")
    print(f"taxonomy: {len(ids)} incidents, {len(set(ids))} unique; cards: {len(have)}")
    if not errors:  # the cascade checks need parseable cards
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import cascade_map
        for a, key, missing in cascade_map.asymmetries(cascade_map.load()):
            errors.append(f"{a}.md: `{key}` misses reverse links {missing} (run tools/cascade_map.py --fix)")
    for w in warnings[:10]:
        print("warning:", w)
    if len(warnings) > 10:
        print(f"warning: ... {len(warnings) - 10} more")
    for e in errors:
        print("ERROR:", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
