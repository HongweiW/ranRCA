---
id: CHK-IOT-SHAPE
name: Shape of a UL interference rise
inputs: [VS.UL.IoTPrbGroup, VS.UL.IoTMean, VS.UL.NoiseFloor, VS.UL.RTWPBranch, VS.UL.IoTSymbol, VS.UL.IoTGP, VS.UL.IoTLoadCorr, iot_narrowband_index, rx_branch_spread, iot_symbol_slope]
used_by: [RAN-003, RAN-004, RAN-016, RNX-002, RNX-003, RNX-007, RAN-007]
---

# CHK-IOT-SHAPE Shape of a UL interference rise

## Question
The UL noise is up. Is it narrowband, wideband, load-driven (PIM), remote (ducting), cross-link (TDD), or a single RX
path?

## Method
Look at the rise in four directions, in this order. Each one sorts out one look-alike.
1. **Across RX branches:** `rx_branch_spread`. Above 3 dB → one RX path (RNX-007, or RAN-007 for a VSWR fault on that
   branch). Stop here.
2. **Across frequency:** `iot_narrowband_index` and `VS.UL.NoiseFloor`.
   - Index > 6 dB, noise floor normal → narrowband (RAN-003, or RAN-016 if step 4 says load-driven).
   - Index < 3 dB and noise floor up > 3 dB → wideband (RAN-004).
3. **Across UL symbols:** `iot_symbol_slope` and `VS.UL.IoTGP`.
   - Slope > 3 dB and guard-period IoT above the carrier IoT → remote or cross-link interference. (A constant external
     source raises the guard period too, by about the carrier IoT: on its own that is not remote interference.) Night-time over many cells of a region
     → RNX-002. Starting at a neighbour's TDD change or sync loss → RNX-003 (or RAN-010 at that neighbour).
4. **Across time against our own load:** `VS.UL.IoTLoadCorr`, and IoT by hour against `RRU.PrbUsedDl` by hour.
   - Correlation > 0.6 (IoT rises with our DL load) → PIM (RAN-016).
   - Constant, or on a clock schedule unrelated to load → external (RAN-003).

## Reading the result
| Branches | Frequency | Symbols | Time vs own DL load | Points to |
|---|---|---|---|---|
| one branch | any | any | any | RNX-007 / RAN-007 |
| equal | narrowband | flat | uncorrelated | RAN-003 |
| equal | narrowband or wide | flat | correlated | RAN-016 |
| equal | wideband | flat | uncorrelated | RAN-004 |
| equal | wideband | sloping, GP raised | night, regional | RNX-002 |
| equal | wideband | sloping, GP raised | step at a neighbour's change | RNX-003 |

## Pitfalls
- At low traffic the load correlation is weak. Use at least 24 h of ROPs.
- PRB blocking hides nothing in the IoT (IoT is measured on all PRBs), but it hides the KPI impact.
