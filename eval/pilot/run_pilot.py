#!/usr/bin/env python3
"""M1 step 3 pilot: can Nemotron use the interpretation cards?

For every hand-made anomaly summary in scenarios/, ask the local Nemotron (vLLM, OpenAI API) for ranked root causes,
in two modes:
  bare   the taxonomy (one line per incident) and the summary only
  cards       the same plus all pilot incident cards and shared check cards in one prompt
  structured  two turns as the harness will do it: shortlist 5 candidates, then test each candidate against its card
              (fingerprint bullets and look-alike rows) before ranking
Each scenario runs `--runs` times per mode. Scores: top-1 / top-3 on the root incident, and recall of the
cascade incidents the summary should be grouped under that root.

Run: .venv/bin/python eval/pilot/run_pilot.py [--runs 3] [--think]
Writes eval/pilot/results/<timestamp>.json and prints a table.

Role in ranRCA: the M1 go / no-go test that the cards help the model at all, kept as a record (results in
docs/findings.md). The prompts here are the pilot's and are left as they were; the harness's own prompts live in
harness/agent.py. It talks to vLLM directly rather than through harness/llm.py.
"""
import argparse
import json
import re
import time
from pathlib import Path

import yaml
from openai import OpenAI

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
K = ROOT / "knowledge"
client = OpenAI(base_url="http://localhost:8000/v1", api_key="none")

SYSTEM = """You are a NOC root-cause analyst for a 5G NR SA radio network.
You get an anomaly summary prepared by data tools (counters already compared with their baseline), and reference
material. Decide which incident is the ROOT, why, and which other incidents in the summary are consequences of it.

Rules:
- Use only incident ids from the taxonomy.
- The root is the earliest fault that explains the rest. Symptoms (congestion, HO failures, outages caused by power)
  are grouped under the root, not ranked as roots.
- A benign explanation (data gap, special event) can be the root if no fault is needed to explain the data.
- Cite the data items that decided it.

Answer with one JSON object only, no other text:
{"ranked_roots": [{"incident": "<id>", "probable_cause": "<short>", "confidence": <0..1>, "evidence": ["..."]}],
 "grouped_symptoms": [{"incident": "<id>", "where": "<cells or site>", "because": "<short>"}],
 "summary": "<two sentences>"}
Give 3 ranked roots, most likely first."""


def taxonomy_lines():
    """One line per taxonomy incident (id, name, role) parsed from knowledge/taxonomy.md."""
    rows = re.findall(r"^\| ((?:RAN|SVC|PWR|ENV|TRN|CMP|SIG|CORE|RNX)-\d{3}) \| ([^|]+)\| ([^|]+)\|",
                      (K / "taxonomy.md").read_text(), re.M)
    return "\n".join(f"{i} {n.strip()} (role: {r.strip()})" for i, n, r in rows)


def cards_text():
    """The bodies of every incident and check card joined into one block (the 'cards' mode reference)."""
    parts = []
    for p in sorted((K / "cards" / "incidents").glob("*.md")) + sorted((K / "cards" / "checks").glob("*.md")):
        body = re.sub(r"^---\n.*?\n---\n", "", p.read_text(), flags=re.S)  # the body is what the model needs
        parts.append(body.strip())
    return "\n\n-----\n\n".join(parts)


def card_paths():
    """id -> path of every card (incident and check)."""
    out = {}
    for p in list((K / "cards" / "incidents").glob("*.md")) + list((K / "cards" / "checks").glob("*.md")):
        out[p.stem] = p
    return out


def card_body(p):
    """A card's Markdown body without its YAML front matter."""
    return re.sub(r"^---\n.*?\n---\n", "", p.read_text(), flags=re.S).strip()


def card_meta(p):
    """A card's YAML front matter as a dict."""
    return yaml.safe_load(re.match(r"^---\n(.*?)\n---\n", p.read_text(), re.S).group(1))


