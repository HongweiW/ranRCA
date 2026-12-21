// ranRCA verification UI: hash router and pages.
const app = document.getElementById('app');
const netSel = document.getElementById('net');
const MODE_ORDER = ['rules', 'bare', 'tools', 'full', 'board'];
const MODE_NOTE = {rules: 'signature shortlist, no LLM', bare: 'LLM + taxonomy only', tools: 'LLM + shortlisted cards',
  full: 'tools + gates + grouping (the harness)', board: 'one LLM call per candidate (M2 design)'};
const state = {net: localStorage.getItem('ranrca.net') || 'net2', overview: null, cases: {}, filters: {}};

// Offline snapshot (tools/export_ui_snapshot.py): the API answers are embedded in the page as RANRCA_SNAPSHOT and
// read from there instead of the server; live runs are off and only the example cases it holds can be opened.
const SNAP = window.RANRCA_SNAPSHOT || null;
function snapKey(path) {
  const [p, qs] = path.split('?');
  if (!qs) return p;
  return p + '?' + [...new URLSearchParams(qs)].sort((a, b) => (a[0] < b[0] ? -1 : 1)).map(([k, v]) => k + '=' + v).join('&');
}
async function api(path, opts) {
  if (SNAP) {
    const k = snapKey(path);
    if (k in SNAP.data) return SNAP.data[k];
    if (/^net\/[^/]+\/case\/[^/]+$/.test(k)) throw new Error('This case is not in the offline snapshot. Cases marked ● in the case list are; start the UI server (./start_ui.sh) to open every case.');
    throw new Error('Not in the offline snapshot: ' + k);
  }
  const r = await fetch('/api/' + path, opts);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
const h = (html) => { const d = document.createElement('div'); d.innerHTML = html; return d; };
const pct = (x) => (x === null || x === undefined ? '–' : Math.round(100 * x) + ' %');
const siteOf = (o) => { const m = String(o).match(/S\d{2}/); return m ? m[0] : o; };
function rankBadge(r, cat) {
  if (r === 1) return '<span class="rank r1" title="truth ranked first">1</span>';
  if (r) return `<span class="rank r${r}" title="truth ranked ${r}">${r}</span>`;
  if (cat === 'no truth') return '<span class="rank rn" title="no truth instance">·</span>';
  return '<span class="rank rx" title="truth not in top 3">✗</span>';
}
function roleChip(id, names, extra = '') {
  const n = names && names[id];
  return `<a href="#/card/${id}" class="chip ${n ? n.role : ''}" title="${esc(n ? n.name : '')}">${id}${extra}</a>`;
}
function setNav(which) {
  document.querySelectorAll('.top nav a').forEach((a) => a.classList.toggle('on', a.getAttribute('href').startsWith(which)));
}

// ------------------------------------------------------------------------------------------------ boot
async function boot() {
  if (SNAP) {
    document.body.classList.add('snapshot');
    const b = document.createElement('div');
    b.className = 'snapbar';
    b.innerHTML = `Offline snapshot taken ${esc(SNAP.taken)} · ${SNAP.n_cases} example cases (marked ●) · live runs off. For every case and live runs, start the server: <code>./start_ui.sh</code>`;
    document.body.insertBefore(b, document.querySelector('main'));
  }
  state.overview = await api('overview');
  const names = state.overview.nets.map((n) => n.name);
  if (!names.includes(state.net)) state.net = names[0];
  netSel.innerHTML = state.overview.nets.map((n) => `<option value="${n.name}">${n.name} · ${n.types.length} fault types · ${n.faults} faults</option>`).join('');
  netSel.value = state.net;
  netSel.onchange = () => {
    state.net = netSel.value;
    localStorage.setItem('ranrca.net', state.net);
    if (location.hash.startsWith('#/case/')) location.hash = '#/'; else render();
  };
  window.addEventListener('hashchange', render);
  render();
}

async function render() {
  hideTip();
  const parts = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  try {
    if (!parts.length) { setNav('#/'); await overviewPage(); }
    else if (parts[0] === 'case') { setNav('#/'); await casePage(parts[1], parts[2], parts[3]); }
    else if (parts[0] === 'component') { setNav(parts[1] === 'eval' ? '#/component/eval' : '#/component/detector'); await componentPage(parts[1]); }
    else if (parts[0] === 'cards') { setNav('#/cards'); await cardsPage(); }
    else if (parts[0] === 'card') { setNav('#/cards'); await cardPage(parts[1]); }
    else app.innerHTML = '<p>Unknown page.</p>';
    window.scrollTo(0, 0);
  } catch (e) {
    app.innerHTML = `<div class="card"><h2 class="bad">Could not load this page</h2><pre>${esc(e.message)}</pre></div>`;
  }
}

async function casesOf(n, force) {
  if (force || !state.cases[n]) state.cases[n] = await api(`net/${n}/cases`);
  return state.cases[n];
}

// ------------------------------------------------------------------------------------------------ overview
async function overviewPage() {
  const ov = state.overview, n = state.net;
  const net = ov.nets.find((x) => x.name === n);
  app.innerHTML = `
    <h1>ranRCA: root-cause analysis for a 5G radio network</h1>
    <p class="lede">A local 30B LLM inside a code harness diagnoses incidents in a synthetic NR SA network whose
    truth is known. This page lets you check every answer against that truth, follow each case through the pipeline,
    and read the code behind each step. Network <b>${n}</b>: ${net.sites} sites, ${net.days} days from
    ${net.start.slice(0, 10)}, ${net.truth} truth instances (${net.faults} faults of ${net.types.length} types),
    ${ov.cards} incident cards.</p>
    <section class="card arch"><h2>Architecture</h2>
      <p class="muted small">Solid arrows: the pipeline of one case, top row then middle row. Dashed: knowledge, truth and alternative inputs. Click a box for its page.</p>
      <div id="arch"></div></section>
    <div class="grid2">
      <section class="card"><h2>Key operations</h2><ol class="ops" id="ops"></ol></section>
      <section class="card"><h2>Scores on ${n}</h2><div id="scores"><p class="muted">Loading…</p></div></section>
    </div>
    <section class="card"><h2>Cases</h2>
      <p class="muted small">Every case the detector opened. Rank = where the true incident sits in each mode's three ranked roots
      (✗ not in the top 3, · no truth instance). Click a case to verify it.</p>
      <div class="filters" id="filters"></div>
      <div id="timeline" class="chart"></div>
      <div class="wrap" id="caselist"><p class="muted">Loading…</p></div>
      <div id="missed"></div>
    </section>`;
  archDiagram(document.getElementById('arch'), null, (id) => { location.hash = '#/component/' + id; });
  document.getElementById('ops').innerHTML = OPERATIONS.map(([id, t, code]) =>
    `<li><a href="#/component/${id}"><b>${esc(t)}</b></a><br><code class="muted">${esc(code)}</code></li>`).join('');
  const C = await casesOf(n);
  scoresBlock(document.getElementById('scores'), C);
  caseExplorer(C);
}

function scoresBlock(el, C) {
  const modes = MODE_ORDER.filter((m) => C.scores[m]);
  if (!modes.length) { el.innerHTML = '<p class="muted">No saved evaluation run for this network.</p>'; return; }
  el.innerHTML = `<div class="wrap"><table><thead><tr><th>mode</th><th class="num">fault top-1</th><th class="num">fault top-3</th>
    <th class="num">detected</th><th class="num">benign top-1</th><th class="num">grouping F1</th><th class="num">false alarms</th>
    <th class="num">dup.</th><th class="num">top-1 or pair</th><th class="num">truth shown</th><th class="num">tokens / case</th></tr></thead><tbody>
    ${modes.map((m) => { const s = C.scores[m]; return `<tr title="${MODE_NOTE[m]} · run ${esc(C.runs[m])}"><td><b>${m}</b></td>
      <td class="num">${pct(s.fault_top1)}</td><td class="num">${pct(s.fault_top3)}</td><td class="num">${s.detected_faults}/${s.n_fault_truth}</td>
      <td class="num">${pct(s.benign_top1)}</td><td class="num">${s.grouping.f1}</td><td class="num">${s.false_alarm_called_fault}/${s.false_alarm_cases}</td>
      <td class="num">${s.duplicate_cases ?? '–'}</td><td class="num">${pct(s.fault_top1_or_pair)}</td>
      <td class="num">${pct(s.fault_shown)}${s.shown_per_case != null ? ` <span class="muted small">(${s.shown_per_case}/case)</span>` : ''}</td>
      <td class="num">${(s.tokens_per_case || 0).toLocaleString()}</td></tr>`; }).join('')}</tbody></table></div>
    ${modes.some((m) => C.scores[m].calibration) ? `<h3>Confidence bands: how often a cause in each band is right</h3><div class="wrap"><table><thead><tr><th>mode</th>
      ${BANDS.map((b) => `<th class="num">${bandChip(b)} <span class="muted small">${BAND_CLAIM[b]}</span></th>`).join('')}<th class="num">linked duplicates</th></tr></thead><tbody>
      ${modes.filter((m) => C.scores[m].calibration).map((m) => { const s = C.scores[m]; const L = s.links || {}; return `<tr><td><b>${m}</b></td>
        ${BANDS.map((b) => { const v = s.calibration[b] || {}; return `<td class="num">${v.of ? `${v.right}/${v.of} <span class="muted small">(${pct(v.rate)})</span>` : '–'}</td>`; }).join('')}
        <td class="num">${L.linked != null ? `${L.right}/${L.linked} right · ${L.duplicates_linked}/${L.duplicates} found` : '–'}</td></tr>`; }).join('')}</tbody></table></div>
      <p class="muted small">Each listed cause of a case with truth counts once in its band; right = it is one of the case's truth incidents. The claim next to each band is what the band promises.</p>` : ''}
    <ul class="small muted">${modes.map((m) => `<li><b>${m}</b>: ${MODE_NOTE[m]}</li>`).join('')}</ul>
    <p class="muted small">Targets: fault top-3 ≥ 85 %, top-1 ≥ 65 %, grouping F1 ≥ 0.8.</p>`;
}

function caseExplorer(C) {
  const f = Object.assign({type: '', cat: '', outcome: '', mode: C.modes.includes('full') ? 'full' : C.modes[0] || 'rules'}, state.filters[C.net] || {});
  state.filters[C.net] = f;
  const fe = document.getElementById('filters');
  fe.innerHTML = `
    <label>Fault type <select data-k="type"><option value="">all</option>${C.types.map((t) => `<option value="${t.id}">${t.id} ${esc(t.name)}</option>`).join('')}</select></label>
    <label>Truth <select data-k="cat"><option value="">all</option><option>fault</option><option>benign</option><option>no truth</option></select></label>
    <label>Outcome in <select data-k="mode">${MODE_ORDER.filter((m) => C.modes.includes(m) || m === 'rules').map((m) => `<option>${m}</option>`).join('')}</select></label>
    <label><select data-k="outcome"><option value="">any</option><option value="1">truth ranked 1</option><option value="23">ranked 2–3</option>
      <option value="x">not in top 3</option><option value="fa">no truth, called a fault</option></select></label>
    <span class="muted small" id="count"></span>`;
  fe.querySelectorAll('select').forEach((s) => { s.value = f[s.dataset.k]; s.onchange = () => { f[s.dataset.k] = s.value; draw(); }; });
  const modes = MODE_ORDER.filter((m) => C.modes.includes(m) || C.cases.some((c) => c.modes[m]));
  function keep(c) {
    if (f.type && !c.truth.some((t) => t.incident === f.type)) return false;
    if (f.cat && c.category !== f.cat) return false;
    const r = c.modes[f.mode];
    if (f.outcome === '1') return r && r.rank === 1;
    if (f.outcome === '23') return r && (r.rank === 2 || r.rank === 3);
    if (f.outcome === 'x') return r && !r.rank && c.category !== 'no truth';
    if (f.outcome === 'fa') return r && c.category === 'no truth' && r.top[0] && !/^(RNX-02[5-9]|RNX-03|SVC-004)/.test(r.top[0]);
    return true;
  }
  function draw() {
    const rows = C.cases.filter(keep);
    document.getElementById('count').textContent = `${rows.length} of ${C.cases.length} cases`;
    caseTimeline(document.getElementById('timeline'), state.overview.nets.find((x) => x.name === C.net).start, state.overview.nets.find((x) => x.name === C.net).days,
      rows.map((c) => ({cid: c.cid, t0: c.t0, category: c.category, rank: (c.modes[f.mode] || {}).rank,
        label: (c.truth.map((t) => t.incident + ' ' + t.name).join(', ') || 'no truth') + ` · ${f.mode}: ${((c.modes[f.mode] || {}).top || []).join(', ')}`})),
      (r) => { location.hash = `#/case/${C.net}/${r.cid}`; });
    document.getElementById('caselist').innerHTML = `<table><thead><tr><th>case</th><th>onset</th><th>duration</th><th>sites</th><th>trigger</th><th>truth</th>
      ${modes.map((m) => `<th title="${MODE_NOTE[m]}">${m}</th>`).join('')}<th>${f.mode} top 3</th></tr></thead><tbody>
      ${rows.map((c) => { const dur = (parseTs(c.t1) - parseTs(c.t0)) / 36e5; const mm = c.modes[f.mode] || {}; const off = SNAP && !SNAP.cases.includes(C.net + '/' + c.cid); return `<tr class="click${off ? ' off' : ''}" data-cid="${c.cid}" ${off ? 'title="not in this offline snapshot"' : ''}><td>${SNAP && !off ? '<span class="snapdot" title="in this offline snapshot">●</span> ' : ''}<b>${c.cid}</b>
        ${c.priority === 'low' ? `<span class="chip" title="${esc(c.priority_reason)}">low priority</span>` : ''}${mm.linked_to ? `<span class="chip" title="probably the same incident">↪ ${mm.linked_to}</span>` : ''}</td>
        <td>${c.t0.slice(5, 16)}</td><td class="num">${dur.toFixed(1)} h</td><td>${c.sites.slice(0, 4).join(' ')}${c.sites.length > 4 ? ' …' : ''}</td>
        <td class="small muted">${c.kinds.join(', ')}</td>
        <td>${c.truth.map((t) => `<span class="chip ${t.role}" title="${esc(t.name)}">${t.incident}</span>`).join('') || '<span class="muted small">none</span>'}</td>
        ${modes.map((m) => `<td>${c.modes[m] ? rankBadge(c.modes[m].rank, c.category) + (c.modes[m].live ? ' <span class="small muted">live</span>' : '') : ''}</td>`).join('')}
        <td class="small">${(mm.top || []).join(', ')} ${mm.band ? bandChip(mm.band) : ''}</td></tr>`; }).join('')}</tbody></table>`;
    document.querySelectorAll('#caselist tr.click').forEach((tr) => { tr.onclick = () => { location.hash = `#/case/${C.net}/${tr.dataset.cid}`; }; });
  }
  draw();
  if (C.missed.length) document.getElementById('missed').innerHTML = `<h3>Faults the detector missed (${C.missed.length})</h3>
    <p class="small">${C.missed.map((m) => `<span class="chip root">${m.incident}</span> ${esc(m.object)} ${esc(m.start.slice(5, 16))}`).join(' · ')}</p>`;
}

