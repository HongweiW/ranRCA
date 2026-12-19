# External validation: TeleLogs, TelecomTS, Huawei alarm sets

Started 2026-12-19 from the landscape study (docs/landscape.md). Goal: test ranRCA on data its own generator did not
produce, and turn each dataset into a repeatable test (`eval/external/`), not a one-off.

Data lives in `data/external/` (git-ignored). Label mappings onto ranRCA cards are in `eval/external/mappings.yaml`
for review. Results go to `eval/results/external/`.

## How each dataset connects to ranRCA

| Dataset | What ranRCA layer it can test | What it cannot test | Built |
|---|---|---|---|
| TeleLogs | Card knowledge for RF/mobility causes (tilt, overshooting, interference, PCI, HO, RB shortage); the "tools compute, LLM judges" design on someone else's data | Cell PM counters, alarms, grouping (it is drive-test + engineering parameters) | Mapping C1-C8 → cards (`mappings.yaml`); adapter waits for data access |
| TelecomTS | Card reasoning and the signature shortlist under **poor observability** (one UE's link KPIs, no alarms, no per-PRB/branch/neighbour counters); real jamming | Network scope, baselines over days, alarms, grouping | `eval/external/telecomts.py` + shared runner `common.py` |
| Huawei alarm sets | **Realism of the generator's FM stream**; alarm-type causal learning (cascade-map edges); root-device localisation | Cards (alarm types and devices are anonymous integers) | `eval/external/huawei_alarm.py` (`stats`, `localise`) |

The shared runner scores three rankers on the same cases: `signature` (no LLM, card signatures only), `bare`
(Nemotron + taxonomy), `cards` (Nemotron + taxonomy + compact text of the signature shortlist). Top-1/top-3 count a
hit when the answer is in the label's `accept` list; labels with no card (taxonomy gaps) score the share of "NONE".

## 1. TeleLogs

- Source: HF `netop/TeleLogs` (MIT, but gated: an account must accept the terms; no redistribution), paper
  arXiv 2507.21974 (Huawei). 8 causes C1-C8 of DL throughput < 600 Mbps; input is a drive-test table (speed, serving
  PCI, SS-RSRP, SS-SINR, DL throughput, top-5 neighbour PCI and RSRP, DL RBs) plus engineering parameters per cell
  (azimuth, mechanical and digital tilt, height, PCI, power, beam scenario). Answer is one `\boxed{Cn}`.
- Published baselines (pass@1, test): Qwen2.5-7B 12 %, Qwen2.5-32B 19 %, QwQ-32B 34 %, Qwen3-32B 34 %; fine-tuned
  Qwen2.5-RCA-7B 87 %, -32B 96 %.
- Mapping (review in `mappings.yaml`): C2 tilt → RAN-009; C3 > 1 km → RAN-015; C4 co-frequency non-colocated
  interference → RNX-005; C5 PCI mod 30 → RNX-011; C6 frequent HO and C7 HO thresholds → RNX-013; C8 RBs < 160 →
  RAN-018. **C1 (UE speed > 40 km/h) has no card**, the same gap as TelecomTS "Doppler shift".
- Planned test (three rows, same as the ranRCA ablation):
  1. bare: Nemotron with the question as given (the published setting; compare with the numbers above);
  2. + cards: the same plus the compact text of the 7 mapped cards;
  3. + tools: a small feature tool computes what the cards say to check (serving distance from site coordinates,
     tilt vs distance, PCI mod 30 clashes with the top neighbours, handover count, mean RBs, speed) and the model
     judges from that table. This is the ranRCA design on someone else's data.
- **Blocked on access**: no Hugging Face token on this machine. To unblock: accept the terms at
  https://huggingface.co/datasets/netop/TeleLogs with your account, then run `! hf auth login` here.

## 2. TelecomTS

- Source: HF `AliMaatouk/TelecomTS` (MIT), ICML 2026. Real 5G testbed traces, one UE, 100 ms samples, 18 KPIs.
  Anomalous chunks: 10 synthetic types (formula-injected into real traces) + real over-the-air jamming; 1,180
  anomalous chunks of 128 samples, each with type, span, affected KPIs and a trouble ticket. Downloaded: raw traces +
  anomalous chunks (220 MB of 1.27 GB).
- Adapter: evidence window = the labelled span; reference = same-length windows from normal traffic of the same
  zone and application (jammer: the same trace with the jammer off); robust z → rise/drop/normal. KPIs translated to
  ranRCA items where one exists (RSRP → weak_rsrp_share inverted, BLER, MCS, UL SNR, DL/UL bytes → throughput, PRB
  utilisation); the rest are shown by their own names.
- Smoke test (2 per label, 22 cases): signature 0.10 / 0.25 (top-1 / top-3), bare 0.05 / 0.30, cards 0.10 / 0.35;
  shortlist recall 0.60; "NONE" never chosen for Doppler.
- Full run (20 per label, 220 cases, 200 with a card; `eval/results/external/telecomts-20261219-153408-full.json`):

  | Ranker | Top-1 | Top-3 | Most frequent first answer | Doppler answered NONE |
  |---|---|---|---|---|
  | signature (no LLM) | 0.135 | 0.195 | RAN-004 (wins on handover, congestion, allocation cases) | 0 / 20 |
  | bare Nemotron | 0.010 | 0.300 | RNX-004 on 186 of 200 cases | 0 / 20 |
  | Nemotron + cards | 0.110 | 0.300 | RAN-003 | 0 / 20 |

  Shortlist recall 0.56. Where cards help: co-channel interference mild 0.05 → 0.50 top-1, severe 0.05 → 0.30.
  Where nothing works: handover ping-pong (0 everywhere: no HO counters in the data), real jamming (0.05), antenna
  failure (0 top-1). Signature alone does best on congestion and RF filters (0.25-0.35 top-1).
- What it shows so far:
  1. **Observability limit, as expected**: most card fingerprints rest on counters a UE trace does not have (per-PRB
     IoT, RX branches, neighbours, alarms, change log). With 3-5 measurable items, the cards cannot separate
     interference, RF-chain faults and congestion. This is a property of the input, not only of the cards.
  2. **Signature score flaw**: the score divides by sqrt(items with data), so a card with one measurable item that
     agrees scores as high as a card with five that all agree. RAN-004 tops congestion cases for this reason. Fix:
     weight by coverage (share of the card's items that have data), item 3 of the landscape backlog.
  3. **Bare Nemotron collapses onto RNX-004** (93 % of first answers) whatever the evidence: a prior, not reasoning.
     With cards it moves to RAN-003 for most UL-looking cases. Neither ever answers NONE for the Doppler gap, so
     the prompt's "NONE" escape does not work on this model; the harness needs an explicit "does any card fit?" gate.
  4. **Real jamming is subtle at this granularity**: windows labelled "jamming" show almost no shift against the
     jammer-off reference except the UL buffer. A detector tuned on synthetic faults would miss it.
- Use for ranRCA: a **limited-observability robustness test** (how gracefully ranking degrades when most items are
  n/a), a check of the shortlist score, and a source of UE-level fault shapes. It is not a test of the full
  network harness.

## 3. Huawei alarm sets

- Source: `gcastle-hub/dataset` (MIT). PCIC 2021 real sets: `18V_55N_Wireless` (18 alarm types, 55 devices,
  240 days, 34,838 alarms, type-level causal DAG), two microwave sets (439/474 devices, 6 days, with topology).
  NeurIPS 2023 CSL `espk` sets 1-6 (1 real, 5 simulated; topology, type DAG, and for 5 of them labelled
  snapshots: alarmed devices → root device). The `shaido987/alarm-rca` repo holds only a README; its data is not
  public.

### 3a. Alarm-stream realism (the most useful result so far)

| Measure | Huawei 18V_55N_Wireless (real RAN) | ranRCA net1 | ranRCA net2 |
|---|---|---|---|
| Alarms per device per day | 2.6 | 0.05 | 0.06 |
| Alarms clearing in < 60 s | 37.5 % | 0.5 % | 0.9 % |
| Same alarm again within 1 h of clearing (flapping) | 67 % | 0 % | 0.5 % |
| Storm size (alarms chained by gaps ≤ 5 min), p50 / p90 / max | 1 / 6 / 507 | 1 / 1 / 3 | 1 / 2 / 4 |
| Share of alarms inside storms of ≥ 5 | 51 % | 0 % | 0 % |

ranRCA's FM is about 50 times too quiet and has almost no flapping or storms. The M4 "lossy" variant tests missing
alarms, but not the opposite problem: **too many** alarms. Real NOCs drown in short, repeating alarms. Next step:
an `--alarm-noise realistic` option in the generator calibrated to these numbers (rate, flap share, duration mix,
storm sizes), and a robustness row in the evaluation. (The microwave and espk sets have zero durations or
near-continuous streams, so only the wireless set is used for calibration.)

### 3b. Root-device localisation on espk snapshots

Simple rankers on 188 labelled snapshots (mean 27-36 alarmed devices each): random 0-6 % top-1; degree, centre,
alarm volume and "comes first" (time precedence learned from history over topology links) 0-14 % top-1. Snapshots
carry no time, so these rankers cannot use the incident's own timing; the sets are designed to be solved with the
alarm-type causal graph. Conclusion: not a quick test; it becomes useful when ranRCA adds cross-device localisation
(deferred by decision 2) or an alarm-type causal learner.

### 3c. Alarm-type causal learning (planned)

gCastle THP reaches F1 0.58 on the wireless set's type DAG. Plan: run THP on `18V_55N_Wireless` to reproduce the
published score, then on ranRCA's own generated FM with realistic noise: do the learned edges recover the cascade
map's FM-visible edges? Learned edges become review proposals for the cascade map, never automatic edits.

## Next steps

1. TeleLogs: get access, write the adapter and the feature tool, run the three rows.
2. Fix the signature score (coverage weighting); re-run TelecomTS and the internal eval, report both.
3. Generator: realistic alarm noise calibrated on 3a; add a robustness variant.
4. New card or note for high UE speed / Doppler (TeleLogs C1, TelecomTS Doppler): a cell on a rail line or motorway
   shows HO bursts, high BLER at speed, and normal radio for slow UEs.
5. THP on the wireless set and on generated FM (3c).
