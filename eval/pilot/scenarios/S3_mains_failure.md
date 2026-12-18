---
id: S3
truth: {root: PWR-001, cause: "Utility grid outage", group: [PWR-003, RAN-002, RAN-001, RAN-005]}
---
ANOMALY SUMMARY  window 2026-12-14 12:00 - 2026-12-14 21:00 (15-min ROPs), baseline = same hour of week

Focus: site S25 (cells S25-n78-A/B/C, S25-n28-A/B/C) and its neighbours.

Telemetry S25 (1-min, summarised):
- pwr.ac_input_voltage 0 V from 14:02 (baseline 231 V)
- pwr.battery_current -58 A from 14:02; pwr.dc_bus_voltage 54.1 V -> 49.0 V at 16:40 -> 46.1 V at 17:05
- pwr.battery_soc_pct 100 % -> 12 % at 17:05
- pwr.generator_state: off (site has no generator)
- pwr.site_load_w 4.6 kW -> 2.9 kW at 16:45 -> 0 at 17:44
- Site S31 (2.1 km away) and S26: pwr.ac_input_voltage 0 V from 14:02 as well; S26 on generator from 14:06.
Alarms:
- AC_MAINS_FAIL: S31 14:02, S26 14:02. No AC_MAINS_FAIL received from S25.
- BATTERY_DISCHARGING S25 14:03; BATTERY_LOW S25 16:38; LOAD_SHED_ACTIVE S25 16:45
- CELL_OUT_OF_SERVICE S25-n78-A/B/C at 16:45
- GNB_NE_UNREACHABLE S25 at 17:47
PM:
- S25-n78-A/B/C: OEU.CellOOSTimeTotal 900 s per ROP from 16:45; counters normal before 16:45
- S25-n28-A/B/C: in service until 17:44, RRC.ConnMean +70 % from 16:45 (absorbing n78 users), dl_prb_util 94 %
- S25 all cells: no PM records from 17:45
- Neighbours S24-n78-C, S26-n78-A, S30-n28-B: RRC.ConnMean +35 % to +60 % from 17:45, dl_prb_util > 90 %,
  MM.HoResAlloInterFail 5-8 % vs 0.2 %, far_ue_share up; S24-n78-C ul_ue_thp -40 %
- Neighbours' MM.HoExeInterFail towards S25 cells up 16:45-18:30
Changes: none. MAINTENANCE_WINDOW: none.
