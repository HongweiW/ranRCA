# Landscape study: RAN RCA and fault classification (2026-12-19)

What ranRCA covers today, which public projects and datasets are closest to it, and what is worth taking from them.
Star counts and dates are from the GitHub API on 2026-12-19. "Not checked" means only the README or paper abstract
was read, not the code.

## 1. What ranRCA covers

### Three layers of coverage

| Layer | Count | Where |
|---|---|---|
| Incident types with an interpretation card | 92 (25 RAN NeMo, 4 power, 6 environment, 8 transport, 12 compute, 5 boundary core/signalling, 32 RNX additions) plus 6 shared check cards | `knowledge/taxonomy.md`, `knowledge/cards/` |
| Incident types the generator can simulate | 24 (19 fault roots, 1 symptom/root, 3 benign, 1 process) | `generator/ranrca_gen/`, net1 + net2 truth |
| Incident types evaluated end to end | net1: 8 types (43 instances); net2: 24 types (80 instances, 58 faults); robustness variants: no alarms, lossy alarms/change log/PM, quiet network | `eval/`, `data/generated/` |

### Simulated and evaluated (24)

| Group | Types |
|---|---|
| RF / interference | RAN-003 external UL interference, RAN-004 high RTWP, RAN-016 PIM, RNX-002 TDD ducting, RNX-007 RX branch fault, RNX-008 TX power drop, RNX-031 UL power-control misconfig |
| Equipment / outage | RAN-002 sector outage, RAN-007 VSWR, RAN-012 BBU/DU fault, RNX-001 sleeping cell, RNX-018 DU/L1 overload |
| Sync | RAN-010 GPS/sync loss |
| Capacity | RAN-005 congestion, RNX-027 energy-saving misbehaviour |
| Power / environment | PWR-001 mains failure, PWR-002 rectifier fault, ENV-002 HVAC fault |
| Transport | TRN-001 fibre cut, TRN-002 microwave degradation |
| Benign / process | RNX-025 special event, RNX-029 PM data gap, RNX-030 weather, SVC-004 maintenance |

### Carded but not simulated (68)

| Group | Not simulated yet | Simulation difficulty |
|---|---|---|
| Mobility / neighbours | RAN-006 HO failure, RNX-011 PCI confusion, RNX-012 missing neighbour, RNX-013 MRO, RNX-006 crossed feeders, RNX-023 Xn failure | Medium: needs per-relation HO counters (`HO.*` per NRCellRelation) in the generator |
| Coverage geometry | RAN-009 RET/tilt, RAN-015 overshooting, RNX-005 pilot pollution, RNX-009 SSB/beam, RNX-004 UL coverage limit, SVC-001 coverage complaint | Medium: needs TA/RSRP distribution shifts and neighbour footprint changes |
| Access / control channels | RNX-010 RACH, RNX-014 admission/licence, RNX-015 paging, RNX-016 PDCCH blocking, RNX-017 PUCCH exhaustion, RNX-028 signalling storm | Low to medium: the access funnel already exists |
| Config / software | RAN-013 parameter misconfig, RAN-014 failed upgrade, RNX-003 TDD misalignment, RNX-032 link adaptation, RAN-017 CA failure, RAN-018 low PRB availability, RNX-026 slice SLA | Low: change log + counter effect |
| Equipment | RAN-008 RRU comms, RAN-020 mMIMO array, RAN-001 site down (only as a PWR-001 effect today) | Low |
| vRAN / interfaces | CMP-001..012, RNX-019 CU-CP overload, RNX-020 CU-UP loss, RNX-021 fronthaul, RNX-022 F1, RNX-024 PTP | Medium: telemetry exists, counter effects need modelling |
| Transport | TRN-003..008, RAN-011 backhaul degradation | Low: TRN-001/002 pattern |
| Power / environment | PWR-003/004, ENV-001, ENV-003..006 | Low: FM + telemetry mostly |
| Service / entry | SVC-002/003/005, RAN-019 VoNR | Medium: SVC-005 needs per-UE data |
| Boundary | SIG-001/004/006, CORE-001/002 | Deferred by decision 3 |

### Gaps against the outside world

Scenarios found in the projects and datasets below that ranRCA has no card for:

