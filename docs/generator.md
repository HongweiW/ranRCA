# Synthetic network generator (M2)

`generator/ranrca_gen` builds a medium NR SA network and simulates 3-4 weeks of PM, FM, change log and telemetry with
injected incidents and benign confounders. It writes the ground truth next to the data.

```
.venv/bin/python -m generator.ranrca_gen --out data/generated/net1 --seed 7      # about 1-2 minutes
.venv/bin/python -m generator.ranrca_gen.check data/generated/net1                 # sanity report
```

## Separation from the knowledge cards (no circularity)

The generator **never reads the cards** (`knowledge/cards/`). It reads only the data dictionary
(`knowledge/dictionary/`), which is the data contract: counter names, alarm names with their delay and reliability,
change and telemetry names. Faults are modelled as **physical mechanisms acting on latent state** (offered users,
attractiveness of a cell, SINR, interference-to-noise per PRB group, battery charge, ...). Counters are then derived
from the latent state with the same formulas whether a fault is present or not. A fault never writes a "signature";
whatever the cards expect must emerge from the mechanism, or the card is wrong.

## Network

| Item | Default |
|---|---|
| Sites | 40 on a jittered grid (2.4 km spacing), 3 sectors each, 4 hubs (one tracking area each) |
| Cells | n78 TDD 273 PRB on every sector (massive MIMO on 30 % of sites); n28 FDD 106 PRB on 10 sites: 150 cells |
| Transport | Fiber or microwave to the hub; 20 % of sites are microwave-chained behind another site |
| Processing | One DU per site; 10 vRAN sites run vDUs on 2 edge-cloud nodes; one CU-CP and one CU-UP per hub |
| Power | Mains, 4 rectifiers, battery 200-600 Ah, generator on 30 % of sites |
| Neighbours | 6 per cell from distance and antenna facing, co-sited cells included |
| Time | 15-min ROPs from a Monday, 28 days; one weekday holiday; incidents only after day 7 (baseline history) |

## Latent state and counter derivation

Per cell and ROP: offered users (diurnal business/residential mix, weekly pattern, daily and per-ROP noise),
attractiveness (1 = serves normally, 0 = takes no UEs), served users after redistribution to neighbours, share of
absorbed (far) UEs, DL SINR offset, UL interference-to-noise per PRB group (10 groups) and per branch, transmit power
drop, availability seconds (fault, manual, energy saving), PM presence.

From these: PRB use from offered volume / spectral efficiency (Shannon-like, capped), throughput from residual
capacity, IoT from own UL load plus external interference, UL SINR from IoT and distance, BLER (link adaptation
keeps it near target until interference changes faster than it can follow), access funnel (preambles → Msg2 → Msg3 →
RRC setup) with Msg3 loss driven by UL SINR, drops and re-establishments from SINR, handovers by neighbour weight,
distributions (CQI, MCS, SINR, RSRP, PHR, TA) sampled around latent means. Base totals are written next to their
sub-counters (sum for counts, weighted mean for throughputs).

## Incident mechanisms in the vertical slice

| Type | Mechanism |
|---|---|
| RAN-003 external UL interference | A source at a location emits in 1-2 PRB groups of n78 with path loss to each cell and antenna facing; continuous, business-hours or random duty; same on all branches, all symbols and the guard period. |
| RAN-016 PIM | A loose connector on one n28 feeder creates intermodulation proportional to the cell's DL transmit power (3 dB per dB): UL noise in the low PRB groups, mostly on one branch; onset sometimes after a site visit. |
| RNX-001 sleeping cell | A hung L2 or cell process: the cell stays in service and raises nothing but takes no UEs; neighbours absorb its users (further away); with the transmitter on, neighbours keep trying handovers that fail. Often after an upgrade or parameter change; ends with a lock/unlock or DU restart. |
| PWR-001 mains failure | Mains lost; generator (if any) may start or fail; battery discharges with site load; capacity layer shed at 40 % charge, site down at low-voltage disconnect; microwave-chained sites behind it go dark; recovery with recharge. |
| RNX-029 PM data gap | Collection fails (management link down, collector/storage, single file): PM rows absent while the cells serve normally. |

Benign confounders: special events (cluster demand surge, sometimes logged), planned maintenance (locks, upgrades,
restarts at night), rain (small SINR loss, microwave fading), nightly energy saving of capacity cells, a holiday,
parameter/SON changes with no effect, and alarm noise (short flaps, door alarms during visits, one-ROP RTWP spikes).

FM alarms use the dictionary's `reliability` (an alarm may never be raised) and `delay`. An alarm raised by an
element that has lost power or management connectivity is not delivered.

## Outputs (`data/generated/<name>/`)

| File | Content |
|---|---|
| `topology/*.parquet` | sites, cells, nodes, links, neighbours |
| `pm_cell.parquet` | one row per cell and ROP that was delivered; all cell and RU counters (RU is 1:1 with cell) |
| `pm_node.parquet` | one row per DU / CU-CP / CU-UP and ROP that was delivered |
| `fm.parquet` | alarms: raised, cleared, object, name, severity |
| `changes.parquet` | change log: time, object, type, detail |
| `telemetry.parquet` | long table: time, object, series, value, text (for enums) |
| `truth.parquet`, `truth.json` | incident instances: type, role, object, start, end, group members, variant |
| `manifest.json` | config, seed, counts |

Columns that do not apply to a cell (SSB beams 2-7 on non-mMIMO cells, RX branches 2-3 on 2-branch cells) are null.
A missing ROP row means the file was not delivered: do not read it as zero.
