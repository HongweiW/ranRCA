# eval/external/: tests on data ranRCA did not generate

ranRCA's main scores come from its own generator. These adapters turn public datasets into repeatable tests, so
ranRCA is also checked against data made by someone else. Data is downloaded to `data/external/` (git-ignored);
results go to `eval/results/external/`. Write-up: [docs/external_validation.md](../../docs/external_validation.md).

```bash
.venv/bin/python eval/external/telecomts.py --per-label 20 --modes signature,bare,cards --jobs 4
```

| File | What it does | Its purpose in ranRCA |
|---|---|---|
| `common.py` | Shared pieces: the `ExtCase` shape (item states, evidence table, context, truth label, accepted card ids) and three rankers scored on the same cases: `signature` (no LLM), `bare` (LLM + taxonomy) and `cards` (LLM + shortlisted cards) | Lets every dataset be scored the same way as the harness |
| `telecomts.py` | TelecomTS adapter (one UE, one cell, 100 ms samples; synthetic anomalies plus a real jammer): maps each anomaly window onto ranRCA item states and runs the rankers | The external test that reaches the cards |
| `huawei_alarm.py` | Huawei alarm sets (PCIC 2021, NeurIPS 2023 CSL): `stats` compares real alarm-stream statistics with the generator's FM; `localise` scores simple root-device rankers on labelled alarm storms | Calibrates the generator's alarm noise and tests the "root comes first and explains its co-victims" idea behind grouping |
| `mappings.yaml` | Each dataset label → the ranRCA card ids that count as correct (empty = taxonomy gap), with a note on the judgement | The domain judgement behind the external scores; change it here if you disagree, then re-score |
