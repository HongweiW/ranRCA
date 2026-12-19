// Small SVG charts, no library. Every chart sizes itself from its container and has a hover tooltip.
const NS = 'http://www.w3.org/2000/svg';
function S(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}
const Z_ANOM = 3.5;    // harness/features.py: robust z beyond which an item counts as changed
const tipEl = () => document.getElementById('tip');
function showTip(ev, html) {
  const t = tipEl();
  t.innerHTML = html;
  t.hidden = false;
  const w = t.offsetWidth, h = t.offsetHeight;
  let x = ev.clientX + 14, y = ev.clientY - h - 10;
  if (x + w > window.innerWidth - 8) x = ev.clientX - w - 14;
  if (y < 8) y = ev.clientY + 16;
  t.style.left = x + 'px';
  t.style.top = y + 'px';
}
function hideTip() { tipEl().hidden = true; }
function esc(s) { return String(s ?? '').replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c])); }
function fmt(v, d = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return '–';
  const a = Math.abs(v);
  if (a >= 1000) return v.toLocaleString(undefined, {maximumFractionDigits: 0});
  if (a >= 100) return v.toFixed(0);
  if (a >= 10) return v.toFixed(1);
  return v.toFixed(d);
}
const parseTs = (s) => new Date(s.replace(' ', 'T') + 'Z');
const hhmm = (d) => d.toISOString().slice(5, 16).replace('T', ' ');

function ticks(lo, hi, n = 4) {
  if (!(hi > lo)) return [lo];
  const step0 = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

// KPI or telemetry series with its baseline: median (dashed) and the band median ± Z_ANOM·spread the detector uses;
// the case window shaded.
function seriesChart(el, data, win) {
  el.innerHTML = '';
  if (data.kind === 'text') return stateStrip(el, data, win);
  const pts = (data.points || []).map(([t, v, m, s]) => ({t: parseTs(t), v, m, s}));
  if (!pts.length) { el.innerHTML = '<p class="muted small">No data for this item here.</p>'; return; }
  const W = Math.max(280, el.clientWidth), H = 150, L = 46, R = 8, T = 8, B = 22;
  const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, height: H, role: 'img',
    'aria-label': `${data.name} on ${data.obj} with its baseline band`}, el);
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const vals = [];
  pts.forEach((p) => {
    if (p.v !== null) vals.push(p.v);
    if (p.m !== null && p.s !== null) vals.push(p.m - Z_ANOM * p.s, p.m + Z_ANOM * p.s);
  });
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (hi === lo) { hi += 1; lo -= 1; }
  const pad = (hi - lo) * 0.06; lo -= pad; hi += pad;
  const x = (d) => L + (W - L - R) * (d - t0) / Math.max(1, t1 - t0);
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  // case window
  const c0 = parseTs(win.t0), c1 = parseTs(win.t1);
  S('rect', {x: x(Math.max(c0, t0)), y: T, width: Math.max(1, x(Math.min(c1, t1)) - x(Math.max(c0, t0))), height: H - T - B,
    fill: 'var(--win)'}, svg);
  const g = S('g', {class: 'grid'}, svg);
  ticks(lo, hi, 3).forEach((v) => {
    S('line', {x1: L, x2: W - R, y1: y(v), y2: y(v)}, g);
    const tx = S('text', {x: L - 6, y: y(v) + 4, 'text-anchor': 'end'}, svg);
    tx.textContent = fmt(v);
  });
  const nt = Math.max(2, Math.floor((W - L - R) / 110));
  for (let k = 0; k <= nt; k++) {
    const d = new Date(+t0 + (t1 - t0) * k / nt);
    const tx = S('text', {x: x(d), y: H - 6, 'text-anchor': k === 0 ? 'start' : k === nt ? 'end' : 'middle'}, svg);
    tx.textContent = hhmm(d);
  }
  // band
  const band = pts.filter((p) => p.m !== null && p.s !== null);
  if (band.length) {
    const up = band.map((p) => `${x(p.t)},${y(p.m + Z_ANOM * p.s)}`), dn = band.slice().reverse().map((p) => `${x(p.t)},${y(p.m - Z_ANOM * p.s)}`);
    S('polygon', {points: up.concat(dn).join(' '), fill: 'var(--band)'}, svg);
    S('polyline', {points: band.map((p) => `${x(p.t)},${y(p.m)}`).join(' '), fill: 'none', stroke: 'var(--s1)', 'stroke-width': 1,
      'stroke-dasharray': '3 3', opacity: .7}, svg);
  }
  // value: break the line at gaps (missing PM rows)
  let seg = [];
  const flush = () => { if (seg.length) S('polyline', {points: seg.join(' '), fill: 'none', stroke: 'var(--fg)', 'stroke-width': 1.6}, svg); seg = []; };
  pts.forEach((p) => { if (p.v === null) flush(); else seg.push(`${x(p.t)},${y(p.v)}`); });
  flush();
  // out-of-band points
  pts.forEach((p) => {
    if (p.v !== null && p.m !== null && p.s !== null && Math.abs(p.v - p.m) > Z_ANOM * p.s)
      S('circle', {cx: x(p.t), cy: y(p.v), r: 2.2, fill: 'var(--s2)'}, svg);
  });
  // hover
  const cross = S('line', {y1: T, y2: H - B, stroke: 'var(--muted)', 'stroke-width': 1, visibility: 'hidden'}, svg);
  const hit = S('rect', {x: L, y: T, width: W - L - R, height: H - T - B, fill: 'transparent'}, svg);
  hit.addEventListener('pointermove', (ev) => {
    const r = svg.getBoundingClientRect();
    const px = (ev.clientX - r.left) * W / r.width;
    const tt = +t0 + (px - L) / (W - L - R) * (t1 - t0);
    let best = pts[0];
    for (const p of pts) if (Math.abs(p.t - tt) < Math.abs(best.t - tt)) best = p;
    cross.setAttribute('x1', x(best.t)); cross.setAttribute('x2', x(best.t)); cross.setAttribute('visibility', 'visible');
    const z = best.v !== null && best.s ? (best.v - best.m) / best.s : null;
    showTip(ev, `<b>${hhmm(best.t)}</b><br>value ${best.v === null ? 'missing' : fmt(best.v)} ${esc(data.unit || '')}` +
      `<br>baseline ${fmt(best.m)} ± ${fmt(best.s)}` + (z !== null ? `<br>z ${fmt(z, 1)}` : ''));
  });
  hit.addEventListener('pointerleave', () => { cross.setAttribute('visibility', 'hidden'); hideTip(); });
}

