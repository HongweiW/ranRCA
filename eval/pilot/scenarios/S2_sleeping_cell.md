---
id: S2
truth: {root: RNX-001, cause: "Software hang after restart, upgrade or wake-up", group: [RAN-005]}
---
ANOMALY SUMMARY  window 2026-12-12 00:00 - 2026-12-12 20:00 (15-min ROPs), baseline = same hour of week, previous 3 weeks

Focus: cell S07-n78-A. Onset ROP 2026-12-12 02:30.

Anomalous on S07-n78-A:
- RRC.ConnEstabAtt 0-3 per ROP vs 410 (busy hour baseline 1900) from 02:30: -99 %
- RACH.PreambleACell 0-2 vs 520 (-99.6 %)
- RRC.ConnMean 0.1 vs 38 at 09:00-20:00
- DRB.PdcpSduVolumeDL near 0
- traffic_share_vs_neighbours 0.00 vs 0.19
- CARR.MeanTxPwr 36.2 dBm vs 43.5 dBm at busy hour (baseline at night 41.0); flat since 02:30
Normal on S07-n78-A: cell_availability 100 % (OEU.CellOOSTimeTotal 0), PM files received every ROP, PEE.Voltage.

First-tier neighbours:
- S07-n78-B RRC.ConnMean 61 vs 40 (+52 %), dl_prb_util 88 % vs 63 % at busy hour
- S07-n78-C +31 %; S07-n28-A +44 %, far_ue_share 19 % vs 7 %
- S03-n78-B +22 %, S08-n78-C +18 %
- Neighbours' MM.HoPrepInterReq towards S07-n78-A: 0 since 02:30 (baseline 120-300 per ROP)
- S07-n78-B: MM.HoResAlloInterFail 4.1 % vs 0.3 % from 11:00 (busy hour)

Alarms: DU_RESTART on S07 DU at 02:21 (cleared 02:26). No CELL_OUT_OF_SERVICE, no RU alarms.
Changes: SW_UPGRADE on S07 DU at 02:05 (planned, work order WO-8812, window 01:00-04:00).
Telemetry: sync.state locked; power and transport normal at S07.
