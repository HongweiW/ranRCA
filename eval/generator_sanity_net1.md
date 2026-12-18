# Sanity report: net1

rows {'pm_cell': 400140, 'pm_node': 128099, 'fm': 183, 'changes': 129, 'telemetry': 2522990}, counter columns 392, missing []

## Baseline (quiet week)

| KPI | p5 | median | p95 | busy-hour median |
|---|---|---|---|---|
| rrc_sr | 98.08 | 99.39 | 100.00 | 99.37 |
| ho_sr | 94.94 | 100.00 | 100.00 | 100.00 |
| drop | 0.00 | 0.00 | 0.18 | 0.04 |
| prb_dl | 4.07 | 16.97 | 52.53 | 25.07 |
| iot | -0.00 | 0.21 | 0.78 | 0.34 |
| iot_spread | 0.07 | 0.19 | 0.34 | 0.19 |
| br_imb | 0.04 | 0.43 | 1.13 | 0.42 |
| ul_bler | 11.98 | 12.34 | 12.72 | 12.34 |
| thp_dl | 23086.72 | 216075.83 | 368666.28 | 204797.09 |
| conn | 2.59 | 28.81 | 86.89 | 43.39 |
| ta_far | 1.70 | 3.06 | 22.97 | 2.98 |

noise alarms in quiet week: 33

## Injected incidents