// Cases over the simulated period: one dot per case, row by category, colour by outcome of the chosen mode.
function caseTimeline(el, start, days, rows, onClick) {
  el.innerHTML = '';
  const W = Math.max(400, el.clientWidth), cats = ['fault', 'benign', 'no truth'], H = 40 + cats.length * 34, L = 70, R = 10;
  const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Detected cases over time'}, el);
  const t0 = parseTs(start), t1 = new Date(+t0 + days * 864e5);
  const x = (d) => L + (W - L - R) * (d - t0) / (t1 - t0);
  cats.forEach((c, i) => {
    const yy = 20 + i * 34;
    S('line', {x1: L, x2: W - R, y1: yy, y2: yy, stroke: 'var(--line)'}, svg);
    const t = S('text', {x: L - 8, y: yy + 4, 'text-anchor': 'end'}, svg); t.textContent = c;
  });
  for (let d = 0; d <= days; d += 7) {
    const dd = new Date(+t0 + d * 864e5);
    const t = S('text', {x: x(dd), y: H - 6, 'text-anchor': 'middle'}, svg); t.textContent = dd.toISOString().slice(5, 10);
  }
  rows.forEach((r) => {
    const yy = 20 + cats.indexOf(r.category) * 34 + ((r.cid.charCodeAt(3) % 3) - 1) * 6;
    const col = r.rank === 1 ? 'var(--ok)' : r.rank ? 'var(--warn)' : r.category === 'fault' ? 'var(--bad)' : 'var(--muted)';
    const c = S('circle', {cx: x(parseTs(r.t0)), cy: yy, r: 5, fill: col, stroke: 'var(--panel)', 'stroke-width': 2, style: 'cursor:pointer'}, svg);
    c.addEventListener('pointermove', (ev) => showTip(ev, `<b>${r.cid}</b> ${esc(r.t0.slice(5, 16))}<br>${esc(r.label)}`));
    c.addEventListener('pointerleave', hideTip);
    c.addEventListener('click', () => onClick(r));
  });
}

// Site layout (x/y km), sites of the case highlighted, transport chains as lines.
function siteMap(el, sites, mark = {}) {
  el.innerHTML = '';
  const W = Math.max(260, el.clientWidth), H = Math.min(340, W * 0.75), P = 16;
  const xs = sites.map((s) => s.x_km), ys = sites.map((s) => s.y_km);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const sc = Math.min((W - 2 * P) / (x1 - x0 || 1), (H - 2 * P) / (y1 - y0 || 1));
  const x = (v) => P + (v - x0) * sc, y = (v) => H - P - (v - y0) * sc;
  const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Site layout'}, el);
  const by = Object.fromEntries(sites.map((s) => [s.site_id, s]));
  sites.forEach((s) => {
    if (s.parent_site && by[s.parent_site]) S('line', {x1: x(s.x_km), y1: y(s.y_km), x2: x(by[s.parent_site].x_km), y2: y(by[s.parent_site].y_km),
      stroke: 'var(--line)', 'stroke-width': 1.5}, svg);
  });
  sites.forEach((s) => {
    const m = mark[s.site_id];
    const c = S('circle', {cx: x(s.x_km), cy: y(s.y_km), r: m ? 6 : 3.5, fill: m ? (m.color || 'var(--s2)') : 'var(--muted)',
      stroke: 'var(--panel)', 'stroke-width': 1.5}, svg);
    if (m) { const t = S('text', {x: x(s.x_km) + 8, y: y(s.y_km) + 4}, svg); t.textContent = s.site_id; }
    c.addEventListener('pointermove', (ev) => showTip(ev, `<b>${s.site_id}</b> hub ${s.hub_id}, ${s.link_medium}` +
      (s.parent_site ? ` via ${s.parent_site}` : '') + (m && m.note ? `<br>${esc(m.note)}` : '')));
    c.addEventListener('pointerleave', hideTip);
  });
}

