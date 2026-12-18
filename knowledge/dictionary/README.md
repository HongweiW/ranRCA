# Data dictionary

The shared vocabulary of ranRCA. Cards, the generator and the harness tools all use these names, and nothing else.
The dictionary says **what** each item is and where it comes from. **How to read it for a given incident** is the job of
the cards (`../cards/`).

| File | Content |
|---|---|
| `topology.md` | Managed objects and how they connect (site, gNB, CU/DU, RU, cell, neighbour, infrastructure) |
| `pm_counters.yaml` | PM counters: TS 28.552 measurements plus vendor-style (`VS.`) counters where 3GPP defines none |
| `kpis.yaml` | Derived KPIs (TS 28.554 where it defines them) with their formulas over the counters |
| `fm_alarms.yaml` | FM alarms (X.733 event type, probable cause, raising object, typical delay and suppression behaviour) |
| `change_events.yaml` | CM / change-log event types |
| `telemetry.yaml` | Infrastructure telemetry: power, environment, transport, fronthaul and timing, compute |

## Conventions

- **Names.** 3GPP measurements keep their exact TS 28.552 name, with a section reference in `std`. Vendor-style counters
  use the `VS.` prefix (the 3GPP convention for vendor-specific measurements) and `std: vendor-style`. They model what real
  vendors report but 3GPP does not standardise. The main example is UL interference: TS 28.552 V20.2.0 describes the
  remote-interference and CLI use cases (Annex A.104, A.108) but defines no IoT or RTWP measurement.
- **Collection method** (`method`), as in TS 32.404: `CC` is a cumulative counter over the reporting period, `GAUGE` a
  sampled mean or max, `SI` status inspection, `DER` derived, `DIST` a distribution with bins.
- **Sub-counters** (`per`): a counter can expand per cause, per S-NSSAI, per 5QI, per SSB beam, per RX branch, per PRB
  group or per bin. The expanded names follow 3GPP style: `RRC.ConnEstabFailCause.NoReply`,
  `DRB.UEThpDl.SNSSAI-eMBB`.
- **Scope** is the managed object that reports it (see `topology.md`).
- **Reporting period:** 15 min for PM (the "ROP"), 1 min for telemetry, event-driven for FM and change events.
  The oCUDU testbed track reports 1 s KPM.
- `moves_with` lists the counters that normally move together. It is a reading aid, not a fault signature.
