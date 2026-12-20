# generator/ranrca_gen/: the synthetic network and its ground truth

ranRCA is scored on networks it generates itself. This package builds a medium NR SA network, simulates 3-4 weeks
of 15-minute PM counters, FM alarms, a change log and site telemetry, injects incidents and benign confounders, and
writes the ground truth (`truth.json`) beside the data. The generator never reads the knowledge cards: faults come
from simulated mechanisms, so the cards are tested against physics they did not write (brief decision 7).

```
python -m generator.ranrca_gen --out data/generated/net1 --seed 7                  # net1, preset slice
python -m generator.ranrca_gen --out data/generated/net2 --seed 11 --preset wide   # net2, the main test network
python -m generator.ranrca_gen.check data/generated/net1                           # sanity report
```

Pipeline: topology → latent state and demand → energy saving → incidents and confounders → traffic redistribution →
PM counters → FM, change log, telemetry → truth and manifest. Output goes to `data/generated/<net>/` (git-ignored).
The harness reads it through `harness/store.py`; only `eval/run_eval.py` and the UI read `truth.json`.
Details: [docs/generator.md](../../docs/generator.md).

| File | What it does | Its purpose in ranRCA |
|---|---|---|
| `__main__.py` | Command-line entry point; runs the whole pipeline and writes the network directory | Makes the test networks every score is measured on (net1 slice, net2 wide, net3 quiet) |
| `config.py` | All generator parameters (size, days, ROP length, holidays, quiet days, presets) | The knobs of brief decision 6; stored in the manifest, and the harness reads ROP length and dates from it |
| `topology.py` | Builds sites, cells, DUs/CUs, transport chains, hubs and neighbour relations | The network everything else writes into; neighbour weights drive traffic displacement, and microwave chains let a transport fault take down downstream sites |
| `sim.py` | The hidden latent state (interference, outages, power, sync…), baseline demand, and the event / truth recorders | Keeps truth separate from evidence: the harness only sees what counters and telemetry draw from this state |
| `scenario.py` | M2 incident mechanisms (RAN-003, RAN-016, RNX-001, PWR-001, RNX-029), benign confounders (events, weather, maintenance, data gaps) and `schedule()`, which places everything in time and space | Where the truth comes from: each mechanism changes the latent state, records the alarms and changes the situation would raise, and writes the truth record |
| `scenario_m3.py` | 16 more incident types for M3 across RAN, power, environment, transport and compute, each with its realistic cascade and co-victims | Makes net2 broad enough to test the full taxonomy and the grouping |
| `counters.py` | Derives every PM counter of the dictionary from the latent state, with the same formulas with or without a fault | Produces `pm_cell.parquet` / `pm_node.parquet`, the bulk of the evidence; faults show through normal formulas, as in a real network |
| `telemetry.py` | Infrastructure telemetry per ROP (power, battery, environment, transport, sync, compute, data observability); samples go missing when the site or management path is down | The non-PM evidence the cards use, e.g. battery state during a mains failure, `obs.pm_file_received` to tell a data gap from an outage |
| `dictionary.py` | Reads the data dictionary YAML files (the generator's own copy of the loader) | The contract with the harness: the generator only writes names the harness can resolve; alarm delay and reliability make FM realistically late and lossy |
| `check.py` | Sanity report: is the baseline plausible, and does every injected incident show in the raw data? | A quick check before any evaluation (results in `eval/generator_sanity_net*.md`) |
| `__init__.py` | Package marker with a one-line description | Makes `generator.ranrca_gen` importable (the parent `generator/` holds only an empty `__init__.py`) |
