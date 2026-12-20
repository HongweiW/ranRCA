"""Unit tests that need no LLM and no generated network."""
from harness.features import match
from ranrca import api
from ranrca.adapters import ocudu
from ranrca.snapshot import SnapshotView, classify_value


def test_classify_value_thresholds_and_baseline():
    """Live snapshot values: the cards' absolute thresholds win over the baseline, a dead cell reads 'zero', no value is
    'n/a'.
    """
    assert classify_value("iot_narrowband_index", 9.0)[0] == "high"
    assert classify_value("iot_narrowband_index", 1.0)[0] == "low"
    assert classify_value("ul_bler_initial", 30, 5)[0] == "high"       # absolute threshold first
    assert classify_value("VS.UL.SinrMean", 9, 22)[0] == "drop"
    assert classify_value("dl_cqi_mean", 13, 13)[0] == "normal"
    assert classify_value("cell_availability", 0, 100)[0] == "zero"
    assert classify_value("ul_bler_initial", None)[0] == "n/a"


def test_match_rules():
    """Signature matching keeps its direction: agreeing states score positive, opposite ones negative."""
    assert match("rise", "rise") == 1.0
    assert match("rise", "drop") < 0
    assert match("normal", "normal") > 0
    assert match("present", "absent") < 0


def test_snapshot_view_unknown_items_are_na():
    """A live system that does not measure an item must show it as unknown, never as normal evidence."""
    v = SnapshotView("C1", {"VS.UL.IoTMean": (8.0, 0.0)}, alarms=[{"alarm": "RX_HIGH_RTWP"}])
    assert v.state("VS.UL.IoTMean")[0] == "rise"
    assert v.state("RX_HIGH_RTWP")[0] == "present"
    assert v.state("RU_VSWR_MINOR")[0] == "absent"
    assert v.state("rx_branch_spread")[0] == "n/a"
    assert "not measured on this system" in v.summary(extra_items=["rx_branch_spread"])


def test_sop_lookup():
    """The NOC hand-off finds a workflow for both upstream (RAN-*) and ranRCA-added (RNX-*) incidents."""
    assert api.sop("RAN-003") == "ran_interference_mitigation"
    assert api.sop("RNX-002").startswith("ranrca_")


NB_SNAP = {"prb_interference": {"mean_iot_db": 6.5, "iot_db": [0.3] * 80 + [18] * 10 + [0.4] * 16, "rtwp_dbm": -88,
                                "noise_floor_dbm_per_prb": -118.5},
           "ues": [{"ul_sinr_db": 9, "ul_mcs": 12, "ul_bler_pct": 24, "ul_brate_mbps": 8, "dl_cqi": 13,
                    "dl_bler_pct": 2, "phr": 30, "ta_ns": 300}],
           "cell": {"late_ul_harqs": 0}}
BASE = {"ul_sinr_db": 22, "ul_mcs": 24, "ul_bler_pct": 5, "ul_brate_mbps": 30, "dl_cqi": 13, "dl_bler_pct": 2,
        "rtwp_dbm": -96, "noise_floor_dbm": -119}


def test_ocudu_narrowband_jammer_is_ran003():
    """The oCUDU demo's narrowband jammer scenario is classified as RAN-003 with its interference SOP."""
    m = ocudu.classify(NB_SNAP, BASE)
    assert m and m[0]["type"] == "RAN-003" and m[0]["sop"] == "ran_interference_mitigation"


def test_ocudu_healthy_cell_raises_nothing():
    """A healthy demo cell raises no incident (the drop-in classify() must not fire on normal reports)."""
    healthy = {"prb_interference": {"mean_iot_db": 0.2, "iot_db": [0.2] * 106, "rtwp_dbm": -96,
                                    "noise_floor_dbm_per_prb": -119},
               "ues": [{"ul_sinr_db": 22, "ul_mcs": 24, "ul_bler_pct": 5, "ul_brate_mbps": 30, "dl_cqi": 13,
                        "dl_bler_pct": 2, "phr": 30, "ta_ns": 300}], "cell": {"late_ul_harqs": 0}}
    assert ocudu.classify(healthy, BASE) == []