| Scenario | Seen in | Recommendation |
|---|---|---|
| IPsec / security gateway tunnel failure (backhaul up, S1/NG down) | Vendor NOC practice; not in NeMo SOPs | Add a card (transport/boundary). Common real cause of "all cells of a site lose NG while transport looks fine". |
| Transport QoS / DSCP misconfiguration (loss only for some traffic classes) | Transport RCA literature | Add as a variant of TRN-004 or a new TRN card. |
| UE speed / drive-test-only causes (TeleLogs C7 "vehicle > 40 km/h") | TeleLogs | Out of scope: ranRCA works on cell PM, not UE traces. Note it when mapping TeleLogs. |
| "Neighbour gives better throughput" (TeleLogs C3) | TeleLogs | Covered by RNX-013 / RAN-006 in spirit; check that the cards mention a missed or late handover to a better cell. |
| Admin-locked or barred cell outside a maintenance window | Vendor NOC practice | Fold into RAN-013 or SVC-004 as a variant ("lock never undone"). |
| Jamming (intentional, wideband) | TelecomTS (real jamming) | Covered by RAN-004/RAN-003; add the jamming wording to the card so the model finds it. |
| LTE / EN-DC anchor faults (NSA) | Most public datasets are LTE or NSA | Deferred by decision 12; record it as the first item of the LTE layer. |
| Site power loss leaves no alarm from the site itself | "Every Alarm Has a Cause" (all alarm-only methods score ~0 here) | Already handled (PWR-001, CHK-DATA-GAP-VS-OUTAGE). Good evidence that the PM-plus-FM design is right. |

## 2. Closest repositories

Ranked by how close they are to ranRCA: an LLM agent on cell-level RAN data, with knowledge, grounded evidence and
cascade grouping. No public project matches it. The open field splits into (a) small RAN RCA projects, mostly
portfolio-sized, (b) telecom datasets and benchmarks, and (c) mature RCA tooling from cloud/microservice AIOps.

### a) RAN / telecom RCA projects

