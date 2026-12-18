# Topology model

The object model that both the synthetic network and the cards use. The names follow the TS 28.541 NR NRM where one
exists.

```
Region
 └─ Hub (transport aggregation node, router)          ── TRN-* faults here hit every site behind it
     └─ Site (physical location)
         ├─ PowerPlant (AC mains, rectifiers, batteries, generator)   ── PWR-*
         ├─ Shelter / Cabinet (HVAC, sensors)                         ── ENV-*
         ├─ TransportLink  site -> hub (fiber or microwave)           ── TRN-*, RAN-011
         ├─ GnbCuCp, GnbCuUp  (at the site, or pooled at the hub/edge cloud)
         ├─ GnbDu  (baseband / vDU on a compute node)                 ── RAN-012, RNX-018, CMP-*
         │   └─ RU  (radio unit, one per sector and band)             ── RAN-008, RAN-007, RNX-007, RNX-021
         │       └─ NRCellDU / NRCellCU  (one per carrier)            ── most RAN-* and RNX-*
         │           └─ SSB beams (8 for massive MIMO cells, 1-4 otherwise)
         └─ SyncSource (GNSS receiver, PTP grandmaster or boundary clock) ── RAN-010, RNX-024
EdgeCloud (K8s cluster hosting vDU/vCU pods for the vRAN sites)       ── CMP-*
Core: AMF, UPF (one pool per region)                                   ── boundary cards
```

## Relations the RCA uses

| Relation | Meaning | Used for |
|---|---|---|
| `cell -> neighbours` | First-tier neighbour relation list (NRCellRelation), with HO attempt share | Traffic moving to neighbours; HO and PCI problems; sleeping cell |
| `cell -> co-sited cells` | Same site: other sectors and bands | Site-level roots (power, transport, DU) hit every co-sited cell |
| `cell -> RU -> DU -> CU` | Processing chain | DU/CU roots hit every cell on that DU/CU |
| `site -> hub -> region` | Transport tree | Transport roots hit every site behind a hub |
| `site -> power plant, cabinet` | Infrastructure | Power and environment roots |
| `vDU/vCU -> compute node -> cluster` | vRAN hosting | Compute roots hit every function on that node or cluster |
| `cell -> TDD group` | Cells sharing a TDD pattern and sync | TDD misalignment, GPS loss, remote interference |

## Medium synthetic network (target for M2)

- About 40 sites in one region, 4 hubs, 1 edge cloud with 2 compute nodes for about 10 vRAN sites.
- Each site has 3 sectors. Each sector has an n78 TDD 3.5 GHz carrier (100 MHz, 273 PRB; massive MIMO on about 30%
  of sites) and, on about half the sites, an n28 FDD 700 MHz coverage carrier (20 MHz, 106 PRB). That is 120-150 cells.
- About 6 first-tier neighbours per cell, intra- and inter-frequency.
- 3 S-NSSAIs: eMBB (SST 1), URLLC (SST 2), mIoT (SST 3). 5QIs: 1 (VoNR), 5 (IMS signalling), 8 and 9 (data).
