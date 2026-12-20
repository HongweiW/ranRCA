"""The RCA agent: tools and process gates around the local LLM.

Modes (ablation):
  rules  no LLM: the signature shortlist order is the answer; grouping tool
  bare   LLM + taxonomy + anomaly summary
  tools  LLM + anomaly summary + the shortlisted cards in one prompt
  full   tools, inside the code gates (taxonomy, grounding: cited items and numbers must be in the summary; a failed
         gate returns the answer with the reasons, twice), plus the grouping tool and the cascade gate on the model's
         own groups
  board  the M2 design: per-candidate tests (one LLM call per candidate, fingerprint bullets and look-alike rows
         answered one by one), hypothesis board with fit computed in code, verdict (reasoning on), gates including
         consistency with the board, grouping tool. On net1 it scored below tools: the small model's per-test answers
         were too noisy (generic candidates such as RAN-013 came out 'strong', the true one 'partial') and the
         consistency gate then pushed the verdict onto the wrong card. Kept for the record (docs/results.md).

Shared tools: triage (case view and anomaly summary), shortlist (signature match over all cards + look-alikes and
upstream causes of the best matches), grouping (cascade members of the chosen root).

Role in ranRCA: the centre of a diagnosis. eval/run_eval.py, ui/server.py (live runs) and ranrca.api create an
Agent and call run(case) or run_view(view). One run: shortlist -> anomaly summary -> deciding LLM call inside the
gates
- > finalise -> grouping tool -> explain (confidence bands, data fit, links, assessment). The result dict holds the
answer plus the shortlist, signature detail, summary, usage, trace and every LLM message, which the UI shows and the
eval scores.

NOTE for editors: ROLE_TXT, ANSWER_SPEC, BARE_SYS, TOOLS_SYS, TEST_SYS and VERDICT_SYS are prompt text sent to the
model,
and the gate problem strings are sent back to it. Changing their wording changes the model's behaviour; measure it.

Layout: prompts -> board-mode helpers -> Agent (run, single-prompt modes, board tests, gates, grouping, finalise).
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import llm
from .case import CaseView
from .grouping import propose_case
from .cards import all_cards, taxonomy, taxonomy_text
from .explain import explain
from .shortlist import shortlist

ROLE_TXT = """Roles: root = a fault that starts a chain; symptom = a consequence of another incident; benign = no fault
(real traffic, weather, data collection gap); process = planned work (maintenance)."""

ANSWER_SPEC = """Answer with one JSON object only:
{"ranked_roots": [{"incident": "<taxonomy id, e.g. RAN-003>", "object": "<cell, site or area>", "probable_cause": "<short>",
                   "confidence": <0..1>, "evidence": ["<data item name>: <value from the summary>", ...],
                   "against": ["<data item>: <value> that does not fit this cause, if any"],
                   "uncertain": "<what is not certain about this cause: missing data, a look-alike it shares the data with>",
                   "next_check": "<the one check that would confirm or rule it out>"}],
 "grouped_symptoms": [{"incident": "<id>", "where": "<cells or site>", "because": "<short>"}],
 "summary": "<two sentences>"}
