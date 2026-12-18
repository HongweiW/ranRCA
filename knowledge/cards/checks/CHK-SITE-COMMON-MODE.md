---
id: CHK-SITE-COMMON-MODE
name: Is it the cell, or everything that shares something with it?
inputs: [CELL_OUT_OF_SERVICE, cell_availability, RRC.ConnMean, VS.HARQ.LateUl, trn.link_state, pwr.dc_bus_voltage, cmp.node_ready]
used_by: [PWR-001, PWR-002, ENV-001, TRN-001, TRN-002, RAN-012, RAN-011, CMP-003, RNX-018, RNX-019, RNX-022, RAN-010]
---

# CHK-SITE-COMMON-MODE Is it the cell, or everything that shares something with it?

## Question
Several cells degrade at once. Do they share a component (RU, DU, site power, transport link, hub, CU, compute node,
TDD group) that explains all of them?

## Method
1. Group the degraded cells by each shared parent in `topology.md`: RU, DU, site, CU-CP/CU-UP, transport link, hub,
   compute node, TDD/sync group.
2. For each parent, compute coverage: degraded cells under it / all cells under it.
3. The parent with coverage near 100 % and the same onset ROP is the **common mode**. A parent covering only some of its
   children is not (unless the pattern matches a known partial mode, such as load shedding of the capacity layer).
4. Look at that parent's own data: alarms and telemetry of the power plant, the link, the DU, the node.

## Reading the result
| Common parent | Typical root |
|---|---|
| one RU (cells of one sector, one band) | RAN-008, RAN-007, RNX-021 |
| one DU (all cells on it) | RAN-012, RNX-018, RNX-022, RAN-014 |
| site, all layers, stepwise by layer | PWR-001 / PWR-002 / PWR-003 load shedding |
| site, all at once, power normal | TRN-001, TRN-002, RAN-012 |
| several sites behind one hub | TRN-003, TRN-006, TRN-008, TRN-001 on the hub uplink |
| all vDUs on one compute node | CMP-003, CMP-008, CMP-001 |
| all cells of one CU | RNX-019, RNX-020, SIG-001 |
| TDD group of a region | RAN-010, RNX-002 |

## Pitfalls
- Shared-parent outages also move traffic to neighbours outside the group. Those neighbours' congestion belongs to the
  same incident.
- Do not pick a high-level parent (region) when a lower one (one hub) already explains all affected cells.
