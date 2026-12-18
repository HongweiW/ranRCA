---
id: CHK-DATA-GAP-VS-OUTAGE
name: Missing counters - outage or data gap?
inputs: [obs.pm_file_received, obs.mgmt_link_up, GNB_NE_UNREACHABLE, CELL_OUT_OF_SERVICE, OEU.CellOOSTimeTotal, RRC.ConnMean, pwr.dc_bus_voltage, trn.link_state]
used_by: [RNX-029, RAN-001, RAN-002, RNX-001, PWR-001, TRN-001, RAN-012]
---

# CHK-DATA-GAP-VS-OUTAGE Missing counters: outage or data gap?

## Question
Counters are missing, or a KPI fell to zero. Is the network element really down, or did only the data stop arriving?

## Method
1. **Missing or zero?** A ROP with no record is missing. A record with zero values is a real measurement of no
   traffic. Zero values with availability 100 % is the sleeping-cell pattern (RNX-001), not a gap.
2. **Do the neighbours react?** Use CHK-TRAFFIC-DISPLACEMENT. A real outage pushes traffic to the neighbours in the same
   ROP. A data gap leaves the neighbours unchanged.
3. **Which path is down?** `obs.mgmt_link_up` false with `trn.link_state` up and power normal → the management or
   collection path only. `trn.link_state` down → transport (TRN-001). Power telemetry falling before the silence →
   power (PWR-001).
4. **What came back?** When data resumes, the gNB may deliver the missing ROPs late. Late ROPs with normal values
   confirm a gap. `OEU.CellOOSTimeTotal` in the late ROPs settles whether the cell was down.

## Reading the result
| Neighbours | Mgmt path | Transport | Power | Points to |
|---|---|---|---|---|
| unchanged | down | up | normal | RNX-029 data gap (benign) |
| absorb traffic | down | down | normal | TRN-001 or TRN-003 |
| absorb traffic | down | down / unknown | falling before silence | PWR-001 → RAN-001 |
| absorb traffic | up | up | normal | RAN-012 / RAN-002 (alarms present) or RNX-001 (no alarm, zeros) |

## Pitfalls
- `GNB_NE_UNREACHABLE` is raised by the OSS for both a real outage and a management-path problem. It does not decide.
- At night neighbours have little traffic to absorb; use RACH and RRC attempt counts, which react even at low load.