grouped_symptoms lists every consequence of the first root, one entry per incident and object: the same incident on
other cells it also hits, power or battery symptoms of a power fault (PWR-003), outages it caused (RAN-001 per site,
RAN-002 per cell), neighbour congestion (RAN-005), HO failures on neighbours (RAN-006). Use the taxonomy id of the
consequence, and in "where" the exact cell or site id from the summary.
Give 3 to 5 ranked causes, most likely first; add a 4th or 5th only when it fits the data. You do not have to settle
on one: when two causes fit and one can cause the other (or they are look-alikes) and the data cannot tell which came
first, rank both at the top and say so in "uncertain". A benign or process explanation (special event, data gap,
maintenance, weather) is a valid cause when no fault is needed to explain the data."""

BARE_SYS = f"""You are a NOC root-cause analyst for a 5G NR SA radio network. You get an anomaly summary prepared by data
tools (values already compared with their baseline) and the incident taxonomy. Decide which incident is the ROOT of what
the summary shows, and which other incidents are its consequences.
Rules:
- Use only incident ids from the taxonomy.
- The root is the earliest fault that explains the rest. Symptoms are grouped under the root, not ranked as roots.
- Evidence must quote data items and values that are in the summary. Do not invent data.
{ROLE_TXT}
{ANSWER_SPEC}"""

TOOLS_SYS = f"""You are a NOC root-cause analyst for a 5G NR SA radio network. You get an anomaly summary prepared by data
tools, a shortlist of candidate incidents found by matching the data against signatures, and the interpretation card of
each candidate (how to read the data for that incident and how to tell it from look-alikes).
Rules:
- Test each candidate against its card's fingerprint and look-alike table before you decide.
- Use only incident ids from the shortlist or the cards' cascade sections.
- The root is the earliest fault that explains the rest. Symptoms are grouped under the root, not ranked as roots.
- Evidence must quote data items and values that are in the summary. Do not invent data.
{ROLE_TXT}
{ANSWER_SPEC}"""

TEST_SYS = """You check ONE candidate incident against the data of a radio network case. You get the candidate's card and
an anomaly summary. Go through the numbered tests one by one. For each test, read the tool values given under it (and
the summary), quote them, and say whether the data supports it, contradicts it, or there is no data for it.
Be strict. "supports" needs the pattern the test describes, with the thresholds it gives (e.g. "> 6 dB" is not met by
3.6 dB). "normal" or a change in the other direction contradicts a test that expects a rise or drop. Most candidates on
a shortlist are wrong: expect to find contradictions.
Rules:
- Quote only values that are in the summary. "no data" when the summary does not contain the item.
- A look-alike test says when it SUPPORTS the candidate and when it CONTRADICTS it. Compare the data with both
  conditions. An alarm or change that the look-alike needs and that is absent ("none") supports the candidate.
- Mark a fingerprint test decisive when the card calls it decisive.
Then judge the whole candidate:
- fit: strong (decisive tests supported, none contradicted), partial, weak, or ruled_out (a decisive test contradicted).
- role_here: root, symptom (it is happening but caused by something else in the summary), benign, or not_present.
Answer with one JSON object only:
{"tests": [{"n": <test number>, "data": "<item: value from the summary>", "verdict": "supports|contradicts|no data",
            "decisive": true|false}],
 "fit": "strong|partial|weak|ruled_out", "role_here": "root|symptom|benign|not_present",
 "caused_by": "<incident id if role_here is symptom, else empty>", "reason": "<one sentence>"}"""

VERDICT_SYS = f"""You are a NOC root-cause analyst for a 5G NR SA radio network. The candidates for this case were
tested one by one against their interpretation cards; the results are on the hypothesis board. Decide the ranking.
Rules:
- Prefer candidates with strong fit and decisive support. A candidate ruled out by a decisive contradiction ranks low
  unless the board's contradiction is wrong (then say why in probable_cause).
- The root is the earliest fault that explains the rest. A candidate marked "symptom" belongs under its root in
  grouped_symptoms, not in ranked_roots, unless its root is not among the candidates.
- Use the cascade links on the board: if A causes B and both are present, A is the root.
- Evidence must quote data items and values that are in the summary. Do not invent data.
{ROLE_TXT}
{ANSWER_SPEC}"""

ID_RE = re.compile(r"\b(?:RAN|SVC|PWR|ENV|TRN|CMP|SIG|CORE|RNX)-\d{3}\b")
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


class Result(dict):
    """An agent result: a plain dict (JSON-serialisable for saved runs) with a recognisable type."""
    pass


NAME_RE = re.compile(r"`([^`]+)`")


def _tests_for(card):
    """Board mode: a card's fingerprint bullets and look-alike rows as numbered tests (at most 14)."""
    tests = [f"Fingerprint: {b}" for b in card.fingerprint()]
    tests += [f"Look-alike {a}. SUPPORTS {card.id} when: {t}. CONTRADICTS {card.id} (points to the look-alike) "
              f"when: {d}" for a, d, t in card.lookalikes()]
    return tests[:14]


def _data_for(test, view):
    """The tool-resolved values of the data items a test names (backticked dictionary names): cell items on the
    focus cell, site items on the involved sites (CaseView.state_any)."""
    out = []
    for name in dict.fromkeys(NAME_RE.findall(test)):
        name = name.split(".Bin")[0].split(".Br")[0].split(".G")[0] if name.startswith(("VS.UL.IoTPrbGroup", "VS.UL.RTWPBranch")) else name
        st, info = view.state_any(name)
        if st == "n/a" and info.get("why"):
            continue
        out.append(view.fact_text(name, st, info))
    return "; ".join(out[:5])


