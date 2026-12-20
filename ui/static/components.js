// The components of ranRCA: what each does, its code, its rules, and where it sits in the architecture diagram.
const COMPONENTS = [
  {id: 'generator', name: 'Network generator', sub: 'synthetic NR SA network + truth', files: ['generator/ranrca_gen/__main__.py', 'generator/ranrca_gen/scenario.py', 'generator/ranrca_gen/scenario_m3.py', 'generator/ranrca_gen/sim.py', 'generator/ranrca_gen/counters.py', 'generator/ranrca_gen/telemetry.py'],
    what: 'Builds a radio network (sites, cells, DUs, transport chains, hubs), simulates traffic and radio state every 15 minutes, injects incidents through latent mechanisms (interference, power loss, faulty hardware, congestion…) and benign confounders (events, weather, maintenance, collection gaps), and emits what an operator would see: PM counters, FM alarms, a change log, site telemetry. It writes the truth separately. It never reads the knowledge cards, so the cards are tested against physics the generator models on its own.',
    inputs: ['preset (slice, wide, quiet) and seed'], outputs: ['pm_cell / pm_node / fm / changes / telemetry parquet', 'topology', 'truth.json (incident, object, members, start/end)'],
    rules: ['New random draws use their own RNG streams, so an existing network regenerates bit-identically.', 'Truth follows the cascade map: a co-scheduled workload starving a DU is CMP-008 with RNX-018 as its symptom.', 'tools/perturb.py derives robustness variants: alarms dropped or late, change log thinned, PM and telemetry rows lost.']},
  {id: 'store', name: 'Data store & KPIs', sub: 'NetStore, derived KPIs, baselines', files: ['harness/store.py', 'harness/kpi.py', 'harness/features.py'],
    what: 'Loads one network and gives the rest of the harness uniform access: KPI series per cell (computed from raw counters with the dictionary formulas and cached), telemetry per object, alarms and changes in a window, topology helpers (site of an object, neighbours, transport chains). Baselines are the same 15-minute slot on earlier days of the same day type (weekday, weekend, holiday), median and robust spread.',
    inputs: ['a generated network directory (or any data in the same schema)'], outputs: ['kpi(name) → value, median, spread frames', 'alarms_in, changes_in, tel, neighbours'],
    rules: ['Same-day-type baseline needs ≥ 2 days, otherwise any day; holidays are not compared with weekdays.', 'Robust z = (value − median) / spread; |z| > 3.5 counts as changed (Z_ANOM).']},
  {id: 'detector', name: 'Detector', sub: 'where and when something is off', files: ['harness/detect.py'],
    what: 'Scans every cell for KPI deviations, missing PM rows and lasting alarms, turns them into events, and clusters events into cases: one case is one suspected incident with its sites, cells and time window. It says where and when, never what. Area-wide fronts (the same anomaly on ≥ 4 sites of a hub within an hour, e.g. ducting) form their own case so they do not swallow local faults.',
    inputs: ['store, baselines'], outputs: ['cases: cid, t0/t1, sites, cells ranked by anomaly, events'],
    rules: ['An event needs 3 anomalous ROPs, each held for 2 consecutive ROPs; gaps of up to 2 quiet ROPs are bridged.', 'Events join a case when they are on the same or adjacent sites and start within 2 h, or one starts while the other is young and displaces traffic.', 'One cell, KPI only, under 2 h: a transient, no case. One cell, KPI only, 2–4 h: a case at low priority (user decision 2026-12-20). Short MINOR alarms alone: no case.', 'A PM gap needs 2 consecutive missing ROPs of a cell (scattered row loss is not an outage).', 'Focus: an RU alarm names its cell; a site with missing PM or a MAJOR alarm outranks a busy neighbour.']},
  {id: 'caseview', name: 'Case view & summary', sub: 'every data item → state + numbers', files: ['harness/case.py', 'harness/features.py'],
    what: 'For one case, resolves any data item a card can name (KPI, counter, alarm, change, telemetry) into a state (normal, rise, drop, zero, high, low, present, absent, missing, n/a) with its value, baseline and z. Picks up to 4 focus cells (a new site or a new main anomaly each) and writes the anomaly summary: the compact text the LLM reads. Every fact it states is recorded for the grounding gate.',
    inputs: ['case, store, baselines'], outputs: ['state(name, cell)', 'summary text', 'facts (for grounding)'],
    rules: ['Counters count as missing only when ≥ 50 % of PM rows are missing.', '“zero” needs a baseline clearly above zero; small-integer telemetry uses a 0.25 floor.', 'Site items are read on all involved sites; the first abnormal reading wins.']},
  {id: 'knowledge', name: 'Knowledge cards', sub: '92 incident cards, checks, taxonomy', files: ['harness/cards.py', 'knowledge/taxonomy.md', 'knowledge/cascade_map.md'],
    what: 'One card per incident type: front matter with a machine-readable signature (item → expected state), causes (upstream), effects (downstream), look-alikes and scope; the body says how to read the data, how to tell the incident from its look-alikes, probable causes, the cascade and pitfalls. Shortlist and grouping read the front matter; the LLM reads the body.',
    inputs: ['knowledge/cards/incidents/*.md'], outputs: ['all_cards(), taxonomy(), card.compact()'],
    rules: ['Roles: root (a fault that starts a chain), symptom, benign (no fault), process (planned work).', 'Fixes found by the evaluation are recorded with their reason (docs/findings.md).']},
  {id: 'shortlist', name: 'Shortlist', sub: 'signature match over all cards', files: ['harness/shortlist.py'],
    what: 'Scores every card against the case: for each signature item, does the observed state match the expected one? Weighted by kind (telemetry 1.2, alarm 1.0, KPI 1.0, change 0.8) and divided by √(items with data). The top 3 of each focus cell, filled to 8, then the look-alikes and upstream causes of the best three. The LLM never chooses from the bare taxonomy.',
    inputs: ['case view'], outputs: ['shortlist ids (≤ 12)', 'scores with item-by-item matches'],
    rules: ['A card needs at least one agreeing non-normal item to count.', 'rules mode answers with this order alone (no LLM).']},
  {id: 'agent', name: 'LLM decision', sub: 'one deciding call, local Nemotron', files: ['harness/agent.py', 'harness/llm.py'],
    what: 'The deciding call: system prompt with the rules and answer format, user prompt with the shortlist, the compact cards of the top 7 and the anomaly summary. The model ranks 3 to 5 causes, each with probable cause, its own confidence, evidence for and against, what is not certain and the next check, and lists the consequences. It does not have to settle on one: two linked causes may both stay at the top. Modes for the ablation: rules (no LLM), bare (taxonomy + summary), tools (cards, one call), full (tools inside the gates, plus grouping), board (one call per candidate, kept for the record).',
    inputs: ['shortlist, cards, summary'], outputs: ['ranked_roots, grouped_symptoms, summary'],
    rules: ['Local vLLM at RANRCA_LLM_URL, model “nemotron”, reasoning on for the deciding call.', 'Answers must be one JSON object; an unparsable answer is asked again.']},
  {id: 'gates', name: 'Gates', sub: 'taxonomy and grounding checks', files: ['harness/agent.py'],
    what: 'Code checks on the model’s answer. At least 3 causes; every id in the taxonomy; every piece of evidence of the first two roots names a data item that is in the summary and quotes numbers found there. A failed gate sends the answer back with the reasons, up to 3 attempts.',
    inputs: ['answer, summary, facts'], outputs: ['gate_history: problems per attempt'],
    rules: ['Grounding: evidence must name a known data item and at least one of its numbers must appear in the summary.', 'board mode adds: the top root must not fit the board worse than another candidate.']},
  {id: 'grouping', name: 'Grouping', sub: 'cascade members of the root', files: ['harness/grouping.py'],
    what: 'Knowledge-driven, no LLM. For the chosen root: its effects (from the cascade map) whose signature matches on a case site or cell, and for victim-scope roots the co-victim cells where the root’s own signature matches. The model’s own groups are kept for the record and checked by the cascade gate; the answer’s groups come from this tool.',
    inputs: ['root, case view'], outputs: ['grouped_symptoms: incident, where, score'],
    rules: ['Effects only for “symptom”-role incidents and only on the root site and sites it took down.', 'Co-victims need score ≥ 0.9, or a lead-item match with score ≥ 0.3.', 'No effects for benign or process roots.', 'Co-victims are marked strong or light with their reading: the card’s severity_item (RNX-002: guard-period IoT rise ≥ 10 dB is strong), else under 60 % of the root cell’s lead-item rise is light.']},
  {id: 'answer', name: 'Answer', sub: 'probable causes with confidence', files: ['harness/explain.py', 'harness/linking.py', 'ranrca/api.py'],
    what: 'What an operator or the demo gets: the probable causes, each with a confidence band set in code (high, medium, low; unlikely ones are listed as also considered), the data for and against it, the card signature read on the case (fits, conflicts, no data), what is not certain, the next check, and its cascade or look-alike links to the other causes. One assessment line for the case: clear, linked pair (two causes, one can cause the other, the data does not show which came first), open, or benign. A case that continues an open incident is linked to it. Plus the grouped consequences, a summary and the SOP. ranrca.api offers scan, diagnose_case, diagnose_snapshot, sop and card.',
    inputs: ['agent result'], outputs: ['ranked_roots with band, data_fit, links', 'assessment', 'linked_to', 'SOP of the top cause'],
    rules: ['high: rank 1, model confidence ≥ 0.9 and ≥ 0.2 above rank 2, and a top-2 signature match. medium: other rank 1. low: rank 2 with a top-2 signature match or model confidence ≥ 0.9. unlikely: the rest.', 'The model’s own confidence is not used as the band: its 0.7–0.9 answers were right about 1 in 8.', 'Linked case: same first cause (a fault) as a shown cause of an earlier case, shared site (or area for area-wide causes), starting within 24 h of its end.', 'Padded causes (from the shortlist when the model gave fewer than 3) are marked.']},
  {id: 'snapshot', name: 'Live snapshot & oCUDU', sub: 'adapter for the demo', files: ['ranrca/snapshot.py', 'ranrca/adapters/ocudu.py'],
    what: 'SnapshotView offers the same interface as a case view for one live measurement of a cell against a baseline; the oCUDU adapter maps 13 demo counters onto dictionary items and offers a drop-in classify() for the demo’s incident classifier.',
    inputs: ['snapshot dict, baseline dict'], outputs: ['the same answer as a case'], rules: ['Unmeasured items are n/a, never guessed.']},
  {id: 'eval', name: 'Evaluation', sub: 'scores against truth', files: ['eval/run_eval.py', 'eval/run_all.sh', 'tools/build_results.py'],
    what: 'Runs the detector and the agent in each mode on a network, matches cases to truth (sites and time overlap), and scores fault top-1/top-3, benign naming, grouping precision/recall/F1 on (incident, object) pairs, false alarms, duplicate cases, evidence grounding, calls, tokens and time.',
    inputs: ['network, modes'], outputs: ['eval/results/<net>-<time>-<tag>.json and .md', 'docs/results.md, summary.csv'],
    rules: ['A no-truth case whose answer is a real incident on the same sites within 6 h is a duplicate, not a false alarm.', 'Targets: fault top-3 ≥ 85 %, top-1 ≥ 65 %, grouping F1 ≥ 0.8.', 'Also: top-1 or linked pair, truth among shown causes, accuracy per confidence band, linked duplicates right / found.']},
];
const COMP = Object.fromEntries(COMPONENTS.map((c) => [c.id, c]));

