# Integration (M5): `ranrca.api` and the oCUDU demo

ranRCA stays a standalone project. The demo
(`~/selfHealing-AIRAN/ocudu_demo`) can use it in place of its hand-written classifier without other changes.

## API

```python
from ranrca import api

# stored network (15-min PM, FM, change log, telemetry in the generator's layout)
cases = api.scan("data/generated/net2")                       # detector
res = api.diagnose_case("data/generated/net2", "C012", mode="full")

# live snapshot of one cell: values with their healthy baseline, alarms, changes
res = api.diagnose_snapshot(cell="gNB-1/Cell-1",
                            items={"VS.UL.IoTMean": (8.0, 0.3), "iot_narrowband_index": 15.2,
                                   "ul_bler_initial": (24, 5)},
                            alarms=[{"alarm": "RX_HIGH_RTWP", "raised": "12:00:05"}], mode="full")

res["answer"]["ranked_roots"]       # [{incident, confidence, evidence, probable_cause}, ...] top 3
res["answer"]["grouped_symptoms"]   # symptom incidents and the root they belong to
res["shortlist"], res["board"]      # signature candidates; per-candidate tests (full mode)
api.sop("RAN-003")                  # 'ran_interference_mitigation' (NeMo SOP or ranRCA addition)
api.card("RAN-003")                 # interpretation card, for the NOC agent's next steps
```

Modes: `rules` (signature match only, no LLM, milliseconds), `tools` (one LLM call with the shortlisted cards),
`full` (per-candidate tests, hypothesis board, verdict, gates; about 12 LLM calls).

A snapshot item is `(value, baseline)`, a bare value (only the cards' absolute thresholds apply), or a state string.
Items the caller does not measure are "n/a": the summary tells the model they are unknown, not normal.

## Using it in the demo

`ranrca/adapters/ocudu.py` maps the demo's KPM snapshot onto the dictionary and offers a drop-in for
`catalogue.classify()`:

```python
# agentran_ocudu/incident_classifier.py, IncidentClassifier.on_report
from ranrca.adapters import ocudu
matches = {m["type"]: m for m in ocudu.classify(snap, self.baseline())}   # was: catalogue.classify(...)
```

The persistence filter, raise and clear lifecycle and NOC hand-off stay as they are. The match dict has the same keys
the demo reads (type, problem_code, name, severity, sop, probable_causes, raise_after_s, clear_after_s, evidence).
For the NOC incident, `ocudu.diagnose(snap, baseline, mode="full")` gives the ranked roots with evidence.
The change is not applied to the demo repository. It needs `~/ranRCA` on the demo's `PYTHONPATH`.

What changes for the demo: the 4 alarm types of `telemetry/catalogue.yaml` become the 92 cards. The demo cell
measures only UL and DL radio items for one UE, so in practice its candidates are the radio cards (RAN-003,
RAN-004, RAN-016, RNX-002, RNX-003, RNX-031, SVC-005 ...). Power, transport and environment cards drop out on the
"n/a" items.

## oCUDU anchor: demo counters → dictionary

| Demo counter (`catalogue.yaml`) | Snapshot path | Dictionary item | Relation |
|---|---|---|---|
| carrier_iot | prb.mean_iot_db | `VS.UL.IoTMean` | same quantity; demo reports the rise over its learned clean floor |
| prb_iot_profile | prb.iot_db | `iot_narrowband_index` | derived: max per-PRB IoT minus carrier median (> 6 dB narrowband) |
| rtwp | prb.rtwp_dbm | `rtwp_rise` | rise over the healthy RTWP (> 3 dB) |
| noise_floor | prb.noise_floor_dbm_per_prb | `VS.UL.NoiseFloor` | same, per PRB |
| ul_sinr | ue.ul_sinr_db | `VS.UL.SinrMean` | per UE vs cell mean |
| ul_mcs | ue.ul_mcs | `ul_mcs_mean` | per UE vs cell mean of `CARR.PUSCHMCSDist` |
| ul_bler | ue.ul_bler_pct | `ul_bler_initial` | per UE, all transmissions vs initial transmissions |
| ul_throughput | ue.ul_brate_mbps | `ul_ue_thp` | Mbit/s per UE vs `DRB.UEThpUl` kbit/s |
| ue_power_headroom | ue.phr | `low_phr_share` | one UE: 100 % if PHR index < 10, else 0 |
| timing_advance | ue.ta_ns | `far_ue_share` | one UE: 100 % beyond 2.6 µs, else 0 |
| dl_cqi | ue.dl_cqi | `dl_cqi_mean` | per UE vs cell mean of `CARR.WBCQIDist` |
| dl_bler | ue.dl_bler_pct | `dl_bler_initial` | per UE |
| late_ul_harqs | cell.late_ul_harqs | `du_late_harq` | same counter family |

Not mapped (no card reads them, or demo-specific): interfered_prb_ranges, interference_temporal, pusch_prb_usage,
ul_prbs_used, ue_on_interfered_prbs, ul_prb_blocklist, ul_blocked_prbs, ul_buffer, failed_uci_allocs, sched_latency.
The PRB ranges are what the demo's mitigation needs. ranRCA ranks causes and does not locate PRBs, so the demo keeps
them for its NOC tools.

Demo alarm types and ranRCA: the demo's RAN-003, RAN-004, SVC-005 and RAN-018 are the same taxonomy ids, so incidents
and SOPs line up without translation.
