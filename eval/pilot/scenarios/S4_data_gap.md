---
id: S4
truth: {root: RNX-029, cause: "PM / observability data gap", group: []}
---
ANOMALY SUMMARY  window 2026-12-15 06:00 - 2026-12-15 14:00 (15-min ROPs), baseline = same hour of week

Focus: site S18 (6 cells). Onset ROP 08:00.

- All 6 S18 cells: no PM records for ROPs 08:00-11:15 (14 ROPs missing). Records resume 11:30; the late ROPs
  08:00-11:15 were delivered at 11:40 with OEU.CellOOSTimeTotal 0 and RRC.ConnMean within baseline (+-8 %).
- Alarms: GNB_NE_UNREACHABLE S18 07:58 - 11:27. No CELL_OUT_OF_SERVICE, no power or transport alarms.
- Telemetry: obs.pm_file_received false 08:00-11:15; obs.mgmt_link_up false 07:58-11:27; trn.link_state up (S18 to
  hub H2); trn.packet_loss_pct 0.00; pwr.ac_input_voltage 230 V; pwr.dc_bus_voltage 54.2 V.
- First-tier neighbours of S18 cells (9 cells): RRC.ConnMean, dl_prb_util, MM.HoPrepInterReq towards S18 all within
  baseline during 08:00-11:15.
- Changes: TRANSPORT_CHANGE on hub H2 at 07:55 (OAM VLAN re-numbering, work order WO-9120).