// Architecture diagram: data plane (top row), reasoning (middle row), knowledge and evaluation (bottom row).
const ARCH = {
  W: 1240, H: 380, w: 196, h: 54,
  nodes: {
    generator: [20, 40], store: [266, 40], detector: [512, 40], caseview: [758, 40], snapshot: [1004, 40],
    shortlist: [20, 180], agent: [266, 180], gates: [512, 180], grouping: [758, 180], answer: [1004, 180],
    knowledge: [20, 310], eval: [1004, 310],
  },
  wide: {knowledge: 934},
  // [from, to, label, style, route]: route 'h' straight across, 'v' straight down/up, or a list of waypoints
  edges: [
    ['generator', 'store', 'parquet', '', 'h'], ['store', 'detector', 'KPIs, FM', '', 'h'], ['detector', 'caseview', 'case', '', 'h'],
    ['snapshot', 'caseview', 'snapshot', 'data', 'h'],
    ['caseview', 'shortlist', 'item states + summary', '', [[856, 94], [856, 136], [118, 136], [118, 180]]],
    ['shortlist', 'agent', 'ids', '', 'h'], ['agent', 'gates', 'answer', '', 'h'], ['gates', 'grouping', 'root', '', 'h'],
    ['grouping', 'answer', 'groups', '', 'h'],
    ['gates', 'agent', 'problems', 'back', [[560, 234], [560, 262], [414, 262], [414, 234]]],
    ['knowledge', 'shortlist', 'signatures', 'data', 'v'], ['knowledge', 'agent', 'card text', 'data', 'v'],
    ['knowledge', 'grouping', 'effects', 'data', 'v'],
    ['answer', 'eval', 'scored', 'data', 'v'],
    ['generator', 'eval', 'truth', 'data', [[118, 40], [118, 14], [1226, 14], [1226, 337], [1200, 337]]],
  ],
};

