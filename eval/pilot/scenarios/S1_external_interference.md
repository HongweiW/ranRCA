---
id: S1
truth: {root: RAN-003, cause: "External narrowband transmitter", group: [SVC-002]}
---
ANOMALY SUMMARY  window 2026-12-10 06:00 - 2026-12-11 12:00 (15-min ROPs), baseline = same hour of week, previous 3 weeks

Focus: cell S12-n78-B (site S12, sector B, n78 TDD 273 PRB). Onset ROP 2026-12-10 09:15. Ongoing.

Anomalous on S12-n78-B (value vs baseline, deviation):
- VS.UL.IoTMean 4.1 dB vs 0.4 dB (+3.7 dB) from 09:15, constant day and night
- VS.UL.IoTPrbGroup: groups 6 and 7 at 17.8 and 15.2 dB; other 8 groups 0.2-0.6 dB (baseline all < 1 dB)
- iot_narrowband_index 17.3 dB vs 0.5 dB
- VS.UL.NoiseFloor -119.6 dBm/PRB vs -119.8 (normal)
- rx_branch_spread 0.8 dB (normal)
- iot_symbol_slope 0.3 dB (normal); VS.UL.IoTGP normal
- VS.UL.IoTLoadCorr 0.08 (low); IoT unchanged between 03:00 and 18:00
- ul_bler_initial 21 % vs 9 %; ul_mcs_mean 11.2 vs 17.5; ul_ue_thp 6.1 vs 14.8 Mbit/s (-59 %)
- rrc_fail_noreply_share 78 % vs 41 % (rrc_setup_sr 98.1 % vs 99.6 %)
Normal on S12-n78-B: dl_cqi_mean, dl_bler_initial, dl_ue_thp, RRC.ConnMean, traffic_share_vs_neighbours, du_late_harq, fh_late_rate.

Co-sited: S12-n78-A shows VS.UL.IoTPrbGroup group 7 at 7.9 dB (baseline < 1), mild; S12-n78-C normal. S12-n28-* normal.
First-tier neighbours (S11-n78-C, S13-n78-A, S20-n78-B, S21-n78-A, S12-n78-A, S12-n78-C): IoT normal except S12-n78-A above.

Alarms: RX_HIGH_RTWP on S12-n78-B raised 09:40 (active).
Changes (24 h before onset, cell/site/neighbours): none.
Telemetry: sync.state locked at S12 and neighbours. ext.ducting_index 0.2.