// ------------------------------------------------------------------------------------------------ case page
async function casePage(n, cid, tab = 'answer') {
  if (n !== state.net) { state.net = n; netSel.value = n; }
  app.innerHTML = '<p class="muted">Loading case…</p>';
  const D = await api(`net/${n}/case/${cid}`);
  const C = await casesOf(n);
  const idx = C.cases.findIndex((c) => c.cid === cid);
  const prev = C.cases[idx - 1], next = C.cases[idx + 1];
  const modes = MODE_ORDER.filter((m) => D.results[m]);
  const prim = D.truth.filter((t) => ['root', 'benign', 'process'].includes(t.role));
  const c = D.case;
  const pick = state.caseMode && D.results[state.caseMode] ? state.caseMode : (D.results.full ? 'full' : modes[modes.length - 1]);
  state.caseMode = pick;
  app.innerHTML = `
    <p class="small"><a href="#/">← all cases</a> ${prev ? `· <a href="#/case/${n}/${prev.cid}/${tab}">‹ ${prev.cid}</a>` : ''} ${next ? `· <a href="#/case/${n}/${next.cid}/${tab}">${next.cid} ›</a>` : ''}</p>
    <h1>Case ${cid} <span class="muted small">${n}</span>
      ${c.priority === 'low' ? `<span class="chip" title="${esc(c.priority_reason || '')}">low priority</span>` : ''}</h1>
    ${c.priority === 'low' ? `<p class="small muted">Low priority: ${esc(c.priority_reason || '')}</p>` : ''}
    <div class="grid2">
      <div class="card"><dl class="kv">
        <dt>Window</dt><dd>${c.t0} → ${c.t1} (${((parseTs(c.t1) - parseTs(c.t0)) / 36e5).toFixed(1)} h)</dd>
        <dt>Sites</dt><dd>${D.sites.join(', ')}</dd>
        <dt>Focus cells</dt><dd>${D.focus.join(', ')} <span class="muted small">(most anomalous first, then a new site or anomaly)</span></dd>
        <dt>Detector events</dt><dd>${c.events.length}: ${c.events.slice(0, 6).map((e) => `${e.kind} on ${e.obj}`).join('; ')}${c.events.length > 6 ? ' …' : ''}</dd>
        <dt>Truth</dt><dd>${D.truth.length ? D.truth.map((t) => `${roleChip(t.incident, D.names)} ${esc(D.names[t.incident]?.name || '')} on <b>${t.object_id}</b>
          <span class="muted small">${t.role}, ${t.start.slice(5, 16)} → ${t.end.slice(5, 16)}${t.members.length ? `, ${t.members.length} cascade members` : ''}</span>`).join('<br>') : '<span class="muted">no truth instance (a false alarm or a duplicate if a fault is named)</span>'}</dd>
      </dl></div>
      <div class="card"><h2>Verdict by mode</h2><table><thead><tr><th>mode</th><th>rank of truth</th><th>top 3</th><th>source</th></tr></thead><tbody>
        ${modes.map((m) => { const r = D.results[m]; const roots = r.answer.ranked_roots.map((x) => x.incident);
          const rk = Math.min(...prim.map((t) => roots.slice(0, 3).indexOf(t.incident) + 1).filter((x) => x > 0), 99);
          return `<tr><td><b>${m}</b></td><td>${rankBadge(rk < 99 ? rk : null, prim.length ? 'fault' : 'no truth')}</td>
          <td>${roots.slice(0, 3).map((i) => roleChip(i, D.names)).join('')}</td><td class="small muted">${esc(r.source)}</td></tr>`; }).join('')}
      </tbody></table>
      <div class="mt small" id="runbar" ${SNAP ? 'hidden' : ''}>Run the agent now on this case:
        ${['rules', 'tools', 'full', 'bare'].map((m) => `<button data-run="${m}" ${m === 'full' ? 'class="primary"' : ''}>${m}</button>`).join(' ')}
        <div class="muted">rules takes seconds; LLM modes take 2–6 min on the local GPU. A live run records the full message flow.</div></div>
      </div>
    </div>
    <div class="filters"><label>Show mode <select id="cmode">${modes.map((m) => `<option>${m}</option>`).join('')}</select></label>
      <span class="muted small" id="cmode-note"></span></div>
    <div class="tabs" id="tabs">${[['answer', 'Ranked answer'], ['kpis', 'KPIs & events'], ['shortlist', 'Shortlist'], ['sequence', 'Reasoning sequence'],
      ['prompts', 'Summary & messages'], ['grouping', 'Grouping'], ['raw', 'Raw JSON']].map(([k, t]) => `<button data-tab="${k}" class="${k === tab ? 'on' : ''}">${t}</button>`).join('')}</div>
    <div id="tab"></div>`;
  const ms = document.getElementById('cmode');
  ms.value = pick;
  const show = () => {
    const m = ms.value; state.caseMode = m;
    document.getElementById('cmode-note').textContent = MODE_NOTE[m] + ' · ' + D.results[m].source;
    const t = document.querySelector('#tabs .on').dataset.tab;
    history.replaceState(null, '', `#/case/${n}/${cid}/${t}`);
    TABS[t](document.getElementById('tab'), D, m, prim);
  };
  ms.onchange = show;
  document.querySelectorAll('#tabs button').forEach((b) => { b.onclick = () => {
    document.querySelectorAll('#tabs button').forEach((x) => x.classList.toggle('on', x === b)); show(); }; });
  document.querySelectorAll('#runbar button').forEach((b) => { b.onclick = async () => {
    document.querySelectorAll('#runbar button').forEach((x) => { x.disabled = true; });
    b.classList.add('spin');
    try {
      await api(`net/${n}/case/${cid}/run?mode=${b.dataset.run}`, {method: 'POST'});
      state.caseMode = b.dataset.run;
      await casesOf(n, true);
      casePage(n, cid, document.querySelector('#tabs .on').dataset.tab);
    } catch (e) { alert('Run failed: ' + e.message); document.querySelectorAll('#runbar button').forEach((x) => { x.disabled = false; }); b.classList.remove('spin'); }
  }; });
  if (modes.length) show(); else document.getElementById('tab').innerHTML = '<p class="muted">No result for this case yet: run a mode above.</p>';
}