SHORTLIST = """You are a NOC root-cause analyst for a 5G NR SA network. Read the anomaly summary and pick the 5 incident
types from the taxonomy that could be the ROOT of what the summary shows. Include benign explanations if they fit.
Answer with one JSON object only: {"candidates": ["<id>", ...]}"""

STRUCTURED = """You are a NOC root-cause analyst for a 5G NR SA radio network. You have an anomaly summary, a shortlist of
candidate root incidents, and interpretation cards. Work in two steps and show both in your JSON answer.

Step 1 - test every candidate. For each candidate with a card, take its Fingerprint bullets and each row of its
"Telling it apart" table. For each one, quote the value from the summary and mark it "supports", "contradicts" or
"no data". Do not assume data that the summary does not contain. Candidates without a card: test them against their
taxonomy description only.
Step 2 - decide. The root is the candidate with the most decisive support and no decisive contradiction. Symptoms it
caused (outages from power loss, neighbour congestion, HO failures) are grouped under it, not ranked as roots.

Answer with one JSON object only:
{"tests": [{"candidate": "<id>", "item": "<fingerprint bullet or look-alike row>", "data": "<value from summary>",
            "verdict": "supports|contradicts|no data"}],
 "ranked_roots": [{"incident": "<id>", "probable_cause": "<short>", "confidence": <0..1>, "evidence": ["..."]}],
 "grouped_symptoms": [{"incident": "<id>", "where": "<cells or site>", "because": "<short>"}],
 "summary": "<two sentences>"}
Give 3 ranked roots, most likely first."""


def chat(msgs, think, max_tokens=8000):
    """One Nemotron call; returns the answer text after any thinking block, and the prompt and completion token counts.
    """
    r = client.chat.completions.create(model="nemotron", messages=msgs, temperature=0.3, top_p=0.95,
                                       max_tokens=max_tokens,
                                       extra_body={"chat_template_kwargs": {"enable_thinking": think}})
    content = r.choices[0].message.content or ""
    if "</think>" in content:
        content = content.split("</think>", 1)[1]
    return content, r.usage.prompt_tokens, r.usage.completion_tokens


def ask_structured(summary, think):
    """Two turns, as the harness will do it: shortlist candidates, then test each against its card."""
    t0 = time.time()
    tax = f"TAXONOMY\n{taxonomy_lines()}"
    c1, pt1, ct1 = chat([{"role": "system", "content": SHORTLIST},
                         {"role": "user", "content": f"{tax}\n\n=====\n\n{summary}"}], think, 3000)
    cands = (parse(c1) or {}).get("candidates", [])[:6]
    paths = card_paths()
    cards, checks = [], []
    for c in cands:
        if c in paths:
            cards.append(card_body(paths[c]))
            for chk in card_meta(paths[c]).get("checks", []) or []:
                if chk in paths and chk not in checks:
                    checks.append(chk)
    ref = (f"{tax}\n\nSHORTLIST: {', '.join(cands)}\n\nCARDS OF THE SHORTLISTED INCIDENTS\n\n"
           + ("\n\n-----\n\n".join(cards) or "(no card for these candidates)")
           + ("\n\nSHARED CHECKS\n\n" + "\n\n-----\n\n".join(card_body(paths[c]) for c in checks) if checks else ""))
    c2, pt2, ct2 = chat([{"role": "system", "content": STRUCTURED},
                         {"role": "user", "content": f"{ref}\n\n=====\n\n{summary}\n\nAnswer with the JSON object."}],
                        think, 12000)
    ans = parse(c2)
    if ans is not None:
        ans["shortlist"] = cands
    return ans, c2, pt1 + pt2, ct1 + ct2, time.time() - t0


