---
id: S5
truth: {root: RAN-016, cause: "PIM", group: []}
---
ANOMALY SUMMARY  window 2026-12-01 - 2026-12-16 (15-min ROPs), baseline = same hour of week, 3 weeks before window

Focus: cell S33-n28-C (n28 FDD 700 MHz, 106 PRB). Onset gradual from about 2026-12-03, after heavy rain on 12-02.

Anomalous on S33-n28-C:
- VS.UL.IoTMean busy hour (18:00-21:00) 6.8 dB vs 0.6 dB; night (02:00-05:00) 0.9 dB vs 0.4 dB
- VS.UL.IoTPrbGroup: groups 0-3 raised the most at busy hour (9-12 dB), groups 4-9 2-5 dB
- iot_narrowband_index 7.5 dB at busy hour, 0.8 dB at night
- VS.UL.NoiseFloor +3.1 dB at busy hour, normal at night
- VS.UL.IoTLoadCorr 0.86 (baseline 0.05); IoT by hour tracks RRU.PrbUsedDl and CARR.MeanTxPwr of the same cell
- rx_branch_spread 1.4 dB (normal); iot_symbol_slope n/a (FDD)
- ul_bler_initial 17 % vs 9 % at busy hour; ul_ue_thp -38 % at busy hour, normal at night
- dl_cqi_mean, dl_ue_thp normal
Co-sited S33-n78-C normal. Neighbours normal.
Alarms: none. RX_HIGH_RTWP not raised (threshold not held for 15 min).
Changes: none in 30 days. HW_REPLACEMENT on S33 sector C feeder on 2026-11-02.
Telemetry: ext.rain_rate_mmh 31 on 2026-12-02 night.
