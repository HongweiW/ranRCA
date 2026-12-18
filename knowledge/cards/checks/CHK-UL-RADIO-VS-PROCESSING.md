---
id: CHK-UL-RADIO-VS-PROCESSING
name: Bad UL quality - radio or processing?
inputs: [ul_bler_initial, ul_residual_bler, VS.UL.SinrMean, VS.UL.IoTMean, low_phr_share, far_ue_share, du_late_harq, fh_late_rate, cmp.vdu_l1_core_util_pct, rx_branch_spread]
used_by: [RAN-003, RAN-004, RAN-016, RNX-004, RNX-007, RNX-018, RNX-021, RNX-031, SVC-005]
---

# CHK-UL-RADIO-VS-PROCESSING Bad UL quality: radio or processing?

## Question
UL BLER is up and UL throughput is down. Is the radio channel worse (interference, coverage, RX path, power control),
or is the gNB failing to process good signals (L1 overload, fronthaul loss)?

## Method
1. **Processing first, because it is cheap to exclude:** `du_late_harq`, `fh_late_rate`, `cmp.vdu_l1_core_util_pct`.
   Late HARQs or late fronthaul packets above ~0 → processing or fronthaul. Radio SINR can be fine while BLER is high.
2. **Interference:** `VS.UL.IoTMean` rise > 2 dB → go to CHK-IOT-SHAPE.
3. **RX path:** `rx_branch_spread` > 3 dB → RNX-007.
4. **Coverage and power:** `low_phr_share` and `far_ue_share` high, IoT normal → UL coverage limit (RNX-004). PHR
   **high** (UEs have power to spare) but SINR low → UEs are told to transmit too little: UL power control (RNX-031).
5. **One UE or many:** if per-UE data shows one UE or one device type is responsible → SVC-005 or RNX-028.

## Reading the result
| Late HARQ / FH | IoT | Branch spread | PHR | Points to |
|---|---|---|---|---|
| raised | any | any | any | RNX-018 (DU/L1) or RNX-021 (fronthaul) |
| ~0 | raised | equal | any | interference family (CHK-IOT-SHAPE) |
| ~0 | normal | > 3 dB | any | RNX-007 |
| ~0 | normal | equal | low headroom | RNX-004 |
| ~0 | normal | equal | high headroom | RNX-031 |

## Pitfalls
- Residual BLER (`ul_residual_bler`) above ~1 % with normal SINR is a strong processing hint: HARQ retransmissions are
  failing for non-radio reasons.
- Link adaptation hides moderate radio problems: BLER stays near target while MCS falls. Read MCS and BLER together.
