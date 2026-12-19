"""Load the interpretation cards: front matter (machine-readable) and body sections (plain language for the LLM)."""
import re
from functools import lru_cache
from pathlib import Path

import yaml

K = Path(__file__).resolve().parents[1] / "knowledge"


def _split(text):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    return yaml.safe_load(m.group(1)), m.group(2).strip()


def _sections(body):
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
    def __init__(self, path):
        self.path = path
        self.meta, self.body = _split(path.read_text())
        self.id = self.meta["id"]
        self.name = self.meta["name"]
        self.sections = _sections(self.body)

    @property
    def role(self):
        return self.meta.get("role", "root")

    def section(self, title):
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
        what = self.section("What it is").split(". ")[0]
        return f"{self.id} {self.name} (role: {self.role}): {what}."


@lru_cache(None)
def all_cards():
    out = {}
    for p in sorted((K / "cards" / "incidents").glob("*.md")):
        c = Card(p)
        out[c.id] = c
    return out


@lru_cache(None)
def checks():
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
    return "\n".join(f"{i} {n} (role: {r})" for i, (n, r) in taxonomy().items())
