# Incident taxonomy

All incident types ranRCA knows about. Every row gets one interpretation card in `cards/incidents/<ID>.md`.

Sources:
- **NeMo:** a workflow from the NeMo NOC recipe (`reasoning_processes.py`), keeping its problem code.
- **ranRCA:** an addition from this project, code `RNX-nnn`.
- **Boundary:** a core or signaling workflow kept only as a "root is outside RAN" target. It has a thin card that
  describes how it looks from the RAN side; the full investigation is deferred to the core/signaling phase.

## Roles

The role is what drives cascade grouping (see `cascade_map.md`).

| Role | Meaning | Example |
|---|---|---|
| `root` | A fault that can start a cascade. It is the answer the engine ranks. | VSWR fault, AC power failure |
| `symptom` | A degraded state that is usually the *effect* of a root, but can also be its own root (e.g. congestion from real traffic growth). The engine must decide which. | Cell congestion, handover failure |
| `entry` | A way an incident is reported (customer complaint) rather than a fault. Always resolved into a root or symptom. | Speed complaint |
| `process` | Planned activity. It explains anomalies and must suppress false roots. | Maintenance window |
| `benign` | A non-fault explanation for abnormal data (confounder). Ranking it first means "no fault". | Special event traffic, PM collection gap |

Primary evidence: the source that most clearly shows the incident (PM counters, FM alarms, CM/change log,
TEL infrastructure telemetry). Silent: the incident usually raises **no** FM alarm, so it can only be found
in counters.

## RAN (NeMo)

| ID | Name | Role | Primary evidence | Scope | NeMo workflow |
|---|---|---|---|---|---|
| RAN-001 | Cell site down | root / symptom | FM, PM (missing counters) | site + neighbours | ran_cell_site_down_recovery |
| RAN-002 | Sector outage | root / symptom | FM, PM | sector + neighbours | ran_sector_outage_recovery |
| RAN-003 | UL interference (external / narrowband) | root | PM (IoT per PRB) | cell (+ co-located) | ran_interference_mitigation |
| RAN-004 | High RTWP (wideband) | root / symptom | PM, FM | cell / RX path | ran_high_rtwp_resolution |
| RAN-005 | Cell congestion | symptom / root | PM | cell + neighbours | ran_cell_congestion_management |
| RAN-006 | High handover failure rate | symptom / root | PM | cell pair | ran_handover_failure_resolution |
| RAN-007 | VSWR fault | root | FM, PM | antenna branch | ran_vswr_alarm_resolution |
| RAN-008 | RRU communication failure | root | FM | RU (+ cells on it) | ran_rru_communication_recovery |
| RAN-009 | RET / antenna tilt fault | root | FM, CM, PM | sector + neighbours | ran_antenna_tilt_recovery |
| RAN-010 | GPS / sync loss | root | FM, TEL | site (+ TDD neighbours) | ran_gps_sync_recovery |
| RAN-011 | Backhaul degradation | root | TEL, PM | site | ran_backhaul_degradation_resolution |
| RAN-012 | BBU / DU hardware or software fault | root | FM, PM | site / DU | ran_bbu_fault_recovery |
| RAN-013 | Parameter misconfiguration | root | CM, PM (silent) | cell | ran_parameter_correction |
| RAN-014 | Failed software upgrade | root | CM, FM, PM | site / DU | ran_software_upgrade_recovery |
| RAN-015 | Cell overshooting | root | PM (silent) | cell + far cells | ran_cell_overshooting_correction |
| RAN-016 | PIM interference | root | PM (silent) | cell | ran_pim_interference_resolution |
| RAN-017 | Carrier aggregation failure | root / symptom | PM, CM | cell pair | ran_carrier_aggregation_recovery |
| RAN-018 | Low PRB availability | symptom / root | PM, CM | cell | ran_prb_availability_resolution |
| RAN-019 | Voice quality (VoNR) | symptom | PM | cell | ran_voice_quality_resolution |
| RAN-020 | Massive MIMO array fault | root | FM, PM | cell | ran_massive_mimo_recovery |
| SVC-001 | Coverage complaint | entry | PM | area | ran_coverage_complaint_resolution |
| SVC-002 | Throughput / speed complaint | entry | PM | area | ran_speed_complaint_resolution |
| SVC-003 | Dropped call complaint | entry / symptom | PM | cell | ran_dropped_calls_resolution |
| SVC-004 | Planned maintenance window | process | CM | site | ran_maintenance_window_execution |
| SVC-005 | Device issue (UE-specific) | root | PM (per UE) | UE | ran_device_issue_resolution |