def parse(content):
    """The JSON object in a reply (fenced or bare), or None if it does not parse."""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", content, re.S)
    raw = m.group(1) if m else content[content.find("{"): content.rfind("}") + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def ask(summary, mode, think):
    """One single-turn answer in bare or cards mode; returns the parsed answer, raw text, tokens and seconds."""
    ref = f"TAXONOMY\n{taxonomy_lines()}"
    if mode == "cards":
        ref += f"\n\nINTERPRETATION CARDS (how to read the data for some incidents, and shared checks)\n\n{cards_text()}"
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"{ref}\n\n=====\n\n{summary}\n\nAnswer with the JSON object."}]
    t0 = time.time()
    r = client.chat.completions.create(model="nemotron", messages=msgs, temperature=0.3, top_p=0.95, max_tokens=8000,
                                       extra_body={"chat_template_kwargs": {"enable_thinking": think}})
    content = r.choices[0].message.content or ""
    if "</think>" in content:
        content = content.split("</think>", 1)[1]
    return parse(content), content, r.usage.prompt_tokens, r.usage.completion_tokens, time.time() - t0


def score(ans, truth):
    """Did it parse, top-1 and top-3 on the root, and recall of the cascade incidents it should have grouped."""
    if not ans:
        return {"parsed": False, "top1": False, "top3": False, "group_recall": 0.0}
    roots = [str(x.get("incident", "")).strip() for x in ans.get("ranked_roots", [])]
    grouped = {str(x.get("incident", "")).strip() for x in ans.get("grouped_symptoms", [])}
    want = set(truth.get("group") or [])
    return {"parsed": True, "top1": roots[:1] == [truth["root"]], "top3": truth["root"] in roots[:3],
            "group_recall": (len(want & grouped) / len(want)) if want else 1.0, "roots": roots[:3],
            "grouped": sorted(grouped)}


def main():
    """Run every scenario in every mode --runs times, print a line per run and a summary table, and save the JSON."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--think", action="store_true", help="enable Nemotron reasoning mode")
    ap.add_argument("--only", default="", help="comma-separated scenario ids")
    ap.add_argument("--modes", default="bare,cards,structured")
    a = ap.parse_args()
    out = []
    for p in sorted((HERE / "scenarios").glob("*.md")):
        fm, summary = re.match(r"^---\n(.*?)\n---\n(.*)$", p.read_text(), re.S).groups()
        meta = yaml.safe_load(fm)
        if a.only and meta["id"] not in a.only.split(","):
            continue
        for mode in a.modes.split(","):
            for run in range(a.runs):
                if mode == "structured":
                    ans, raw, pt, ct, dt = ask_structured(summary, a.think)
                else:
                    ans, raw, pt, ct, dt = ask(summary, mode, a.think)
                s = score(ans, meta["truth"])
                out.append({"scenario": meta["id"], "mode": mode, "run": run, "truth": meta["truth"], **s,
                            "prompt_tokens": pt, "completion_tokens": ct, "seconds": round(dt, 1), "answer": ans,
                            "raw": None if ans else raw[:2000]})
                print(f"{meta['id']} {mode:10} run{run} top1={s['top1']!s:5} top3={s['top3']!s:5} "
                      f"group={s['group_recall']:.2f} roots={s.get('roots')} ({pt}+{ct} tok, {dt:.0f}s)", flush=True)
    res = HERE / "results"
    res.mkdir(exist_ok=True)
    f = res / f"{time.strftime('%Y%m%d-%H%M%S')}-{a.modes.replace(',', '+')}{'-think' if a.think else ''}.json"
    f.write_text(json.dumps(out, indent=1))
    print("\nmode        top1   top3   group_recall")
    for mode in a.modes.split(","):
        rows = [r for r in out if r["mode"] == mode]
        n = len(rows) or 1
        print(f"{mode:11} {sum(r['top1'] for r in rows) / n:.2f}   {sum(r['top3'] for r in rows) / n:.2f}   "
              f"{sum(r['group_recall'] for r in rows) / n:.2f}")
    print("saved", f.relative_to(ROOT))


if __name__ == "__main__":
    main()