| iid | type | object | window | signal in vs. same cell before | alarms |
|---|---|---|---|---|---|
| RNX-030-039 | RNX-030 | AREA-H3 | 11-09 22:30..11-10 03:45 |  |  |
| RNX-001-009 | RNX-001 | S05-2-n78 | 11-10 06:15..11-10 11:45 | conn 17.8->0.5, RRC SR 99.3->100.0, oos 0s |  |
| RNX-029-022 | RNX-029 | S10 | 11-10 13:15..11-10 22:45 | rows/cell 0 of 38, variant=mgmt_link | GNB_NE_UNREACHABLE |
| RNX-025-029 | RNX-025 | S07-1-n78 | 11-10 18:45..11-10 23:00 | conn 18->93, PRB 10->43%, thp 254839->184359 |  |
| SVC-004-032 | SVC-004 | S30 | 11-11 00:30..11-11 03:30 | oos 56 min, action=lock | CELL_ADMIN_LOCKED |
| RAN-016-006 | RAN-016 | S17-3-n28 | 11-11 11:15..11-17 05:45 | p90 IoT 0.2->5.9 dB, spread 0.3->11.3, br_imb 0.4->4.0, UL BLER 13->29% | RX_HIGH_RTWP |
| PWR-001-014 | PWR-001 | S16 | 11-11 16:00..11-12 01:30 | rows/cell 38 of 38, oos 0 min, gen=none, shed=n, off=n | AC_MAINS_FAIL, BATTERY_DISCHARGING |
| RNX-030-040 | RNX-030 | AREA-H3 | 11-11 17:15..11-12 00:15 |  |  |
| RNX-025-027 | RNX-025 | S11-3-n78 | 11-11 18:45..11-11 22:00 | conn 38->161, PRB 23->94%, thp 185166->39492 |  |
| RNX-029-023 | RNX-029 | S13 | 11-11 23:45..11-12 05:15 | rows/cell 0 of 22, variant=file |  |
| PWR-001-017 | PWR-001 | S20 | 11-12 05:15..11-12 13:30 | rows/cell 16 of 33, oos 0 min, gen=failed, shed=n, off=y | AC_MAINS_FAIL, BATTERY_DISCHARGING, DC_LOW_VOLTAGE, GNB_NE_UNREACHABLE |
| RNX-001-011 | RNX-001 | S18-3-n78 | 11-12 14:30..11-14 00:00 | conn 56.1->1.1, RRC SR 99.3->100.0, oos 0s | CELL_ADMIN_LOCKED |
| RNX-025-025 | RNX-025 | S23-3-n78 | 11-12 18:15..11-12 21:45 | conn 29->102, PRB 20->64%, thp 176241->97436 |  |
| RNX-029-024 | RNX-029 | S38 | 11-13 06:45..11-13 15:30 | rows/cell 0 of 35, variant=file |  |
| SVC-004-037 | SVC-004 | S04 | 11-14 01:00..11-14 04:00 | oos 25 min, action=upgrade |  |
| RNX-029-020 | RNX-029 | H4 | 11-14 08:15..11-14 16:30 |  |  |
| PWR-001-018 | PWR-001 | S21 | 11-14 11:45..11-14 15:15 | rows/cell 0 of 14, oos 0 min, gen=none, shed=n, off=y | AC_MAINS_FAIL, BATTERY_DISCHARGING, DC_LOW_VOLTAGE, GNB_NE_UNREACHABLE |
| RNX-030-041 | RNX-030 | AREA-H1 | 11-14 15:30..11-14 20:00 |  |  |
| SVC-004-031 | SVC-004 | S37 | 11-15 00:30..11-15 03:15 | oos 25 min, action=upgrade | DOOR_OPEN |
| RNX-001-010 | RNX-001 | S16-3-n78 | 11-15 11:15..11-16 18:45 | conn 21.4->0.5, RRC SR 99.5->100.0, oos 0s |  |
| RAN-016-007 | RAN-016 | S36-3-n28 | 11-15 15:45..11-22 22:15 | p90 IoT 0.2->4.7 dB, spread 0.3->9.6, br_imb 1.0->2.8, UL BLER 13->24% | RX_HIGH_RTWP |
| RNX-030-042 | RNX-030 | AREA-H3 | 11-16 17:00..11-16 22:00 |  |  |
| RAN-016-008 | RAN-016 | S33-1-n28 | 11-17 15:45..11-23 09:00 | p90 IoT 0.1->3.6 dB, spread 0.3->8.2, br_imb 0.4->2.9, UL BLER 13->20% | RX_HIGH_RTWP |
| RAN-016-005 | RAN-016 | S29-3-n28 | 11-17 16:45..11-20 06:30 | p90 IoT 0.2->5.6 dB, spread 0.3->11.1, br_imb 0.4->3.9, UL BLER 13->27% |  |
| RNX-025-026 | RNX-025 | S12-1-n78 | 11-17 17:45..11-17 22:30 | conn 56->379, PRB 30->100%, thp 194402->16765 |  |
| RNX-029-019 | RNX-029 | S28 | 11-18 00:30..11-18 03:00 | rows/cell 0 of 10, variant=file |  |
| RAN-003-001 | RAN-003 | S30-2-n78 | 11-21 19:30..11-25 11:45 | p90 IoT 0.2->8.6 dB, spread 0.3->15.0, br_imb 0.7->0.7, UL BLER 13->37% | RX_HIGH_RTWP |
| SVC-004-033 | SVC-004 | S07 | 11-22 01:00..11-22 04:15 | oos 145 min, action=lock | CELL_ADMIN_LOCKED |
| SVC-004-035 | SVC-004 | S35 | 11-22 01:00..11-22 04:15 | oos 104 min, action=lock | CELL_ADMIN_LOCKED |
| RNX-001-012 | RNX-001 | S24-2-n78 | 11-23 10:30..11-24 22:45 | conn 38.8->0.8, RRC SR 99.5->100.0, oos 0s | CELL_ADMIN_LOCKED |
| RNX-025-028 | RNX-025 | S14-1-n78 | 11-24 19:30..11-25 00:30 | conn 40->113, PRB 23->59%, thp 198198->134311 |  |
| RNX-025-030 | RNX-025 | S34-2-n78 | 11-24 19:45..11-24 23:00 | conn 47->109, PRB 28->66%, thp 181543->102992 |  |
| RAN-003-004 | RAN-003 | S26-2-n78 | 11-25 02:15..11-26 06:45 | p90 IoT 0.9->5.7 dB, spread 0.3->13.2, br_imb 1.1->1.1, UL BLER 13->28% | RX_HIGH_RTWP |
| PWR-001-015 | PWR-001 | S28 | 11-25 17:30..11-25 20:00 | rows/cell 10 of 10, oos 0 min, gen=none, shed=n, off=n | AC_MAINS_FAIL, BATTERY_DISCHARGING |
| SVC-004-034 | SVC-004 | S03 | 11-26 00:30..11-26 03:00 | oos 153 min, action=lock | CELL_ADMIN_LOCKED |
| RNX-029-021 | RNX-029 | H1 | 11-26 04:00..11-26 11:45 |  |  |
| SVC-004-036 | SVC-004 | S18 | 11-27 01:00..11-27 04:15 | oos 85 min, action=lock | CELL_ADMIN_LOCKED, DOOR_OPEN |
| RAN-003-002 | RAN-003 | S39-3-n78 | 11-27 20:30..11-28 16:45 | p90 IoT 0.4->5.9 dB, spread 0.3->14.5, br_imb 0.4->0.4, UL BLER 13->28% | RX_HIGH_RTWP |
| RAN-003-003 | RAN-003 | S01-2-n78 | 11-27 23:15..11-30 00:00 | p90 IoT 0.4->2.9 dB, spread 0.3->10.0, br_imb 0.4->0.4, UL BLER 13->18% |  |
| SVC-004-038 | SVC-004 | S18 | 11-28 01:00..11-28 03:30 | oos 28 min, action=lock | CELL_ADMIN_LOCKED, DOOR_OPEN |
| PWR-001-016 | PWR-001 | S22 | 11-28 10:00..11-28 13:45 | rows/cell 15 of 15, oos 0 min, gen=none, shed=n, off=n | AC_MAINS_FAIL, BATTERY_DISCHARGING |
| RNX-001-013 | RNX-001 | S05-3-n78 | 11-28 11:45..11-29 06:00 | conn 56.5->1.0, RRC SR 99.5->100.0, oos 0s | CELL_ADMIN_LOCKED |
| RNX-030-043 | RNX-030 | AREA-H3 | 11-28 21:15..11-29 04:45 |  |  |