Note: the selfHealing demo uses SVC-005 for "UL quality degradation without interference". In ranRCA, SVC-005 keeps the
NeMo meaning (one UE or device type misbehaves). UL quality loss with no interference is split into SVC-005 (one device),
RNX-004 (UL coverage limit) and RNX-007 (RX branch fault).

## Power (NeMo)

| ID | Name | Role | Primary evidence | Scope | NeMo workflow |
|---|---|---|---|---|---|
| PWR-001 | AC mains failure | root | FM, TEL | site | power_ac_failure_recovery |
| PWR-002 | DC rectifier fault | root | FM, TEL | site | power_dc_rectifier_recovery |
| PWR-003 | Battery discharge | symptom / root | TEL, FM | site | power_battery_discharge_response |
| PWR-004 | Generator failure | root | FM, TEL | site | power_generator_failure_recovery |

## Environment (NeMo)

| ID | Name | Role | Primary evidence | Scope | NeMo workflow |
|---|---|---|---|---|---|
| ENV-001 | High site temperature | root / symptom | TEL, FM | site | env_high_temperature_response |
| ENV-002 | HVAC fault | root | FM, TEL | site | env_hvac_fault_recovery |
| ENV-003 | Water intrusion | root | FM | site | env_water_intrusion_response |
| ENV-004 | High humidity | root | TEL | site | env_humidity_threshold_response |
| ENV-005 | Cabinet intrusion | root | FM | site | env_cabinet_intrusion_response |
| ENV-006 | Battery over-temperature | root / symptom | TEL, FM | site | env_battery_temperature_response |

## Transport (NeMo)

| ID | Name | Role | Primary evidence | Scope | NeMo workflow |
|---|---|---|---|---|---|
| TRN-001 | Fiber cut | root | FM, TEL | link (all sites behind it) | transport_fiber_cut_response |
| TRN-002 | Microwave link degradation | root | TEL, FM | link | transport_microwave_degradation_response |
| TRN-003 | MPLS LSP failure | root | FM, TEL | path | transport_mpls_lsp_recovery |
| TRN-004 | Transport packet loss | root / symptom | TEL, PM | path | transport_packet_loss_resolution |
| TRN-005 | Transport high latency | root / symptom | TEL, PM | path | transport_high_latency_resolution |
| TRN-006 | Router CPU high | root | TEL | router | transport_router_cpu_resolution |
| TRN-007 | Interface errors | root | TEL, FM | port | transport_interface_errors_resolution |
| TRN-008 | Routing flap | root | FM, TEL | path | transport_routing_flap_resolution |

## Compute / vRAN cloud (NeMo)

These matter when DU/CU run as VNFs or CNFs (vRAN, as in the oCUDU testbed).

