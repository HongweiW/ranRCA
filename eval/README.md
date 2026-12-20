# eval/: how ranRCA is scored

Everything that measures ranRCA: the end-to-end evaluation on generated networks, the M1 pilot, external datasets,
and the saved results. The published numbers are in [docs/results.md](../docs/results.md) and what they mean in
[docs/findings.md](../docs/findings.md).

| Path | What it does | Its purpose in ranRCA |
|---|---|---|
| `run_eval.py` | Runs the detector on a generated network, the agent on every case in the chosen modes (`rules`, `bare`, `tools`, `full`, `board`), and scores against `truth.json`: detection recall, top-1 / top-3, grouping F1, false alarms, grounding, tokens and time. Writes `results/<net>-<time>-<tag>.json` + `.md` | The main scorer; every number in the docs comes from it |
| `run_all.sh` | Queue of the M2-M4 runs (net1 ablation, net2, robustness variants) | Re-runs the milestone evaluations in one go: `nohup eval/run_all.sh > eval/results/run-all.log 2>&1 &` |
| `run_ranked.sh` | Queue of the ranked-causes runs (2026-12-20), two queues sharing the vLLM server | Re-runs the current output format on all networks |
| `generator_sanity_net1.md`, `generator_sanity_net2.md` | Output of `python -m generator.ranrca_gen.check` for net1 and net2 | Shows the test data is plausible and every fault is visible before it is scored |
| `pilot/` | M1 pilot: can the model use the cards? See [pilot/README.md](pilot/README.md) | The go / no-go test before all 92 cards were written |
| `external/` | Adapters for data the generator did not make. See [external/README.md](external/README.md) | Checks ranRCA is not only fitted to its own generator |
| `results/` | Saved runs and summaries. See [results/README.md](results/README.md) | The raw record behind every published number |

Runs need the local LLM (vLLM, `RANRCA_LLM_URL`) except `--modes rules`. A full net2 run takes about an hour with
`--jobs 8`.
