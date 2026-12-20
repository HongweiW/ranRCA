"""Band rules, case assessment and case linking (harness/explain.py, harness/linking.py)."""
import pandas as pd

from harness.detect import Case
from harness.explain import assess, band_of
from harness.linking import link_cases


def test_band_rules():
    """The confidence band rules as documented: high needs rank 1, a clear lead and a top-2 signature match; rank 3 is
    never more than unlikely.
    """
    assert band_of(0, 0.95, 0.3, 0, False)[0] == "high"
    assert band_of(0, 0.95, 0.1, 0, False)[0] == "medium"      # small lead over rank 2
    assert band_of(0, 0.95, 0.3, 4, False)[0] == "medium"      # not a top-2 signature match
    assert band_of(1, 0.5, 0.1, 1, False)[0] == "low"
    assert band_of(1, 0.5, 0.1, 5, False)[0] == "unlikely"
    assert band_of(2, 0.9, 0.5, 0, False)[0] == "unlikely"
    assert band_of(0, 0.0, 0.0, 0, True)[0] == "low"           # padded rank 1


def _r(inc, band, role="root", links=()):
    """A minimal explained cause for assess()."""
    return {"incident": inc, "name": inc, "band": band, "role": role, "links": list(links)}


def test_assessment_kinds():
    """The user's look-alike case (RNX-018 / CMP-008) becomes a linked pair; a cause next to its own symptom card does
    not.
    """
    assert assess([_r("RAN-016", "high")])["kind"] == "clear"
    assert assess([_r("RNX-025", "medium", role="benign")])["kind"] == "benign"
    pair = assess([_r("RNX-018", "medium", links=[{"incident": "CMP-008", "relation": "can be caused by",
                                                    "tell_apart": ""}]), _r("CMP-008", "low")])
    assert pair["kind"] == "linked pair" and pair["pair"] == ["CMP-008", "RNX-018"]
    # a cause next to its own symptom is not a pair
    sym = assess([_r("PWR-001", "medium", links=[{"incident": "PWR-003", "relation": "can cause", "tell_apart": ""}]),
                  _r("PWR-003", "low", role="symptom")])
    assert sym["kind"] == "open"


class _Store:
    """Just enough of NetStore for link_cases: two sites in one hub area."""
    site_info = pd.DataFrame(index=["S01", "S02"])

    @staticmethod
    def area_of(site):
        return "AREA-H1"


def test_linking():
    """A fault coming back the next day on the same site is linked to the open case; an unrelated fault elsewhere is not.
    """
    t = pd.Timestamp("2026-11-01 22:00")
    a = Case("C001", t, t + pd.Timedelta("8h"), ["S01"], [], [])
    b = Case("C002", t + pd.Timedelta("24h"), t + pd.Timedelta("30h"), ["S01"], [], [])
    c = Case("C003", t + pd.Timedelta("25h"), t + pd.Timedelta("26h"), ["S02"], [], [])
    res = [{"case": x.cid, "answer": {"ranked_roots": [{"incident": "RNX-002", "band": "medium"}]}} for x in (a, b)]
    res.append({"case": "C003", "answer": {"ranked_roots": [{"incident": "RAN-016", "band": "medium"}]}})
    assert link_cases(_Store, [a, b, c], res) == 1
    assert res[1]["answer"]["linked_to"]["case"] == "C001"
    assert "linked_to" not in res[2]["answer"]