| ID | Name | Role | Primary evidence | Scope | NeMo workflow |
|---|---|---|---|---|---|
| CMP-001 | VM failure | root | FM, TEL | VNF host | compute_vm_failure_recovery |
| CMP-002 | Container crash loop | root | TEL, FM | CNF | compute_container_crash_recovery |
| CMP-003 | K8s node NotReady | root | TEL, FM | node (all pods on it) | compute_k8s_node_recovery |
| CMP-004 | Storage failure | root | TEL, FM | node | compute_storage_failure_recovery |
| CMP-005 | Orchestrator failure | root | TEL, FM | cluster | compute_orchestrator_recovery |
| CMP-006 | CNF pod failure | root | TEL, FM | CNF | compute_cnf_pod_recovery |
| CMP-007 | VNF failure | root | FM, TEL | VNF | compute_vnf_failure_recovery |
| CMP-008 | Compute resource exhaustion | root | TEL, PM | node | compute_resource_exhaustion_resolution |
| CMP-009 | Service mesh failure | root | TEL | cluster | compute_service_mesh_recovery |
| CMP-010 | Image pull failure | root | TEL, CM | CNF | compute_image_pull_recovery |
| CMP-011 | Network policy misconfiguration | root | CM, TEL | cluster | compute_network_policy_recovery |
| CMP-012 | Certificate expiry | root | FM, TEL | interface | compute_certificate_renewal |

## Boundary: core and signaling roots seen from RAN (NeMo, thin cards)

| ID | Name | Role | Primary evidence | Scope | NeMo workflow |
|---|---|---|---|---|---|
| SIG-001 | NG (N2) interface failure | root | FM, PM | gNB (all cells) | signaling_s1_n2_recovery |
| SIG-004 | GTP-U (N3) tunnel failure | root | PM, TEL | gNB / UPF | signaling_gtp_tunnel_recovery |
| SIG-006 | SCTP association failure | root | FM | interface | signaling_sctp_recovery |
| CORE-001 | AMF overload | root | PM | region | core_mme_amf_overload_mitigation |
| CORE-002 | UPF / gateway failure | root | PM | region | core_gateway_failure_recovery |

Deferred (core/signaling phase): CORE-003..005, SIG-002, SIG-003, SIG-005, SIG-007..010.

## ranRCA additions (RNX)

### Radio and RF

| ID | Name | Role | Primary evidence | Scope | Why it is needed |
|---|---|---|---|---|---|
| RNX-001 | Sleeping cell | root | PM (silent) | cell + neighbours | Cell is "up", raises no alarm, but carries no traffic. The textbook counter-only case. |
| RNX-002 | TDD remote interference / atmospheric ducting | root | PM (silent) | cluster | Distant DL lands in local UL. Looks like RAN-003/004 but follows time of day and the first UL symbols. |
| RNX-003 | TDD frame or pattern misalignment | root | PM, CM | cell + neighbours | Neighbour with a wrong TDD pattern or frame offset. Cross-link interference. |
| RNX-004 | UL coverage / link-budget limit | root | PM (silent) | cell | UL fails at the cell edge while DL is fine. Low PHR, high TA, no IoT rise. |
| RNX-005 | DL interference / pilot pollution | root | PM (silent) | area | Good RSRP but poor SINR/CQI from too many overlapping servers. |
| RNX-006 | Crossed feeders / sector swap | root | PM, CM | site | Installation error. Handover and neighbour statistics point the "wrong" way. |
| RNX-007 | RX branch imbalance / diversity fault | root | PM, FM | cell | One RX path is weak. UL degrades without IoT rise; per-branch RSSI differs. |
| RNX-008 | TX power drop / PA degradation | root | PM, FM | cell | Footprint shrinks. Neighbours absorb traffic; no outage. |
| RNX-009 | SSB / beam configuration fault | root | CM, PM | cell | Wrong SSB beam set or power. Coverage holes in some directions. |

### Access, mobility and control channels

