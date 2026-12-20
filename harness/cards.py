"""Load the interpretation cards: front matter (machine-readable) and body sections (plain language for the LLM).

Role in ranRCA: the knowledge side of every decision. The front matter (signature, causes, effects,
confused_with, scope, severity_item) drives the code tools: shortlist, grouping, the cascade gate, the explain step's
links and the linking of repeat cases. The body sections are what the LLM reads (Card.compact() goes into the deciding
prompt). The cards are the source of truth (brief decision 11); tools/lint_knowledge.py checks them.
"""
import re
from functools import lru_cache
from pathlib import Path

import yaml

K = Path(__file__).resolve().parents[1] / "knowledge"


def _split(text):
    """Split a card file into its YAML front matter (dict) and its Markdown body."""
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    return yaml.safe_load(m.group(1)), m.group(2).strip()


def _sections(body):
    """Markdown body -> {'## heading': text} so code can pick sections by title (fingerprint, look-alikes...)."""
    out, cur = {}, None
    for line in body.splitlines():
        h = re.match(r"^## (.+)$", line)
        if h:
            cur = h.group(1).strip()
            out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


class Card:
    """One incident card: meta (front matter), body, and section accessors for the tools and the prompt."""
    def __init__(self, path):
        self.path = path
        self.meta, self.body = _split(path.read_text())
        self.id = self.meta["id"]
        self.name = self.meta["name"]
        self.sections = _sections(self.body)

    @property
    def role(self):
        """root, symptom, benign or process (the taxonomy's roles); 'root / symptom' cards can be either."""
        return self.meta.get("role", "root")

    def section(self, title):
        """Text of the first section whose heading starts with title (case-insensitive); empty if none."""
        for k, v in self.sections.items():
            if k.lower().startswith(title.lower()):
                return v
        return ""

    def fingerprint(self):
        """Fingerprint bullets as separate tests."""
        txt = self.section("Fingerprint")
        items, cur = [], None
        for line in txt.splitlines():
            if line.startswith("- "):
                cur = line[2:].strip()
                items.append(cur)
            elif line.startswith("  ") and items:
                items[-1] += " " + line.strip()
        return items

    def lookalikes(self):
        """Rows of the 'Telling it apart' table: (look-alike, discriminator, this-card-if)."""
        rows = []
        for line in self.section("Telling it apart").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and not set(cells[0]) <= set("-: ") and not cells[0].lower().startswith("look-alike"):
                rows.append(tuple(cells[:3]))
        return rows

    def compact(self):
        """What the LLM gets when it tests this card: what it is, fingerprint, look-alikes, probable causes, cascade."""
        parts = [f"### {self.id} {self.name} (role: {self.role})",
                 "What it is: " + self.section("What it is"),
                 "Fingerprint:\n" + self.section("Fingerprint"),
                 "Telling it apart:\n" + self.section("Telling it apart"),
                 "Probable causes:\n" + self.section("Probable causes"),
                 "Cascade:\n" + self.section("Cascade"),
                 "Pitfalls:\n" + self.section("Pitfalls")]
        return "\n\n".join(p for p in parts if p.strip())

    def oneline(self):
        """Id, name, role and the first sentence of 'What it is': one line per card for compact listings."""
        what = self.section("What it is").split(". ")[0]
        return f"{self.id} {self.name} (role: {self.role}): {what}."


@lru_cache(None)
def all_cards():
    """Every incident card by id, parsed once per process (92 cards). Used by every tool that reads knowledge."""
    out = {}
    for p in sorted((K / "cards" / "incidents").glob("*.md")):
        c = Card(p)
        out[c.id] = c
    return out


@lru_cache(None)
def checks():
    """The shared check cards (CHK-*: reusable procedures such as the IoT-shape check) by id."""
    out = {}
    for p in sorted((K / "cards" / "checks").glob("*.md")):
        meta, body = _split(p.read_text())
        out[meta["id"]] = body
    return out


@lru_cache(None)
def taxonomy():
    """id -> (name, role) for every incident in the taxonomy."""
    rows = re.findall(r"^\| ((?:RAN|SVC|PWR|ENV|TRN|CMP|SIG|CORE|RNX)-\d{3}) \| ([^|]+)\| ([^|]+)\|",
                      (K / "taxonomy.md").read_text(), re.M)
    return {i: (n.strip(), r.strip()) for i, n, r in rows}


def taxonomy_text():
    """The taxonomy as one line per incident: what the bare ablation mode gets instead of cards."""
    return "\n".join(f"{i} {n} (role: {r})" for i, (n, r) in taxonomy().items())