| Repo | Stars | Licence | What it is | Closeness | Value for ranRCA |
|---|---|---|---|---|---|
| [rajibdash/LLM-enabled-RCA-for-RAN](https://github.com/rajibdash/LLM-enabled-RCA-for-RAN) | 1 | GPL-3.0 | Reference implementation of the SEKA-FT paper (arXiv 2609.02805, IEEE Wireless Comms Mag.): ingestion → correlation → retrieval → candidate generation → evidence-grounded validation. Evaluated on TeleLogs and TelecomTS. | **Highest in design**: same "LLM inside a structured evidence pipeline" thesis | Read the paper for related-work framing and its validation stage. GPL: do not copy code. |
| [RaktimChandra/cellwatch](https://github.com/RaktimChandra/cellwatch) | 0 | MIT | Streaming detectors on cell KPIs → correlate → localise (cell/site) → ranked cause with evidence lines. | **High in mechanics**: same detect → group → localise → explain chain, rule-based | Two ideas to copy: (1) **signature coverage and purity** ("100 % of expected counters seen, 100 % of observed explained") as a shortlist score; (2) **layer precedence**: the most upstream deviating layer (power > transport > compute > radio) is the cause. |
| [alabayusuf010-afk/telecom-agentic-noc](https://github.com/alabayusuf010-afk/telecom-agentic-noc) | 0 | none | Tool-calling NOC agent over alarms and site inventory, with remediation playbooks. | Medium (demo-sized) | Little beyond what the selfHealing demo has. |
| [dim-tsoukalas/rag-rca-telecom](https://github.com/dim-tsoukalas/rag-rca-telecom) | 4 | none | RAG over KPI rows plus 15 incident reports; 3 injected fault types on the Irish 5G trace dataset; Llama 3.2 3B. | Low to medium | Shows the limit of plain RAG over rows. ranRCA's tools-first harness is the stronger design. |
| [aysalry/telecom-fault-diagnosis](https://github.com/aysalry/telecom-fault-diagnosis) | 1 | MIT | Fixed access network: 1,420 threshold alarms → 77 physical events using topology; 72.7 % attributed upstream of the reporting device. | Medium (grouping) | A good **reporting metric**: share of incidents whose root is not the element that shows the loudest symptom. Add it to the eval summary. |
| [adityonugrohoid/telecom-root-cause-analysis](https://github.com/adityonugrohoid/telecom-root-cause-analysis) | 0 | MIT | XGBoost ranks the root alarm in an alarm cascade; incident-level split to avoid leakage. | Low to medium | The **group split** point applies if ranRCA ever trains anything: split by incident, not by row. |
| [aditya-datahub/lte-kpi-monitor](https://github.com/aditya-datahub/lte-kpi-monitor) | 0 | none | Hourly LTE KPIs, threshold alarms, rule: one cell → radio, whole site → transport. | Low | Confirms that CHK-SITE-COMMON-MODE is the first rule everyone writes. |
| [jiabaoz-linus/CausaLM-Net](https://github.com/jiabaoz-linus/CausaLM-Net) | 0 | MIT | LLM-selected KPIs + learned causal graph + GNN for fault diagnosis in cloud-native 5G base stations. | Medium (vRAN) | LLM-based KPI selection is the same idea as the card's counter lists. Model-heavy, not interpretable enough for the brief. |
| [Prashant05may/5GSyntheticLogGenerator](https://github.com/Prashant05may/5GSyntheticLogGenerator) | 0 | none | Synthetic RAN + core + IMS counters, KPIs, alarms, events at 15-min ROPs. | Medium (generator) | A second, independent generator. Could serve as a small **non-circular test set** (decision 7) if its fault labels are usable; not checked. |
| [Luke-J-Miller/AlarmOracle](https://github.com/Luke-J-Miller/AlarmOracle) | 1 | none | Hawkes-process causal discovery on synthetic Huawei-style alarm cascades. | Low | Background for alarm-only causal methods. |
| [mohammedfaraz23/Adaptive-Multi-Agent-Telecom-Self-Healing](https://github.com/mohammedfaraz23/Adaptive-Multi-Agent-Telecom-Self-Healing) | 1 | n/a | Multi-agent predictive fault diagnosis and self-healing. | Low | Not checked beyond the description. |

### b) Telecom datasets and benchmarks (external anchors, decision 7)

| Resource | What it is | Value for ranRCA |
|---|---|---|
| **TeleLogs** ([HF netop/TeleLogs](https://huggingface.co/datasets/netop/TeleLogs), paper [arXiv 2507.21974](https://arxiv.org/abs/2507.21974), Huawei) | Synthetic 5G drive-test user-plane data plus engineering parameters (azimuth, tilt, PRBs). Task: pick one of 8 causes (C1–C8) of DL throughput < 600 Mbps. Part of the GSMA Open-Telco LLM benchmarks; also the 2025 ITU/Zindi "AI Telco Troubleshooting Challenge". Gated, no redistribution. | **Best external check of the cards' RF knowledge.** Map C1–C8 onto cards (C1 tilt too large → RAN-009; C2 overshooting > 1 km → RAN-015; C3 better neighbour → RNX-013/RAN-006; PCI mod-30 → RNX-011; low scheduled RBs → RAN-018/RAN-005; speed → out of scope). Run Nemotron bare vs Nemotron + the matching cards. This measures card value on data that ranRCA's generator never touched. |
| **TelecomTS** ([Ali-maatouk/TelecomTS](https://github.com/Ali-maatouk/TelecomTS), ICML 2026, MIT) | Real 5G testbed KPIs (PHY/MAC/network), absolute scale kept, anomalies with type, duration, affected KPIs and a trouble ticket; includes real jamming. | **Detector robustness on real noise**: zero-inflated, bursty data. Also an RCA test for the RF/congestion cards. Their finding that frontier LLMs flag everything (recall ≈ 1, precision ≈ 0.2) supports keeping detection in code. |
| **Huawei telecom alarm data**: [shaido987/alarm-rca](https://github.com/shaido987/alarm-rca) (672k alarms, 3,818 devices, 78 types; root-cause alarm ground truth), PCIC 2021 causal-discovery sets mirrored at [gcastle-hub/dataset](https://github.com/gcastle-hub/dataset) (MIT), [huawei-noah/trustworthyAI](https://github.com/huawei-noah/trustworthyAI) gCastle (Apache-2.0, 1.1k stars) | Real operator alarm streams with device topology and labelled root alarms / devices. | **FM-side check of grouping**: does the cascade map plus grouping tool put the right device at the root of a real alarm storm? gCastle provides alarm causal-discovery algorithms (e.g. THP, topological Hawkes) that could suggest missing cascade edges. Treat them as proposals for review, not as card edits. |
| **"Every Alarm Has a Cause"** ([arXiv 2610.30004](https://arxiv.org/pdf/2610.30004)) | Open alarm-storm generator on real backbone topologies with exact root causes; fields bound to NORIA-O, RFC 8632, TMF642; nine baselines. | Two findings to use: the **"earliest critical alarm" baseline scores 0.65 top-1**, so add it as a trivial baseline next to `rules`; and alarm-only methods score ~0 when site power goes (which ranRCA handles). Code location not confirmed. |
| **TN-AutoRCA** ([arXiv 2507.18190](https://arxiv.org/abs/2507.18190)) | Alarm-based base-station RCA: knowledge graph + alarms + expert prompts into an LLM; an agent improves a code solution through a contrastive feedback loop. | A pattern for M3's open item "knowledge fixes the evaluation exposes": put wrong and right cases side by side and have the model propose a card edit. Keep the user's review in the loop to avoid circular tuning. |
| **TelcoAgent-Bench** ([BrahiM-Mefgouda/TelcoAgent](https://github.com/BrahiM-Mefgouda/TelcoAgent), arXiv 2604.06209) | Blueprint-driven troubleshooting scenarios; scores intent, tool order, resolution and **stability across variants of one blueprint**. | Adopt the **stability metric** for M4: the same incident rendered with different seeds, sites, alarm loss and timing should get the same verdict. |
| **CTBench** ([arXiv 2608.12002](https://arxiv.org/abs/2608.12002)), **NIKA** ([sands-lab/nika](https://github.com/sands-lab/nika), 87 stars), **LLM4NetLab** ([zhihao1998/LLM4NetLab](https://github.com/zhihao1998/LLM4NetLab)) | Agent benchmarks for IP/transport troubleshooting with replayed or emulated tools. | Design reference for a replay-tool eval: CTBench scores evidence extraction separately from the answer, like ranRCA's evidence quality. CTBench reports agents are weakest on evidence-grounded RCA under partial observability, which matches the M4 no-alarm/lossy variants. |
| **GSMA Open-Telco LLM benchmarks** ([GSMA page](https://www.gsma.com/get-involved/gsma-foundry/gsma-open-telco-llm-benchmarks/), [HF blog](https://huggingface.co/blog/otellm/gsma-benchmarks)) | TeleQnA ([netop-team/TeleQnA](https://github.com/netop-team/TeleQnA)), 3GPP-TSG, TeleLogs and others, run with Inspect AI. | Quick knowledge check of Nemotron-3-Nano before and after any fine-tune. GSMA reports a fine-tuned small model (AT&T Gemma) led on TeleLogs: small models can work with domain data. |
| **ITU AI/ML in 5G Challenge** ([org](https://github.com/ITU-AI-ML-in-5G-Challenge)) | KDDI 5GC failure detection/RCA, network-cloud equipment anomaly and RCA, digital-twin failure classification. | Mostly core/cloud. Useful later for the CMP and boundary cards. |
| [mingzhao2019/Sleeping-Cell-KPI-Data](https://github.com/mingzhao2019/Sleeping-Cell-KPI-Data) | Small KPI tables for sleeping-cell detection (GPL-3.0). | A real-data spot check of RNX-001's signature. Not checked. |
| [uccmisl/5Gdataset](https://github.com/uccmisl/5Gdataset) (135 stars) | Real UE-side 5G traces from an Irish operator. | UE-level, not cell PM. Low value except for realistic RSRP/SINR/CQI distributions. |

### c) General RCA tooling and benchmarks (non-telecom, mature)

| Repo | Stars | Value for ranRCA |
|---|---|---|
| [phamquiluan/RCAEval](https://github.com/phamquiluan/RCAEval) | 292 | Standard RCA metrics (AC@k, Avg@k) and 15+ baselines behind one interface. Report ranRCA's top-k the same way so it can be compared. |
| [phamquiluan/baro](https://github.com/phamquiluan/baro) | 75 | BARO: multivariate Bayesian online change-point detection + robust scoring of metrics. A strong **non-LLM baseline** for the ablation (decision 9): run it on the case's counter window and map its top metric to the incident via the dictionary. |
| [salesforce/PyRCA](https://github.com/salesforce/PyRCA) | 573 | Bayesian-inference RCA and causal-graph RCA. The BI method can take the cascade map as a prior graph: a second baseline, and a check of whether the cascade map's edges explain the data. |
| [microsoft/OpenRCA](https://github.com/microsoft/OpenRCA) | 468 | RCA-agent baseline: the LLM writes Python over the telemetry instead of reading it. Contrast with ranRCA's fixed tools: worth one ablation row ("code agent") to show what the fixed harness buys on a 32k-context model. |
| [LLM4Ops/Cloud-OpsBench](https://github.com/LLM4Ops/Cloud-OpsBench), [coroot/rca-lab](https://github.com/coroot/rca-lab), [tangpan360/MicroRCA-Agent](https://github.com/tangpan360/MicroRCA-Agent) (272) | | Agentic-RCA evaluation patterns (reproducible fault injection, trajectory scoring). MicroRCA-Agent (CCF AIOps 2025 winner) uses tools for compression and an LLM for judgement, like ranRCA. |
| [Arvo-AI/aurora](https://github.com/Arvo-AI/aurora) (490), [ongridio/ongrid](https://github.com/ongridio/ongrid) (1.3k) | | Product-grade incident agents (LangGraph). UX references for the verdict and report, not for RAN logic. |

### d) Standards, ontologies and platform pieces

| Resource | Value for ranRCA |
|---|---|
| [Orange-OpenSource/noria-ontology](https://github.com/Orange-OpenSource/noria-ontology) (NORIA-O, 52 stars) and IETF draft `draft-tailhardat-nmop-incident-management-noria` | An operator-built vocabulary for resources, events, diagnosis and repair. Map ranRCA's verdict output (root, evidence, grouped symptoms) to it in the M5 interface so the result can be exchanged. |
| RFC 8632 (YANG alarm model), TMF642 (Alarm Management API) | Field names for FM input in `ranrca/adapters/`: an adapter from a TMF642 alarm feed lets ranRCA read real OSS alarms. |
| O-RAN SC xApps: [o-ran-sc/ric-app-ad](https://github.com/o-ran-sc/ric-app-ad), `ric-app/qp`, `ric-app/kpimon-go` | KPIMON collects E2SM-KPM metrics, which use TS 28.552 names, so the counter dictionary applies directly. It is a second integration route besides oCUDU, and the AD xApp is a simple anomaly baseline. |
| [usnistgov/O-RAN-Testbed-Automation](https://github.com/usnistgov/O-RAN-Testbed-Automation) (72) and FALCON ([arXiv 2503.06197](https://arxiv.org/abs/2503.06197)) | FALCON injects compute (stress-ng) and network (tc) faults into a virtualised O-RAN and collects DU and platform telemetry. The same method on the oCUDU testbed would give **real labelled cases** for RNX-018, RNX-021, CMP-002/003/008 and TRN-004/005: the strongest external anchor available for the vRAN cards. |
| [NVIDIA-NeMo/Skills](https://github.com/NVIDIA-NeMo/Skills) NOC recipe (already the SOP source) | NVIDIA and Tech Mahindra fine-tuned Qwen3-32B on synthetic incidents + SOP reasoning traces (about 20 % → 60 % on root-cause resolution). ranRCA's harness traces (board, tests, verdicts) are well-formed SFT data, so a later Nemotron fine-tune is possible from the same pipeline. |

## 3. What to take into ranRCA, by priority

| # | Action | From | Milestone | Effort |
|---|---|---|---|---|
| 1 | Map TeleLogs C1–C8 onto cards; evaluate Nemotron bare vs + cards on the TeleLogs test split | TeleLogs / GSMA | M3 external anchor | Small (gated dataset: request access) |
| 2 | Add two trivial baselines to `eval/run_eval.py`: "earliest critical alarm" and "most upstream deviating layer" | Every Alarm Has a Cause, CellWatch | M3/M4 | Small |
| 3 | Add signature **coverage** (share of a card's expected counters that moved) and **purity** (share of moved counters that the card explains) to the shortlist score and to the evidence-quality metric | CellWatch | M3 | Small |
| 4 | Add BARO (and optionally PyRCA BI with the cascade map as prior) as non-LLM ablation rows; report AC@1/AC@3/Avg@5 as RCAEval does | RCAEval, BARO, PyRCA | M4 | Medium |
| 5 | Stability metric for M4: same incident type across seeds and variants, share of identical verdicts | TelcoAgent-Bench | M4 | Small |
| 6 | Run the detector and RF/congestion cards on TelecomTS (real noise, real jamming) | TelecomTS | M4 | Medium |
| 7 | Test grouping and the cascade map on the Huawei alarm datasets (root device ranking) | alarm-rca, gCastle / PCIC 2021 | M4 | Medium |
| 8 | New cards: IPsec/SecGW tunnel failure, transport QoS/DSCP misconfiguration; widen RAN-013 with "lock never undone" and RAN-004 with jamming wording | Gap list above | M3 knowledge fixes | Small |
| 9 | Fault injection on the oCUDU testbed (stress-ng, tc, PTP/fronthaul impairment) for real labelled vRAN cases | FALCON, NIST automation | M5 | Large |
| 10 | Contrastive card-revision loop: wrong vs right cases → proposed card edit → user review | TN-AutoRCA | M3 open item | Medium |
| 11 | TMF642 / NORIA-O output mapping in `ranrca.api` | RFC 8632, TMF642, NORIA-O | M5 | Small to medium |
| 12 | Later: export harness traces as SFT data for Nemotron | NeMo Skills NOC recipe | after M5 | Large |

## 4. Positioning

The open-source field has no project that combines (1) cell-level PM counters at 3GPP TS 28.552 granularity,
(2) a large explicit taxonomy (92 types) with interpretation cards derived from SOPs, (3) a cascade/confusability map
that drives grouping, (4) a mechanism-based generator with confounders and alarm loss, and (5) a small local LLM inside
fixed phases and gates. The nearest work either uses a handful of fault classes (TeleLogs 8, TelecomTS a few, most
GitHub RAN projects 3-5), works only on alarms (Huawei, TN-AutoRCA, alarm-storm generator), or comes from microservice
AIOps. The literature (SEKA-FT, CTBench, TelecomTS) agrees with ranRCA's main design choice: LLMs alone flag too
much and ground evidence poorly; they work when tools do the detection and the model judges inside a structure.

The weakest part of ranRCA relative to the field is **external validation**: all scores so far come from its own
generator. Items 1, 6, 7 and 9 above address that.

## Sources

- TeleLogs: https://huggingface.co/datasets/netop/TeleLogs, https://arxiv.org/abs/2507.21974
- SEKA-FT: https://arxiv.org/abs/2609.02805
- TN-AutoRCA: https://arxiv.org/abs/2507.18190
- TelecomTS: https://arxiv.org/abs/2510.06063, https://github.com/Ali-maatouk/TelecomTS
- Every Alarm Has a Cause: https://arxiv.org/pdf/2610.30004
- Influence-based root cause alarm discovery: https://arxiv.org/abs/2105.03092
- CTBench: https://arxiv.org/abs/2608.12002; NIKA: https://arxiv.org/abs/2512.16381; TelcoAgent-Bench: https://arxiv.org/abs/2604.06209
- FALCON: https://arxiv.org/abs/2503.06197
- GSMA Open-Telco LLM benchmarks: https://www.gsma.com/get-involved/gsma-foundry/gsma-open-telco-llm-benchmarks/
- ITU AI/ML in 5G Challenge: https://aiforgood.itu.int/about-ai-for-good/aiml-in-5g-challenge
- NVIDIA telco reasoning models: https://developer.nvidia.com/blog/building-telco-reasoning-models-for-autonomous-networks-with-nvidia-nemo
- NORIA-O: https://w3id.org/noria, https://datatracker.ietf.org/doc/html/draft-tailhardat-nmop-incident-management-noria-02
- O-RAN SC RIC apps: https://lf-o-ran-sc.atlassian.net/wiki/spaces/RICA/overview