const BANDS = ['high', 'medium', 'low', 'unlikely'];
const BAND_CLAIM = {high: 'more than 9 in 10', medium: 'about 4 in 5', low: 'about 1 in 5', unlikely: 'under 1 in 20'};
function bandChip(b) { return `<span class="chip band-${b}" title="${BAND_CLAIM[b] || ''} right in tests">${b}</span>`; }

function grounded(ev, summary) {
  const nums = (String(ev).match(/-?\d+(?:\.\d+)?/g) || []).filter((x) => x.replace('-', '').length > 1);
  if (!nums.length) return true;
  return nums.some((x) => summary.includes(x));
}

const TABS = {
  answer(el, D, m, prim) {
    const r = D.results[m], a = r.answer, truthIds = prim.map((t) => t.incident);
    const ranked = a.ranked_roots.length && a.ranked_roots[0].band !== undefined;
    const shown = ranked ? a.ranked_roots.filter((x) => x.band !== 'unlikely') : a.ranked_roots;
    const rest = ranked ? a.ranked_roots.filter((x) => x.band === 'unlikely') : [];
    const cause = (x, k) => `<div class="rroot"><div class="hd"><span class="rank ${truthIds.includes(x.incident) ? 'r1' : 'rn'}">${k + 1}</span>
        ${roleChip(x.incident, D.names)} <b>${esc(D.names[x.incident]?.name || '')}</b> ${x.band ? bandChip(x.band) : ''}
        ${x.object ? `<span class="muted small">on ${esc(x.object)}</span>` : ''} ${x.padded ? '<span class="chip">padded from shortlist</span>' : ''}
        ${truthIds.includes(x.incident) ? '<span class="ok small">✓ matches truth</span>' : ''}</div>
        ${x.band_reason ? `<div class="small muted">band: ${esc(x.band_reason)}${x.confidence != null ? ` · model's own confidence ${x.confidence}` : ''}</div>`
          : x.confidence != null ? `<div class="small muted">confidence <span class="conf" style="width:${Math.round(80 * x.confidence)}px"></span> ${x.confidence}</div>` : ''}
        ${x.probable_cause ? `<div class="small">probable cause: ${esc(x.probable_cause)}</div>` : ''}
        ${(x.evidence || []).length ? `<div class="small mt"><b>Why</b></div><ul class="ev">${x.evidence.map((e) => `<li class="${grounded(e, r.summary || '') ? '' : 'ungrounded'}">${esc(e)}</li>`).join('')}</ul>` : ''}
        ${(x.against || []).filter((e) => String(e).trim()).length ? `<div class="small"><b>Against</b></div><ul class="ev">${x.against.filter((e) => String(e).trim()).map((e) => `<li>${esc(e)}</li>`).join('')}</ul>` : ''}
        ${x.uncertain ? `<div class="small"><b>Not certain:</b> ${esc(x.uncertain)}</div>` : ''}
        ${x.next_check ? `<div class="small"><b>Next check:</b> ${esc(x.next_check)}</div>` : ''}
        ${x.data_fit ? `<details class="small"><summary>Card signature on the data: ${x.data_fit.fits.length} fit, ${x.data_fit.conflicts.length} conflict, ${x.data_fit.no_data.length} no data</summary>
          ${x.data_fit.fits.map((t) => `<div class="ok">✓ ${esc(t)}</div>`).join('')}${x.data_fit.conflicts.map((t) => `<div class="bad">✗ ${esc(t)}</div>`).join('')}
          ${x.data_fit.no_data.length ? `<div class="muted">no data: ${esc(x.data_fit.no_data.join(', '))}</div>` : ''}</details>` : ''}
        ${(x.links || []).length ? `<div class="small">${x.links.map((l) => `${esc(l.relation)} ${roleChip(l.incident, D.names)}${l.tell_apart ? ` <span class="muted">· tell apart: ${esc(l.tell_apart)}</span>` : ''}`).join('<br>')}</div>` : ''}
      </div>`;
    const as = a.assessment;
    el.innerHTML = `${as || a.linked_to ? `<div class="card assess ${as ? 'k-' + as.kind.replace(' ', '-') : ''}">
        ${as ? `<b>${esc(as.kind)}</b> · ${esc(as.text)}` : ''}
        ${a.linked_to ? `<div class="small mt">↪ Probably the same incident as <a href="#/case/${D.net}/${a.linked_to.case}">${a.linked_to.case}</a>: ${esc(a.linked_to.reason)}</div>` : ''}</div>` : ''}
      <div class="grid2"><div class="card"><h2>${ranked ? 'Probable causes' : 'Ranked roots'} · ${m}</h2>
      ${shown.map(cause).join('')}
      ${rest.length ? `<details class="mt"><summary class="small">Also considered, unlikely (${rest.length})</summary>${rest.map((x) => cause(x, a.ranked_roots.indexOf(x))).join('')}</details>` : ''}
      <p class="small muted">Evidence in red quotes numbers that are not in the anomaly summary.${ranked ? ' Bands are set in code from rank, the model\'s lead and the signature match (harness/explain.py), not by the model.' : ''}</p></div>
      <div><div class="card"><h2>Model summary</h2><p>${esc(a.summary || '')}</p>
        <dl class="kv small"><dt>LLM calls</dt><dd>${r.usage?.calls ?? 0}</dd><dt>tokens</dt><dd>${((r.usage?.prompt_tokens || 0) + (r.usage?.completion_tokens || 0)).toLocaleString()}</dd>
        <dt>seconds</dt><dd>${r.seconds}</dd><dt>gate attempts</dt><dd>${a.attempts ?? '–'}</dd></dl></div>
        ${(a.gate_history || []).length ? `<div class="card"><h2>Gate attempts</h2>${a.gate_history.map((g) => `<p><b>attempt ${g.attempt}</b> top ${g.top.join(', ')}:
          ${g.problems.length ? `<ul class="ev">${g.problems.map((p) => `<li class="bad">${esc(p)}</li>`).join('')}</ul>` : '<span class="ok">passed</span>'}</p>`).join('')}</div>`
          : (a.gate_problems || []).length ? `<div class="card"><h2>Gate problems left</h2><ul class="ev">${a.gate_problems.map((p) => `<li class="bad">${esc(p)}</li>`).join('')}</ul></div>` : ''}
        <div class="card"><h2>Truth</h2>${prim.length ? prim.map((t) => `<p>${roleChip(t.incident, D.names)} ${esc(D.names[t.incident]?.name || '')} on <b>${t.object_id}</b>
          <span class="small muted">${t.role}</span>${Object.keys(t.notes || {}).length ? `<br><span class="small muted">${esc(JSON.stringify(t.notes))}</span>` : ''}</p>`).join('') : '<p class="muted">none</p>'}</div>
      </div></div>`;
  },

  kpis(el, D) {
    el.innerHTML = `<p class="muted small">Black: the value. Blue band: baseline median ± ${Z_ANOM}·spread (same slot, same day type, up to 21 days); dashed: the median.
      Orange dots: outside the band. Shaded: the case window. Items come from what the detector fired on and the signatures of the truth and the top answers.</p>
      <div class="minis" id="minis">${D.chart_items.map((it, k) => `<div class="mini"><div class="t">${esc(it.name)} <span class="muted">· ${esc(it.obj)}</span></div>
        <div class="w">${esc(it.why)}</div><div class="chart" id="mc${k}"><p class="muted small">Loading…</p></div></div>`).join('')}</div>
      <div class="grid2 mt"><div class="card"><h2>Alarms (6 h around the case)</h2>${D.alarms.length ? `<table><thead><tr><th>alarm</th><th>severity</th><th>object</th><th>raised</th><th>cleared</th></tr></thead><tbody>
        ${D.alarms.map((a) => `<tr><td>${esc(a.alarm)}</td><td>${esc(a.severity)}</td><td>${esc(a.object_id)}</td><td>${esc(String(a.raised).slice(5, 16))}</td><td>${a.cleared ? esc(String(a.cleared).slice(5, 16)) : 'active'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">none</p>'}</div>
      <div class="card"><h2>Changes (48 h before to end)</h2>${D.changes.length ? `<table><thead><tr><th>time</th><th>change</th><th>object</th><th>detail</th></tr></thead><tbody>
        ${D.changes.map((a) => `<tr><td>${esc(String(a.ts).slice(5, 16))}</td><td>${esc(a.change_type)}</td><td>${esc(a.object_id)}</td><td class="small">${esc(a.detail)}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">none</p>'}</div></div>`;
    D.chart_items.forEach(async (it, k) => {
      const q = new URLSearchParams({obj: it.obj, name: it.name, kind: it.kind, t0: D.window.t0, t1: D.window.t1});
      try { seriesChart(document.getElementById('mc' + k), await api(`net/${D.net}/series?${q}`), {t0: D.case.t0, t1: D.case.t1}); }
      catch (e) { document.getElementById('mc' + k).innerHTML = `<p class="bad small">${esc(e.message)}</p>`; }
    });
  },

  shortlist(el, D, m) {
    const r = D.results[m];
    const det = r.signature_detail || Object.values(D.results).map((x) => x.signature_detail).find(Boolean);
    const truthIds = D.truth.map((t) => t.incident);
    el.innerHTML = `<div class="card"><h2>Shortlist sent to the model</h2>
      <p>${(r.shortlist || []).map((i, k) => roleChip(i, D.names, k < 7 ? '' : ' (no card text)')).join(' ')}</p>
      <p class="small muted">Top 3 per focus cell, filled to 8 by score, then look-alikes and upstream causes of the best 3. The model reads the card text of the first 7.</p></div>
      <div class="card"><h2>Signature scores</h2>
      ${det ? `<p class="small muted">Per card: each signature item's expected state against the state observed on the best focus cell. Score = weighted matches / √(items with data). Click a row for its items.</p>
        <table><thead><tr><th>card</th><th class="num">score</th><th>best cell</th><th class="num">agreeing items</th><th></th></tr></thead><tbody>
        ${det.map((x, k) => `<tr class="click" data-k="${k}"><td>${roleChip(x.id, D.names)} ${esc(D.names[x.id]?.name || '')} ${truthIds.includes(x.id) ? '<span class="ok small">truth</span>' : ''}</td>
          <td class="num">${x.score}</td><td>${esc(x.cell)}</td><td class="num">${x.positives}</td><td class="small muted">${x.items.length} items ▸</td></tr>
          <tr hidden data-d="${k}"><td colspan="5"><table><thead><tr><th>item</th><th>expected</th><th>observed</th><th class="num">match</th></tr></thead><tbody>
          ${x.items.map((i) => `<tr><td>${esc(i.name)}</td><td>${esc(i.expect)}</td><td class="obs-${esc(i.observed)}">${esc(i.observed)}</td>
            <td class="num ${i.match > 0.5 ? 'm1' : i.match < 0 ? 'm0' : ''}">${i.match}</td></tr>`).join('')}</tbody></table></td></tr>`).join('')}</tbody></table>`
        : `<table><thead><tr><th>card</th><th class="num">score</th></tr></thead><tbody>${(r.signature_scores || []).map((x) => `<tr><td>${roleChip(x.id, D.names)} ${esc(D.names[x.id]?.name || '')}</td><td class="num">${x.score}</td></tr>`).join('')}</tbody></table>
          <p class="small muted">This saved run has scores only. Run <b>rules</b> live above (seconds) to see the item-by-item matches.</p>`}</div>`;
    el.querySelectorAll('tr.click').forEach((tr) => { tr.onclick = () => { const d = el.querySelector(`tr[data-d="${tr.dataset.k}"]`); d.hidden = !d.hidden; }; });
  },

  sequence(el, D, m) {
    const r = D.results[m], a = r.answer, c = D.case;
    const lanes = ['Detector', 'Case view', 'Shortlist', 'Harness', 'LLM', 'Gates', 'Grouping'];
    const steps = Object.fromEntries((r.trace || []).map((s) => [s.step, s]));
    const msgs = [];
    const add = (from, to, label, detail, kind = '') => msgs.push({from, to, label, detail, kind});
    add('Detector', 'Case view', `case ${c.cid}: ${c.events.length} events, ${c.sites.length} sites`,
      () => `<h3>Detector events</h3><table><thead><tr><th>kind</th><th>object</th><th>from</th><th>to</th><th>items</th></tr></thead><tbody>${c.events.map((e) =>
        `<tr><td>${e.kind}</td><td>${esc(e.obj)}</td><td>${e.t0.slice(5, 16)}</td><td>${e.t1.slice(5, 16)}</td><td class="small">${esc(JSON.stringify(e.items))}</td></tr>`).join('')}</tbody></table>`);
    add('Case view', 'Shortlist', `focus ${D.focus.join(', ')}`, () => `<p>Focus cells (state of every item is read on these): ${D.focus.join(', ')}.</p>`);
    add('Shortlist', 'Harness', `${(r.shortlist || []).length} candidates${steps.shortlist ? ` · ${steps.shortlist.ms} ms` : ''}`,
      () => `<p>${(r.shortlist || []).map((i) => roleChip(i, D.names)).join(' ')}</p><p class="small muted">See the Shortlist tab for the scores.</p>`);
    add('Case view', 'Harness', `anomaly summary, ${(r.summary || '').length.toLocaleString()} chars`, () => `<pre>${esc(r.summary || '')}</pre>`);
    const calls = r.llm_calls || [];
    if (m === 'rules') {
      add('Harness', 'Gates', 'shortlist order is the answer (no LLM)', () => '<p>rules mode: the first three shortlist ids are the ranked roots.</p>');
    } else if (calls.length) {
      const hist = a.gate_history || [];
      let gi = 0, bad = 0;
      calls.forEach((call, k) => {
        add('Harness', 'LLM', `call ${k + 1}: ${call.prompt_tokens.toLocaleString()} prompt tokens${call.think === false ? ', reasoning off' : ''}`, () => msgHtml(call), k ? 'back' : '');
        // llm.chat asks again (up to 2 more times) inside one attempt when the reply is not one JSON object;
        // the gates run once per attempt, after its last call
        bad = call.parsed ? 0 : bad + 1;
        const endOfAttempt = call.parsed || bad === 3 || k === calls.length - 1;
        if (!call.parsed) add('LLM', 'Harness', `${call.overrun ? 'reasoning ran out of room, no answer' : 'reply not valid JSON'} (${call.completion_tokens.toLocaleString()} tokens)${endOfAttempt ? '' : ' → ask again'}`, () => `<pre>${esc(call.reply)}</pre>`, 'fail');
        else add('LLM', 'Gates', `reply: ${call.completion_tokens.toLocaleString()} tokens, ${call.seconds} s`, () => `<pre>${esc(call.reply)}</pre>`);
        if (!endOfAttempt) return;
        bad = 0;
        const g = hist[gi++];
        if (g && g.problems.length) add('Gates', 'LLM', `${g.problems.length} problem${g.problems.length > 1 ? 's' : ''} → answer again`, () => `<ul>${g.problems.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>`, 'fail');
        else if (g) add('Gates', 'Harness', 'all gates passed', () => '<p class="ok">All gates passed.</p>');
      });
    } else {
      add('Harness', 'LLM', 'shortlist + cards + summary', () => `<p class="muted">This saved run did not record the messages. Run the mode live above to capture them. The summary the model read:</p><pre>${esc(r.summary || '')}</pre>`);
      add('LLM', 'Gates', `answer (${r.usage?.calls ?? '?'} calls, ${((r.usage?.prompt_tokens || 0) + (r.usage?.completion_tokens || 0)).toLocaleString()} tokens)`,
        () => `<pre>${esc(JSON.stringify({ranked_roots: a.ranked_roots, summary: a.summary}, null, 1))}</pre>`);
      if ((a.gate_problems || []).length) add('Gates', 'LLM', `${a.gate_problems.length} problems left after ${a.attempts} attempts`, () => `<ul>${a.gate_problems.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>`, 'fail');
      else if (a.attempts) add('Gates', 'Harness', `passed after ${a.attempts} attempt(s)`, () => '<p class="ok">All gates passed.</p>');
    }
    add('Harness', 'Grouping', `root ${a.ranked_roots[0]?.incident}`, () => `<p>The grouping tool looks for ${a.ranked_roots[0]?.incident}'s cascade members.</p>`);
    add('Grouping', 'Harness', `${a.grouped_symptoms.length} groups${a.groups_dropped_by_gate?.length ? `, ${a.groups_dropped_by_gate.length} model groups dropped` : ''}`,
      () => `<p>See the Grouping tab.</p>`);
    const W = Math.max(700, el.clientWidth || 1000), lw = W / lanes.length, rowH = 34, H = 50 + msgs.length * rowH;
    el.innerHTML = `<div class="card seq"><h2>Reasoning sequence · ${m}</h2>
      <p class="small muted">Each arrow is one hand-over in the pipeline, in order. Click an arrow to see what was passed.
      ${r.trace ? 'Timings from the recorded trace.' : 'Reconstructed from the saved result.'}</p><div id="seqsvg"></div></div>
      <div class="card" id="seqdetail"><p class="muted">Click an arrow.</p></div>`;
    const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Sequence of hand-overs between components'}, document.getElementById('seqsvg'));
    const defs = S('defs', {}, svg);
    const mk = S('marker', {id: 'sarr', viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto-start-reverse'}, defs);
    S('path', {d: 'M0,0 L10,5 L0,10 z', fill: 'var(--muted)'}, mk);
    lanes.forEach((l, i) => {
      const x = lw * i + lw / 2;
      S('rect', {x: x - lw / 2 + 6, y: 4, width: lw - 12, height: 24, rx: 5, class: 'box'}, svg);
      const t = S('text', {x, y: 20, 'text-anchor': 'middle'}, svg); t.textContent = l;
      S('line', {x1: x, x2: x, y1: 28, y2: H, class: 'lane'}, svg);
    });
    msgs.forEach((mm, k) => {
      const y = 50 + k * rowH, x1 = lw * lanes.indexOf(mm.from) + lw / 2, x2 = lw * lanes.indexOf(mm.to) + lw / 2;
      S('line', {x1, x2: x2 + (x2 > x1 ? -3 : 3), y1: y, y2: y, class: 'msg ' + mm.kind, 'marker-end': 'url(#sarr)'}, svg);
      const t = S('text', {x: (x1 + x2) / 2, y: y - 5, 'text-anchor': 'middle', class: 'm'}, svg); t.textContent = `${k + 1}. ${mm.label}`;
      const hit = S('rect', {x: Math.min(x1, x2), y: y - 18, width: Math.max(30, Math.abs(x2 - x1)), height: 24, class: 'hit'}, svg);
      hit.addEventListener('click', () => {
        document.getElementById('seqdetail').innerHTML = `<h2>${k + 1}. ${esc(mm.from)} → ${esc(mm.to)}</h2><p class="muted">${esc(mm.label)}</p>${mm.detail()}`;
      });
    });
  },

  prompts(el, D, m) {
    const r = D.results[m], calls = r.llm_calls || [];
    el.innerHTML = `<div class="card"><h2>Anomaly summary</h2><p class="small muted">The text the case view writes from the data; every number in it is a tool result. The model reads this.</p>
      <pre>${esc(r.summary || '')}</pre></div>
      <div class="card"><h2>LLM messages · ${m}</h2>${calls.length ? calls.map((c, k) => `<details class="msg" ${k === 0 ? '' : ''}><summary>Call ${k + 1}: ${c.prompt_tokens.toLocaleString()} prompt + ${c.completion_tokens.toLocaleString()} completion tokens, ${c.seconds} s</summary>${msgHtml(c)}</details>`).join('')
        : `<p class="muted">${m === 'rules' ? 'rules mode makes no LLM call.' : 'This saved run did not record the messages. Run the mode live on this case to capture them.'}</p>`}</div>`;
  },

  grouping(el, D, m) {
    const a = D.results[m].answer;
    const want = D.truth.flatMap((t) => (t.members || []).map((x) => ({incident: x.incident, obj: x.object_id, role: x.role + (x.severity ? ` (${x.severity}, ${x.level_db} dB)` : ''), of: t.incident})));
    const got = a.grouped_symptoms || [];
    const hit = (i, w) => want.find((x) => x.incident === i && (x.obj === w || siteOf(x.obj) === w || x.obj === siteOf(w)));
    const hitG = (x) => got.find((g) => g.incident === x.incident && (g.where === x.obj || g.where === siteOf(x.obj) || siteOf(g.where) === x.obj));
    const tp = got.filter((g) => hit(g.incident, g.where)).length;
    el.innerHTML = `<div class="grid2"><div class="card"><h2>Proposed groups · ${m}</h2>
      ${got.length ? `<table><thead><tr><th>incident</th><th>where</th><th class="num">score</th><th>role</th><th>hit</th><th>vs truth</th></tr></thead><tbody>${got.map((g) =>
        `<tr><td>${roleChip(g.incident, D.names)}</td><td>${esc(g.where)}</td><td class="num">${g.signature_score ?? ''}</td><td>${esc(g.role || '')}</td>
        <td class="small" title="${esc(g.reading || '')}">${g.severity ? esc(g.severity) : ''}</td>
        <td>${hit(g.incident, g.where) ? '<span class="ok">✓ true member</span>' : '<span class="bad">not in truth</span>'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">none</p>'}
      <p class="small muted">${tp} of ${got.length} proposals are true members; ${want.filter(hitG).length} of ${want.length} true members found.</p></div>
      <div class="card"><h2>True cascade members</h2>${want.length ? `<table><thead><tr><th>incident</th><th>object</th><th>role</th><th>of</th><th>found</th></tr></thead><tbody>${want.map((x) =>
        `<tr><td>${roleChip(x.incident, D.names)}</td><td>${esc(x.obj)}</td><td>${esc(x.role)}</td><td>${x.of}</td><td>${hitG(x) ? '<span class="ok">✓</span>' : '<span class="bad">✗</span>'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">none</p>'}</div></div>
      ${(a.groups_from_model || a.groups_dropped_by_gate) ? `<div class="card"><h2>The model's own groups (kept for the record)</h2>
        <p class="small muted">The cascade gate keeps a group when its incident is the root or one of its effects and it sits on a site the grouping tool found.</p>
        <table><thead><tr><th>incident</th><th>where</th><th>because</th><th>gate</th></tr></thead><tbody>
        ${(a.groups_from_model || []).map((g) => `<tr><td>${roleChip(g.incident, D.names)}</td><td>${esc(g.where)}</td><td class="small">${esc(g.because || '')}</td><td class="ok">kept</td></tr>`).join('')}
        ${(a.groups_dropped_by_gate || []).map((g) => `<tr><td>${roleChip(g.incident, D.names)}</td><td>${esc(g.where)}</td><td class="small">${esc(g.because || '')}</td><td class="bad">dropped</td></tr>`).join('')}
        </tbody></table></div>` : ''}`;
  },

  raw(el, D, m) {
    const r = {...D.results[m]};
    el.innerHTML = `<div class="card"><h2>Result JSON · ${m}</h2><pre>${esc(JSON.stringify(r, null, 1))}</pre></div>`;
  },
};

function msgHtml(call) {
  return call.messages.map((x) => `<div class="role">${esc(x.role)}</div><pre>${esc(x.content)}</pre>`).join('') +
    `<div class="role">assistant (reply)</div><pre>${esc(call.reply)}</pre>`;
}

// ------------------------------------------------------------------------------------------------ component pages
async function componentPage(id) {
  const c = COMP[id];
  if (!c) { app.innerHTML = '<p>Unknown component.</p>'; return; }
  const groups = [['Pipeline', ['detector', 'caseview', 'shortlist', 'agent', 'gates', 'grouping', 'answer']],
    ['Data & knowledge', ['generator', 'store', 'knowledge', 'snapshot']], ['Verification', ['eval']]];
  app.innerHTML = `<div class="side"><nav>${groups.map(([g, ids]) => `<div class="grp">${g}</div>${ids.map((i) =>
      `<a href="#/component/${i}" class="${i === id ? 'on' : ''}">${COMP[i].name}</a>`).join('')}`).join('')}</nav>
    <div><h1>${c.name}</h1><p class="lede">${esc(c.what)}</p>
      <div class="grid2"><div class="card"><h2>Inputs → outputs</h2><dl class="kv"><dt>in</dt><dd>${c.inputs.map(esc).join('<br>')}</dd>
        <dt>out</dt><dd>${c.outputs.map(esc).join('<br>')}</dd><dt>code</dt><dd>${c.files.map((f) => `<code>${f}</code>`).join('<br>')}</dd></dl></div>
        <div class="card"><h2>Rules it follows</h2><ul>${c.rules.map((r) => `<li>${esc(r)}</li>`).join('')}</ul></div></div>
      <div class="card arch"><h2>Where it sits</h2><div id="arch"></div></div>
      <div id="extra"></div>
      <div class="card"><h2>Code</h2><div class="filters" id="files">${c.files.map((f, k) => `<button data-f="${f}" class="${k ? '' : 'primary'}">${f.split('/').pop()}</button>`).join('')}</div>
        <div class="grid2" style="grid-template-columns: 260px minmax(0, 1fr)"><div id="defs" class="small"></div><div id="src"></div></div></div>
    </div></div>`;
  archDiagram(document.getElementById('arch'), id, (i) => { location.hash = '#/component/' + i; });
  const loadSrc = async (f) => {
    document.querySelectorAll('#files button').forEach((b) => b.classList.toggle('primary', b.dataset.f === f));
    const src = document.getElementById('src'), defs = document.getElementById('defs');
    try {
      const s = await api('source?path=' + encodeURIComponent(f));
      if (f.endsWith('.md')) { defs.innerHTML = ''; src.innerHTML = `<div class="md">${md(s.text)}</div>`; return; }
      src.innerHTML = `<pre class="src">${s.text.split('\n').map((l) => `<span>${hl(l)}</span>`).join('')}</pre>`;
      defs.innerHTML = (s.constants.length ? `<h3>Constants</h3>${s.constants.map((k) => `<div><a href="javascript:void 0" data-l="${k.line}"><code>${esc(k.text.split('=')[0].trim())}</code></a> <span class="muted">${esc(k.text.split('=').slice(1).join('=').trim().slice(0, 60))}</span></div>`).join('')}` : '') +
        `<h3>Functions and classes</h3>${s.defs.map((d) => `<div><a href="javascript:void 0" data-l="${d.line}">${d.kind === 'class' ? '<b>' + d.name + '</b>' : d.name}</a></div>`).join('')}`;
      defs.querySelectorAll('a[data-l]').forEach((a) => { a.onclick = () => {
        const spans = src.querySelectorAll('span');
        spans.forEach((x) => x.classList.remove('hl'));
        const l = +a.dataset.l, line = spans[l - 1];
        if (line) { line.classList.add('hl'); const pre = src.querySelector('pre'); pre.scrollTop = line.offsetTop - pre.offsetTop - 40; }
      }; });
    } catch (e) { src.innerHTML = `<p class="bad">${esc(e.message)}</p>`; }
  };
  document.querySelectorAll('#files button').forEach((b) => { b.onclick = () => loadSrc(b.dataset.f); });
  loadSrc(c.files[0]);
  const extra = document.getElementById('extra');
  if (EXTRA[id]) await EXTRA[id](extra);
}

const EXTRA = {
  async detector(el) {
    const n = state.net, d = await api(`net/${n}/detector`);
    const C = await casesOf(n);
    const byc = Object.fromEntries(C.cases.map((c) => [c.cid, c]));
    el.innerHTML = `<div class="grid2"><div class="card"><h2>Cases on ${n} over time</h2><p class="small muted">One dot per case; colour: green truth ranked first by full, amber 2–3, red missed, grey no truth. Click a dot.</p>
      <div id="tl" class="chart"></div>
      <div class="tiles mt"><div class="tile"><b>${d.cases.length}</b><span>cases</span></div>
        <div class="tile"><b>${d.cases.filter((c) => c.kinds.includes('alarm')).length}</b><span>with alarms</span></div>
        <div class="tile"><b>${d.cases.filter((c) => c.kinds.includes('pm_missing')).length}</b><span>with PM gaps</span></div>
        <div class="tile"><b>${d.cases.filter((c) => !c.truth.length).length}</b><span>no truth</span></div>
        <div class="tile"><b>${C.missed.length}</b><span>faults missed</span></div></div></div>
      <div class="card"><h2>Sites</h2><p class="small muted">Lines: microwave chains (a child's transport runs through its parent). Orange: sites with a case.</p><div id="map" class="chart"></div></div></div>`;
    caseTimeline(document.getElementById('tl'), d.start, d.days, d.cases.map((c) => {
      const cc = byc[c.cid] || {modes: {}, category: 'no truth'}; const r = (cc.modes.full || cc.modes.rules || {});
      return {cid: c.cid, t0: c.t0, category: cc.category, rank: r.rank, label: `${c.events} events on ${c.sites} sites · ${c.kinds.join(', ')} · truth ${c.truth.join(', ') || 'none'}`};
    }), (r) => { location.hash = `#/case/${n}/${r.cid}`; });
    const mark = {};
    C.cases.forEach((c) => c.sites.forEach((s) => { mark[s] = {note: ((mark[s] || {}).note || '') + c.cid + ' '}; }));
    siteMap(document.getElementById('map'), d.sites, mark);
  },
  async eval(el) {
    const rows = state.overview.summary;
    const nets = [...new Set(rows.map((r) => r.network))];
    el.innerHTML = `<div class="grid2"><div class="card"><h2>Ablation on net1</h2><p class="small muted">Fault top-1 (blue) and top-3 (green), %. Dashed: targets 65 and 85 %.</p><div id="abl" class="chart"></div></div>
      <div class="card"><h2>Full harness on the net2 variants</h2><p class="small muted">Same scale; lossy and no-alarm variants test robustness.</p><div id="rob" class="chart"></div></div></div>
      <div class="card"><h2>All runs</h2><div class="wrap"><table><thead><tr><th>network</th><th>mode</th><th class="num">top-1 %</th><th class="num">top-3 %</th><th class="num">detected</th>
      <th class="num">benign top-1 %</th><th class="num">grouping F1</th><th class="num">false alarms</th><th class="num">duplicates</th><th class="num">tokens / case</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td>${r.network}</td><td>${r.mode}</td><td class="num">${r.fault_top1_pct ?? '–'}</td><td class="num">${r.fault_top3_pct ?? '–'}</td>
        <td class="num">${r.detected}/${r.fault_instances}</td><td class="num">${r.benign_top1_pct ?? '–'}</td><td class="num">${r.grouping_f1}</td>
        <td class="num">${r.false_alarms}</td><td class="num">${r.duplicate_cases ?? '–'}</td><td class="num">${(r.tokens_per_case || 0).toLocaleString()}</td></tr>`).join('')}</tbody></table></div>
      <p class="small muted">From eval/results/summary.csv (tools/build_results.py). ${nets.length} networks.</p></div>`;
    const one = (net) => MODE_ORDER.map((m) => rows.find((r) => r.network === net && r.mode === m)).filter(Boolean).map((r) => ({label: r.mode, a: r.fault_top1_pct, b: r.fault_top3_pct}));
    pctBars(document.getElementById('abl'), one('net1 slice'), [65, 85]);
    pctBars(document.getElementById('rob'), ['net2 wide', 'net2 lossy', 'net2 no alarms'].map((n) => rows.find((r) => r.network === n && r.mode === 'full'))
      .filter(Boolean).map((r) => ({label: r.network.replace('net2 ', ''), a: r.fault_top1_pct, b: r.fault_top3_pct})), [65, 85]);
  },
  async knowledge(el) {
    el.innerHTML = '<div class="card"><h2>Cards</h2><p>Browse all incident cards on the <a href="#/cards">Knowledge page</a>.</p></div>';
  },
};

// ------------------------------------------------------------------------------------------------ knowledge
async function cardsPage() {
  const cards = await api('cards');
  const fams = [...new Set(cards.map((c) => c.family))];
  app.innerHTML = `<h1>Knowledge cards</h1><p class="lede">${cards.length} incident cards. The front matter (signature, causes, effects, look-alikes, scope)
    drives the shortlist and grouping tools; the body is what the model reads.</p>
    <div class="filters"><label>Search <input id="q" placeholder="id or name"></label><label>Family <select id="fam"><option value="">all</option>${fams.map((f) => `<option>${f}</option>`).join('')}</select></label>
    <label>Role <select id="role"><option value="">all</option><option>root</option><option>symptom</option><option>benign</option><option>process</option></select></label></div>
    <div class="card wrap" id="list"></div>`;
  const draw = () => {
    const q = document.getElementById('q').value.toLowerCase(), f = document.getElementById('fam').value, r = document.getElementById('role').value;
    const rows = cards.filter((c) => (!q || (c.id + c.name).toLowerCase().includes(q)) && (!f || c.family === f) && (!r || c.role === r));
    document.getElementById('list').innerHTML = `<table><thead><tr><th>id</th><th>name</th><th>role</th><th>scope</th></tr></thead><tbody>${rows.map((c) =>
      `<tr class="click" data-id="${c.id}"><td><span class="chip ${c.role}">${c.id}</span></td><td>${esc(c.name)}</td><td>${c.role}</td><td>${esc(c.scope || '')}</td></tr>`).join('')}</tbody></table>`;
    document.querySelectorAll('#list tr.click').forEach((tr) => { tr.onclick = () => { location.hash = '#/card/' + tr.dataset.id; }; });
  };
  ['q', 'fam', 'role'].forEach((i) => { document.getElementById(i).oninput = draw; });
  draw();
}

async function cardPage(id) {
  const c = await api('cards/' + id);
  const m = c.meta;
  const link = (xs) => (xs || []).map((x) => `<a class="chip" href="#/card/${x}">${x}</a>`).join(' ') || '<span class="muted">none</span>';
  app.innerHTML = `<p class="small"><a href="#/cards">← all cards</a></p><h1>${c.id} ${esc(c.name)}</h1>
    <div class="grid2" style="grid-template-columns: minmax(0, 1fr) 360px"><div class="card md">${md(c.body)}</div>
    <div><div class="card"><h2>Front matter</h2><dl class="kv"><dt>role</dt><dd>${c.role}</dd><dt>scope</dt><dd>${esc(m.scope || '')}</dd>
      <dt>causes</dt><dd>${link(m.causes)}</dd><dt>effects</dt><dd>${link(m.effects)}</dd><dt>look-alikes</dt><dd>${link(m.confused_with)}</dd></dl></div>
      <div class="card"><h2>Signature</h2><table><thead><tr><th>item</th><th>expect</th></tr></thead><tbody>${(m.signature || []).map((s) =>
        `<tr><td><code>${esc(s.name)}</code></td><td>${esc(s.expect)}</td></tr>`).join('')}</tbody></table>
        <p class="small muted">The shortlist compares these with the observed states.</p></div>
      <div class="card small muted">${esc(c.path)}</div></div></div>`;
}

// ------------------------------------------------------------------------------------------------ text helpers
function inline(s) {
  return esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\b((?:RAN|SVC|PWR|ENV|TRN|CMP|SIG|CORE|RNX)-\d{3})\b/g, '<a href="#/card/$1">$1</a>');
}
function md(text) {
  const out = [], lines = text.split('\n');
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (/^#{1,4} /.test(l)) { const k = l.match(/^#+/)[0].length; out.push(`<h${k + 1}>${inline(l.slice(k + 1))}</h${k + 1}>`); i++; }
    else if (/^\s*\|/.test(l)) {
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = (r) => r.trim().replace(/^\||\|$/g, '').split('|').map((x) => x.trim());
      const body = rows.filter((r) => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
      out.push(`<div class="wrap"><table><thead><tr>${cells(body[0]).map((x) => `<th>${inline(x)}</th>`).join('')}</tr></thead><tbody>${body.slice(1).map((r) =>
        `<tr>${cells(r).map((x) => `<td>${inline(x)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`);
    } else if (/^\s*[-*] /.test(l)) {
      const items = [];
      while (i < lines.length && (/^\s*[-*] /.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        if (/^\s*[-*] /.test(lines[i])) items.push(lines[i].replace(/^\s*[-*] /, '')); else items[items.length - 1] += ' ' + lines[i].trim();
        i++;
      }
      out.push(`<ul>${items.map((x) => `<li>${inline(x)}</li>`).join('')}</ul>`);
    } else if (/^```/.test(l)) {
      const buf = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++; out.push(`<pre>${esc(buf.join('\n'))}</pre>`);
    } else if (!l.trim()) i++;
    else {
      const buf = [];
      while (i < lines.length && lines[i].trim() && !/^(#|\s*\||\s*[-*] |```)/.test(lines[i])) buf.push(lines[i++]);
      out.push(`<p>${inline(buf.join(' '))}</p>`);
    }
  }
  return out.join('');
}
function hl(line) {
  const e = esc(line);
  const ci = e.indexOf('#');
  let code = e, com = '';
  if (ci >= 0 && !/["']/.test(e.slice(0, ci))) { code = e.slice(0, ci); com = e.slice(ci); }
  code = code.replace(/(&quot;.*?&quot;|'[^']*')|\b(def|class|return|if|elif|else|for|while|in|not|and|or|import|from|as|with|try|except|raise|yield|lambda|None|True|False|self)\b/g,
    (m0, str, kw) => (str ? `<i class="str">${str}</i>` : `<b class="kw">${kw}</b>`));
  return code + (com ? `<i class="com">${com}</i>` : '');
}

boot();