// Horizontal bars for a few labelled percentages (ablation), with target lines.
function pctBars(el, rows, targets = []) {
  el.innerHTML = '';
  const W = Math.max(300, el.clientWidth), bh = 11, gap = 12, L = 90, R = 34;
  const H = rows.length * (2 * bh + gap) + 26;
  const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, height: H, role: 'img',
    'aria-label': rows.map((r) => `${r.label} top-1 ${r.a} %, top-3 ${r.b} %`).join('; ')}, el);
  const x = (v) => L + (W - L - R) * v / 100;
  targets.forEach((t) => S('line', {x1: x(t), x2: x(t), y1: 0, y2: H - 20, stroke: 'var(--muted)', 'stroke-dasharray': '3 3'}, svg));
  [0, 50, 100].forEach((v) => { const t = S('text', {x: x(v), y: H - 4, 'text-anchor': 'middle'}, svg); t.textContent = v + ' %'; });
  rows.forEach((r, i) => {
    const y0 = i * (2 * bh + gap);
    const t = S('text', {x: 0, y: y0 + bh + 4}, svg); t.textContent = r.label;
    [[r.a, 'var(--s1)', 'top-1'], [r.b, 'var(--s3)', 'top-3']].forEach(([v, c, n], k) => {
      if (v === null || v === undefined) return;
      const b = S('rect', {x: x(0), y: y0 + k * bh, width: Math.max(0, x(v) - x(0)), height: bh - 2, rx: 2, fill: c}, svg);
      b.addEventListener('pointermove', (ev) => showTip(ev, `${esc(r.label)} · ${n}: ${v} %`));
      b.addEventListener('pointerleave', hideTip);
      const tx = S('text', {x: x(v) + 4, y: y0 + k * bh + bh - 3}, svg); tx.textContent = v;
    });
  });
}

// A state series (text values): one coloured segment per state, the case window outlined.
function stateStrip(el, data, win) {
  const pts = data.points.map(([t, v]) => ({t: parseTs(t), v}));
  if (!pts.length) { el.innerHTML = '<p class="muted small">No data for this item here.</p>'; return; }
  const W = Math.max(280, el.clientWidth), H = 90, L = 8, R = 8;
  const t0 = parseTs(data.t0), t1 = parseTs(data.t1);
  const x = (d) => L + (W - L - R) * (d - t0) / (t1 - t0);
  const svg = S('svg', {viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': `${data.name} states over time`}, el);
  const states = [...new Set(pts.map((p) => p.v))];
  const col = (v) => (/normal|locked|ok|true/i.test(v) ? 'var(--soft)' : ['var(--s2)', 'var(--s1)', 'var(--s3)'][states.indexOf(v) % 3]);
  pts.forEach((p, k) => {
    const a = Math.max(+p.t, +t0), b = k + 1 < pts.length ? +pts[k + 1].t : +t1;
    const r = S('rect', {x: x(a), y: 20, width: Math.max(1, x(b) - x(a)), height: 30, fill: col(p.v), stroke: 'var(--panel)'}, svg);
    if (x(b) - x(a) > 50) { const t = S('text', {x: x(a) + 4, y: 39}, svg); t.textContent = p.v; t.setAttribute('fill', 'var(--fg)'); }
    r.addEventListener('pointermove', (ev) => showTip(ev, `<b>${esc(p.v)}</b><br>from ${hhmm(p.t)}`));
    r.addEventListener('pointerleave', hideTip);
  });
  const c0 = parseTs(win.t0), c1 = parseTs(win.t1);
  S('rect', {x: x(c0), y: 16, width: Math.max(1, x(c1) - x(c0)), height: 38, fill: 'none', stroke: 'var(--s2)', 'stroke-width': 1.5, 'stroke-dasharray': '4 2'}, svg);
  [[t0, 'start'], [t1, 'end']].forEach(([d, a]) => { const t = S('text', {x: x(d), y: H - 10, 'text-anchor': a}, svg); t.textContent = hhmm(d); });
}