def fit_of(b):
    """Fit computed from the test answers (a process gate in code, not left to the model)."""
    if b["decisive_contradicts"] > 0:
        return "ruled_out"
    if b["decisive_supports"] > 0 and b["contradicts"] == 0:
        return "strong"
    if b["supports"] > b["contradicts"]:
        return "partial"
    return "weak"


def _relations_text(ids):
    """Board mode: the cascade links among the candidates, as lines for the verdict prompt."""
    cards = all_cards()
    lines = []
    for i in ids:
        c = cards.get(i)
        if not c:
            continue
        cause = [x for x in (c.meta.get("causes") or []) if x in ids]
        eff = [x for x in (c.meta.get("effects") or []) if x in ids]
        if cause or eff:
            lines.append(f"- {i}: can be caused by {', '.join(cause) or '-'}; can cause {', '.join(eff) or '-'}")
    return "\n".join(lines) or "- none among the candidates"


class Agent:
    """One configured diagnoser for one network: mode (ablation), whether the deciding call reasons, and how many
    board tests run in parallel. Stateless between runs, so one instance serves many cases in threads.
    """
    def __init__(self, store, base, mode="full", think_verdict=True, workers=8):
        self.s, self.b, self.mode = store, base, mode
        self.think = think_verdict
        self.workers = workers

    # ------------------------------------------------------------------ main entry
    def run(self, case):
        """Diagnose a detected case of the stored network; the result also carries the case's priority from the detector.
        """
        res = self.run_view(CaseView(self.s, self.b, case), case.cid)
        res["priority"], res["priority_reason"] = case.priority, case.priority_reason
        return res

    def run_view(self, view, label):
        """Diagnose any view that offers state(name, object), focus, facts, fact_text() and summary(extra_items):
        a detected case of a stored network (CaseView) or a live snapshot (ranrca.snapshot.SnapshotView)."""
        t0 = time.time()
        usage = llm.Usage()
        trace = []            # the phases in order, with what each produced (shown by the UI)

        def step(name, t, **note):
            """Append one phase to the trace with its duration in ms (the UI's reasoning sequence)."""
            trace.append({"step": name, "ms": round(1000 * (time.time() - t)), **note})

        t = time.time()
        sl, scores = shortlist(view)
        step("shortlist", t, focus=list(view.focus), ids=sl)
        t = time.time()
        extra = self._extra_items(sl)
        summary = view.summary(extra_items=extra if self.mode in ("tools", "full", "board") else ())
        step("summary", t, chars=len(summary), extra_items=extra if self.mode in ("tools", "full", "board") else [])
        res = Result(case=label, mode=self.mode, shortlist=sl,
                     signature_scores=[{"id": r["id"], "score": r["score"]} for r in scores[:12]],
                     signature_detail=[{k: r[k] for k in ("id", "score", "cell", "items", "positives")} for r in scores[:12]])
        t = time.time()
        if self.mode == "rules":
            ans = {"ranked_roots": [{"incident": i, "evidence": [], "confidence": None} for i in sl[:3]],
                   "grouped_symptoms": [], "summary": "signature match only"}
        elif self.mode == "bare":
            ans = self._single(BARE_SYS, f"TAXONOMY\n{taxonomy_text()}\n\n=====\n\n{summary}", usage)
        elif self.mode in ("tools", "full"):
            cards = all_cards()
            ref = "\n\n-----\n\n".join(cards[i].compact() for i in sl[:7] if i in cards)
            user = f"SHORTLIST (best signature match first): {', '.join(sl)}\n\nCARDS\n\n{ref}\n\n=====\n\n{summary}"
            if self.mode == "tools":
                ans = self._single(TOOLS_SYS, user, usage)
            else:     # full: the same deciding call inside the code gates (taxonomy, grounding)
                ans = self._gated(TOOLS_SYS, user, sl, [], summary, view, usage)
        else:         # board: per-candidate tests, hypothesis board, verdict, gates incl. board consistency
            board = self._test_all(sl, summary, usage, view, scores)
            res["board"] = board
            ans = self._verdict(sl, board, summary, view, usage)
        step("decide", t, llm_calls=usage.calls, gate_history=ans.get("gate_history", []))
        t = time.time()
        ans = self._finalise(ans, sl)
        step("finalise", t, roots=[r["incident"] for r in ans["ranked_roots"]],
             padded=[r["incident"] for r in ans["ranked_roots"] if r.get("padded")])
        if self.mode in ("rules", "full", "board"):
            t = time.time()
            self._add_groups(ans, view)
            step("grouping", t, proposals=len(ans["grouped_symptoms"]), model_kept=len(ans.get("groups_from_model", [])),
                 model_dropped=len(ans.get("groups_dropped_by_gate", [])))
        t = time.time()
        # after grouping: the assessment checks whether a second cause is already grouped as the first one's consequence
        explain(ans, view, [x["id"] for x in scores])
        step("explain", t, bands=[r["band"] for r in ans["ranked_roots"]], assessment=ans["assessment"]["kind"])
        res.update(answer=ans, summary_tokens=len(summary) // 4, usage=usage.to_dict(),
                   seconds=round(time.time() - t0, 1), summary=summary, trace=trace, llm_calls=usage.log)
        return res

    def _extra_items(self, sl):
        """Data items the shortlisted cards (top 8) ask about: their signature items and their first evidence KPIs
        and telemetry, at most 45. The summary resolves these so the model sees every number a card's tests need.
        """
        cards = all_cards()
        names = []
        for i in sl[:8]:
            c = cards.get(i)
            if not c:
                continue
            names += [s["name"] for s in c.meta.get("signature", []) or []]
            ev = c.meta.get("evidence", {}) or {}
            names += (ev.get("kpis") or [])[:4] + (ev.get("telemetry") or [])[:3]
        return list(dict.fromkeys(names))[:45]

    # ------------------------------------------------------------------ single-prompt modes
    def _single(self, system, user, usage):
        """One deciding call without gates (bare and tools modes); an unparsed reply becomes an empty answer with the raw
        text.
        """
        obj, raw = llm.chat([{"role": "system", "content": system},
                             {"role": "user", "content": user + "\n\nAnswer with the JSON object."}],
                            think=self.think, max_tokens=12000, usage=usage)
        return obj or {"ranked_roots": [], "grouped_symptoms": [], "summary": "unparsed", "raw": raw[:1500]}

    # ------------------------------------------------------------------ phase 3: test each candidate
    @staticmethod
    def _test_list(cid, view):
        """Numbered tests with the tool values they need (computed here, in one thread).

        Board mode: the numbered tests of one candidate with the tool values they need, computed before the parallel
        calls.
        """
        tests = _tests_for(all_cards()[cid])
        lines = []
        for k, t in enumerate(tests):
            d = _data_for(t, view)
            lines.append(f"{k + 1}. {t}" + (f"\n   [tool values on {view.focus[0]}: {d}]" if d else ""))
        return tests, "\n".join(lines)

    def _test_one(self, cid, summary, usage, prepared):
        """Board mode: one LLM call that answers the tests of one candidate; counts supports and contradictions and
        computes the fit in code.
        """
        card = all_cards()[cid]
        tests, tlist = prepared
        user = (f"CANDIDATE CARD\n{card.compact()}\n\n=====\n\n{summary}\n\n=====\n\nTESTS for {cid}:\n{tlist}\n\n"
                f"Answer with the JSON object.")
        obj, raw = llm.chat([{"role": "system", "content": TEST_SYS}, {"role": "user", "content": user}],
                            think=False, max_tokens=3000, usage=usage)
        obj = obj or {"tests": [], "fit": "weak", "role_here": "not_present", "reason": "unparsed"}
        sup = sum(1 for t in obj.get("tests", []) if t.get("verdict") == "supports")
        con = sum(1 for t in obj.get("tests", []) if t.get("verdict") == "contradicts")
        for t in obj.get("tests", []):
            n = t.get("n")
            if isinstance(n, int) and 1 <= n <= len(tests):
                t["test"] = tests[n - 1][:160]
                # only fingerprint tests can be decisive: the model reads look-alike rows the wrong way round often
                # enough (net1 M2 run) that one of them must not rule a candidate out on its own
                if tests[n - 1].startswith("Look-alike"):
                    t["decisive"] = False
        dsup = sum(1 for t in obj.get("tests", []) if t.get("verdict") == "supports" and t.get("decisive"))
        dcon = sum(1 for t in obj.get("tests", []) if t.get("verdict") == "contradicts" and t.get("decisive"))
        llm_fit = obj.get("fit")
        b = {"id": cid, "name": card.name, "role": card.role, "llm_fit": llm_fit, "role_here": obj.get("role_here"),
                "caused_by": obj.get("caused_by", ""), "reason": obj.get("reason", ""), "supports": sup,
                "contradicts": con, "decisive_supports": dsup, "decisive_contradicts": dcon,
                "n_tests": len(tests), "tests": obj.get("tests", [])}
        b["fit"] = fit_of(b)
        return b

    def _test_all(self, sl, summary, usage, view, scores):
        """Board mode: test every shortlisted candidate in parallel and attach its signature score: the hypothesis board.
        """
        ids = [i for i in sl if i in all_cards()]
        prepared = {i: self._test_list(i, view) for i in ids}
        with ThreadPoolExecutor(self.workers) as ex:
            board = list(ex.map(lambda i: self._test_one(i, summary, usage, prepared[i]), ids))
        sig = {r["id"]: r["score"] for r in scores}
        for b in board:
            b["signature_score"] = sig.get(b["id"])
        return board

    # ------------------------------------------------------------------ phase 4/5: board and verdict
    @staticmethod
    def board_text(sl, board):
        """Board mode: the hypothesis board as the table and decisive test lines the verdict prompt shows."""
        lines = ["HYPOTHESIS BOARD (candidates in signature-match order)",
                 "| candidate | card role | signature match | fit | role here | supports (decisive) | contradicts (decisive) | reason |",
                 "|---|---|---|---|---|---|---|---|"]
        for b in board:
            rh = b["role_here"] + (f" of {b['caused_by']}" if b.get("caused_by") else "")
            lines.append(f"| {b['id']} {b['name']} | {b['role']} | {b.get('signature_score')} | {b['fit']} | {rh} | {b['supports']} ({b['decisive_supports']}) "
                         f"| {b['contradicts']} ({b['decisive_contradicts']}) | {b['reason'][:160]} |")
        lines.append("\nDecisive test answers:")
        for b in board:
            for t in b["tests"]:
                if t.get("decisive") and t.get("verdict") in ("supports", "contradicts"):
                    lines.append(f"- {b['id']} {t['verdict']}: {t.get('test', '')[:110]} -> {t.get('data', '')[:110]}")
        lines.append("\nCascade links between candidates (from the cards):\n" + _relations_text(sl))
        return "\n".join(lines)

    def _verdict(self, sl, board, summary, view, usage):
        """Board mode: the gated verdict call over the board."""
        bt = self.board_text(sl, board)
        return self._gated(VERDICT_SYS, f"{summary}\n\n=====\n\n{bt}", sl, board, summary, view, usage)

    def _gated(self, system, user, sl, board, summary, view, usage):
        """One deciding call with the gates around it: a failed gate returns the answer with the reasons (twice).

        Used by full mode (and board). Each attempt's top 3 and problems go into gate_history (the UI's gate
        attempts). After three attempts the last answer is kept with its remaining problems.
        """
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user + "\n\nAnswer with the JSON object."}]
        ans, history = None, []
        for attempt in range(3):
            obj, raw = llm.chat(msgs, think=self.think, max_tokens=12000, usage=usage)
            ans = obj or {"ranked_roots": [], "grouped_symptoms": [], "summary": "unparsed", "raw": raw[:1500]}
            problems = self.gates(ans, sl, board, view, summary)
            history.append({"attempt": attempt + 1, "top": [str(r.get("incident")) for r in (ans.get("ranked_roots") or [])[:3]],
                            "problems": problems})
            ans["gate_problems"] = problems
            ans["attempts"] = attempt + 1
            ans["gate_history"] = history
            if not problems:
                break
            msgs = msgs + [{"role": "assistant", "content": raw[-3000:]},
                           {"role": "user", "content": "The answer failed these checks:\n- " + "\n- ".join(problems)
                            + "\nFix them and answer again with the JSON object only."}]
        return ans

    # ------------------------------------------------------------------ phase 6: gates
    @staticmethod
    def gates(ans, sl, board, view, summary):
        """Code checks on an answer; returns the problems as sentences the model can act on (at most 6): at least 3
        causes, taxonomy ids, grounded evidence for the first two causes (a known data item and at least one quoted
        number
        from the summary), and in board mode consistency with the board fit.
        """
        problems = []
        roots = ans.get("ranked_roots") or []
        tax = taxonomy()
        if len(roots) < 3:
            problems.append(f"Give at least 3 ranked causes (you gave {len(roots)}).")
        for r in roots:
            i = str(r.get("incident", "")).strip()
            if i not in tax:
                problems.append(f"{i!r} is not an incident id of the taxonomy.")
        # grounding: every evidence item must name a data item that is in the summary, with numbers that are there
        known = set(view.facts) | set(re.findall(r"[A-Za-z][\w.\-]+", summary))
        nums_in = set(NUM_RE.findall(summary))
        for r in roots[:2]:
            for ev in r.get("evidence", []) or []:
                ev = str(ev)
                names = [n for n in re.findall(r"[A-Za-z][\w.\-]*[._][\w.\-]+|[A-Z][A-Z_]{3,}", ev)]
                if not names or not any(n in known for n in names):
                    problems.append(f"Evidence '{ev[:80]}' does not name a data item from the summary.")
                    continue
                nums = [n for n in NUM_RE.findall(ev) if not re.fullmatch(r"\d", n)]
                bad = [n for n in nums if n not in nums_in and not any(n in x for x in nums_in)]
                if nums and len(bad) == len(nums):
                    problems.append(f"Evidence '{ev[:80]}' quotes values that are not in the summary: {', '.join(bad[:3])}.")
        # consistency with the board
        by = {b["id"]: b for b in board}
        if roots:
            top = str(roots[0].get("incident", "")).strip()
            b = by.get(top)
            order = {"strong": 3, "partial": 2, "weak": 1, "ruled_out": 0}
            best = max((order.get(x["fit"], 0) for x in board), default=0)
            if b and order.get(b["fit"], 0) < best and "despite" not in str(roots[0].get("probable_cause", "")).lower():
                better = [x["id"] for x in board if order.get(x["fit"], 0) == best]
                problems.append(f"{top} is ranked first but its board fit is '{b['fit']}' while {', '.join(better)} fit "
                                f"better. Rank the better-fitting candidate first, or keep {top} and start probable_cause "
                                f"with 'despite the board' and the data reason.")
        return problems[:6]

    @staticmethod
    def _add_groups(ans, view):
        """Grouping tool (harness.grouping.propose_case): the cascade of the top root, plus the strong co-victims of a
        separate second root. The answer's groups are these; the model's own are kept for the record."""
        top = ans["ranked_roots"][0]["incident"] if ans["ranked_roots"] else None
        if not top or not hasattr(view, "case"):
            return
        props = propose_case(view, [r["incident"] for r in ans["ranked_roots"] if not r.get("padded")][:2])
        # cascade gate on the model's own groups: the incident must be the root or one of its effects (cascade map),
        # on the root's site or a site the grouping tool found
        s = view.s
        eff = set(all_cards()[top].meta.get("effects") or []) | {top} if top in all_cards() else {top}
        sites_ok = {s.site_of(g["where"]) or g["where"] for g in props} | {s.cell_site.get(view.focus[0])}
        kept, dropped = [], []
        for g in ans["grouped_symptoms"]:
            w = str(g.get("where", ""))
            m = re.search(r"\bS\d{2}\b", w)
            site = s.site_of(w) or (m.group(0) if m else w)
            (kept if g["incident"] in eff and site in sites_ok else dropped).append(g)
        # The answer's groups come from the grouping tool. On net1 the model's own groups were mostly downstream
        # service symptoms on the root's own cell and object lists (grouping precision 0.21); they are kept for the
        # record, split by the cascade gate.
        ans["groups_from_model"], ans["groups_dropped_by_gate"] = kept, dropped
        ans["grouped_symptoms"] = [{**g, "from": "grouping tool"} for g in props]

    @staticmethod
    def _finalise(ans, sl):
        """Normalise the model's answer: clean incident ids, drop duplicates, keep at most 5 causes, pad to 3 from the
        shortlist (marked padded) so top-3 is always defined, keep only groups with a valid id.
        """
        roots = []
        for r in ans.get("ranked_roots") or []:
            i = ID_RE.search(str(r.get("incident", "")))
            if i and i.group(0) not in [x["incident"] for x in roots]:
                r["incident"] = i.group(0)
                roots.append(r)
        for i in sl:                     # pad from the shortlist so that top-3 is always defined
            if len(roots) >= 3:
                break
            if i not in [x["incident"] for x in roots]:
                roots.append({"incident": i, "evidence": [], "padded": True})
        ans["ranked_roots"] = roots[:5]
        gs = []
        for g in ans.get("grouped_symptoms") or []:
            i = ID_RE.search(str(g.get("incident", "")))
            if i:
                g["incident"] = i.group(0)
                gs.append(g)
        ans["grouped_symptoms"] = gs
        return ans