function archDiagram(el, on, onClick) {
  el.innerHTML = '';
  const {W, H, nodes, w, h, edges, wide} = ARCH;
  const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'ranRCA architecture: components and data flow'}, el);
  const defs = S('defs', {}, svg);
  const mk = S('marker', {id: 'arr', viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto-start-reverse'}, defs);
  S('path', {d: 'M0,0 L10,5 L0,10 z', fill: 'var(--muted)'}, mk);
  const box = (id) => { const [x, y] = nodes[id]; return {x, y, w: wide[id] || w, h}; };
  edges.forEach(([a, b, label, kind, route]) => {
    const A = box(a), B = box(b);
    let pts;
    if (route === 'h') {
      const yy = A.y + h / 2;
      pts = B.x > A.x ? [[A.x + A.w, yy], [B.x, yy]] : [[A.x, yy], [B.x + B.w, yy]];
    } else if (route === 'v') {
      const xx = (wide[a] ? B.x + B.w / 2 : A.x + A.w / 2);
      pts = B.y > A.y ? [[xx, A.y + h], [xx, B.y]] : [[xx, A.y], [xx, B.y + h]];
    } else pts = route;
    S('path', {d: 'M' + pts.map((p) => p.join(',')).join(' L'), class: 'edge' + (kind === 'data' ? ' data' : ''), 'marker-end': 'url(#arr)'}, svg);
    if (label) {
      let lx, ly, anchor = 'middle';
      if (route === 'h') { lx = (pts[0][0] + pts[1][0]) / 2; ly = pts[0][1] - 6; }
      else if (route === 'v') { lx = pts[0][0] + 6; ly = (pts[0][1] + pts[1][1]) / 2 + 4; anchor = 'start'; }
      else { const k = Math.floor((pts.length - 1) / 2); lx = (pts[k][0] + pts[k + 1][0]) / 2; ly = (pts[k][1] + pts[k + 1][1]) / 2 - 5; }
      const e = S('text', {x: lx, y: ly, class: 'lbl', 'text-anchor': anchor}, svg); e.textContent = label;
    }
  });
  Object.keys(nodes).forEach((id) => {
    const c = COMP[id], B = box(id);
    const g = S('g', {class: 'node' + (id === on ? ' on' : ''), tabindex: 0, role: 'link', 'aria-label': c.name}, svg);
    S('rect', {x: B.x, y: B.y, width: B.w, height: B.h, rx: 8}, g);
    const t = S('text', {x: B.x + 12, y: B.y + 22}, g); t.textContent = c.name; t.setAttribute('font-weight', 600);
    const s = S('text', {x: B.x + 12, y: B.y + 40, class: 'sub'}, g); s.textContent = c.sub;
    g.addEventListener('click', () => onClick(id));
    g.addEventListener('keydown', (e) => { if (e.key === 'Enter') onClick(id); });
  });
}

// Key operations, in order, each pointing at the component that does it.
const OPERATIONS = [
  ['generator', 'Generate a network and its truth', 'python -m generator.ranrca_gen --preset wide --out data/generated/net2'],
  ['detector', 'Scan the whole network for cases', 'ranrca.api.scan(net) · harness/detect.py scan()'],
  ['caseview', 'Frame one case: focus cells, item states, anomaly summary', 'CaseView(store, base, case).summary()'],
  ['shortlist', 'Shortlist candidate incidents by signature match', 'shortlist(view)'],
  ['agent', 'Decide: one LLM call ranks 3 roots with evidence', 'Agent(store, base, "full").run(case)'],
  ['gates', 'Check the answer in code; send it back with reasons if it fails', 'Agent.gates()'],
  ['grouping', 'Group the root’s cascade members', 'grouping.propose(view, root)'],
  ['eval', 'Score every mode against the truth', 'python eval/run_eval.py --net … --modes rules,full'],
];