| ID | Name | Role | Primary evidence | Scope | Why it is needed |
|---|---|---|---|---|---|
| RNX-010 | RACH / random access failure | root | PM | cell (+ PCI/root-sequence neighbours) | PRACH root sequence collision, wrong preamble format or threshold. Access fails before RRC. |
| RNX-011 | PCI confusion / collision | root | PM, CM | cell pair | Handover to the wrong target, RLF after HO. |
| RNX-012 | Missing neighbour relation | root | PM, CM | cell pair | Drops at a border instead of handovers. |
| RNX-013 | Mobility robustness (too early / too late / ping-pong) | root | PM, CM | cell pair | Handover parameters wrong for the area. |
| RNX-014 | Admission / license capacity limit | root | PM, CM | cell / DU | RRC rejects or throttling at a fixed ceiling while radio is fine. |
| RNX-015 | Paging failure / paging congestion | symptom / root | PM | tracking area | Mobile-terminated setups fail. |
| RNX-016 | PDCCH / CCE blocking | symptom / root | PM | cell | Control channel exhausted. Users scheduled less while PRBs are free. |
| RNX-017 | PUCCH / UCI resource exhaustion | symptom / root | PM | cell | CQI/HARQ feedback lost. Seen in the oCUDU cell metrics. |

### Processing, interfaces and vRAN

| ID | Name | Role | Primary evidence | Scope | Why it is needed |
|---|---|---|---|---|---|
| RNX-018 | DU / L1 processing overload | root / symptom | PM, TEL | DU | Late HARQs, scheduler latency, dropped slots. Compute, not radio. |
| RNX-019 | CU-CP overload | root / symptom | PM, TEL | CU | RRC/NGAP procedures slow or rejected for all DUs behind the CU. |
| RNX-020 | CU-UP overload / F1-U or N3 user-plane loss | root / symptom | PM, TEL | CU-UP | Throughput collapse with good radio. |
| RNX-021 | Fronthaul degradation (eCPRI / O-RAN 7.2) | root | TEL, PM, FM | RU-DU link | Late or lost C/U-plane packets. Looks like radio degradation. |
| RNX-022 | F1 interface failure | root | FM, PM | DU (all cells) | DU-CU link lost. Cells drop or never come up. |
| RNX-023 | Xn interface failure | root | FM, PM | gNB pair | Xn handovers fail and fall back to N2 or fail outright. |
| RNX-024 | PTP / fronthaul timing degradation | root | TEL, FM | site | O-RAN S-plane timing. Distinct from GPS loss on the DU. |

### Service, traffic and observability

| ID | Name | Role | Primary evidence | Scope | Why it is needed |
|---|---|---|---|---|---|
| RNX-025 | Special event / traffic surge | benign | PM | cell + neighbours | Real load. Explains congestion without a fault. |
| RNX-026 | Network slice SLA breach / quota exhaustion | symptom / root | PM, CM | slice | NR SA slicing: one slice starves while the cell is fine. |
| RNX-027 | Energy-saving feature misbehaviour | root | CM, PM | cell + neighbours | Cell put to sleep and not woken; capacity cell missing at busy hour. |
| RNX-028 | Misbehaving UE / signalling storm | root | PM (per UE) | cell | One UE or IoT batch floods RRC or RACH. |
| RNX-029 | PM / observability data gap | benign | PM (missing), TEL | NE | Counters missing because collection failed, not because the cell is down. |
| RNX-030 | Weather or seasonal propagation effect | benign | PM, TEL | area | Rain, foliage or temperature shifts KPIs with no fault. |
| RNX-031 | UL power-control misconfiguration | root | CM, PM | cell | p0/alpha wrong. Low UL SINR with high PHR. |
| RNX-032 | DL scheduler / link adaptation misbehaviour | root | PM, CM | cell | High BLER on a clean channel after a feature or software change. |

## Counts

| Group | Cards | Of which thin (boundary) |
|---|---|---|
| RAN (NeMo) | 25 | 0 |
| Power | 4 | 0 |
| Environment | 6 | 0 |
| Transport | 8 | 0 |
| Compute | 12 | 0 |
| Boundary core/signaling | 5 | 5 |
| ranRCA additions | 32 | 0 |
| **Total** | **92** | 5 |
