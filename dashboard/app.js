/* Task 2 dashboard. Plain JS + SVG, no libraries, works offline.
 * Every number on screen comes from a file the backend read: state.json, demo.json, events.csv,
 * features.csv, iperf/ping logs, meta.json, RESULTS.md. Nothing is simulated. */
'use strict';

// ---------------------------------------------------------------------------- utilities
const $ = (s, el = document) => el.querySelector(s);
const NS = 'http://www.w3.org/2000/svg';
function S(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}
function H(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(e.style, v);
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'html') e.innerHTML = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) e.append(c instanceof Node ? c : String(c));
  return e;
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const isNum = v => typeof v === 'number' && isFinite(v);
const f1 = (v, d = 1) => isNum(v) ? v.toFixed(d) : '–';
const fInt = v => isNum(v) ? Math.round(v).toLocaleString('en-US') : '–';
const fSec = v => isNum(v) ? (Math.abs(v) < 10 ? v.toFixed(1) : Math.round(v)) + ' s' : '–';
const fRate = v => !isNum(v) ? '–' : v >= 10 ? v.toFixed(1) : v >= 1 ? v.toFixed(2) : v.toFixed(2);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lkey = (a, b) => (a < b ? `${a}-${b}` : `${b}-${a}`);
const hostNum = h => parseInt(String(h).slice(1), 10);
async function api(path, opts) {
  const r = await fetch(path, opts);
  let j;
  try { j = await r.json(); } catch (e) { j = { error: `HTTP ${r.status}` }; }
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}
function toast(msg, err = false, ms = 4200) {
  const t = H('div', { class: 'toast' + (err ? ' err' : '') }, msg);
  $('#toasts').append(t);
  setTimeout(() => t.remove(), ms);
}
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

// ---------------------------------------------------------------------------- colours
const C = {
  ddos: '#FF4F7B', police: '#F4BF4F', te: '#2ED3C5', monitor: '#9DB2FF', quar: '#C88BFF', trust: '#74E3A0',
  hot: '#FF7043', mid: '#4C93E6', idle: '#2C4364', app: '#B8C4D6', legit: '#CFE0FF', muted: '#9DB0CB',
  faint: '#6A7FA0', text: '#EAF0F7', ground: '#0E1A2B', slate: '#5C7398',
};
const JOB = { ddos: C.ddos, police: C.police, te: C.te, app: C.app, monitor: C.monitor };
function eventColor(e) {
  if (e.event === 'NORMAL') return C.monitor;
  if (e.event === 'QUARANTINE' || e.event === 'UNQUARANTINE') return C.quar;
  if (e.event === 'OVERRIDE') return C.trust;
  if (e.event === 'LINK_DOWN' || e.event === 'LINK_LOST') return C.hot;
  return JOB[e.feature] || C.app;
}
const FLOW_TINTS = ['#CFE0FF', '#8FC1FF', '#B9A8FF', '#7FE0D0', '#FFD9A8', '#9FE7FF', '#E0C8FF', '#B8F0B0'];
function flowColor(f, i = 0) {
  if (f.role === 'flood') return C.ddos;
  if (f.kind === 'greedy' || f.greedy) return C.police;
  if (f.role === 'voip') return C.trust;
  if (f.role === 'bulk') return C.mid;
  if (f.role === 'burst') return C.monitor;
  return FLOW_TINTS[i % FLOW_TINTS.length];
}
function utilColor(u, high = 0.8) {
  const stops = [[0, [44, 67, 100]], [0.2, [59, 103, 160]], [0.5, [76, 147, 230]], [high, [255, 179, 71]], [1, [255, 90, 54]]];
  u = clamp(u, 0, 1);
  for (let i = 1; i < stops.length; i++) {
    if (u <= stops[i][0]) {
      const [a, ca] = stops[i - 1], [b, cb] = stops[i], k = (u - a) / Math.max(1e-6, b - a);
      return `rgb(${ca.map((c, j) => Math.round(c + (cb[j] - c) * k)).join(',')})`;
    }
  }
  return 'rgb(255,90,54)';
}

// ---------------------------------------------------------------------------- parsing app event text
const RE_AT = /([cae]\d+)-([cae]\d+) at (\d+)%/;
const RE_P = /P=([\d.]+)/;
const RE_WHY = /\(([^)]*)\)/;
const RE_BLOCKAT = /at (e\d+) port (\d+), hold (\d+) s/;
function parsePaths(detail) {          // REROUTE "c2-a7 at 82%: e3-a3-c2-a7-e7 -> e3-a3-c1-a7-e7 (max 51%)"
  const m = /([cae][\d-cae]+)\s*->\s*([cae][\d\-cae]+)/.exec(detail || '');
  if (m) return { old: m[1].split('-'), now: m[2].split('-') };
  const r = /->\s*([cae][\d\-cae]+)/.exec(detail || '');   // REPATH "a2-e1 down: -> e1-a1-c2-a7-e8 (max 109%)"
  return r ? { old: null, now: r[1].split('-') } : null;
}
function parseWhy(detail) {
  const m = RE_WHY.exec(detail || '');
  return m ? m[1].split(',').map(s => s.trim()).filter(s => /=/.test(s)) : [];
}

// ---------------------------------------------------------------------------- topology view
class TopoView {
  constructor(svg, { onHost }) { this.svg = svg; this.onHost = onHost; this.key = null; }

  build(topo) {
    const key = `${topo.k}/${topo.hosts_per_edge}`;
    if (this.key === key) return;
    this.key = key; this.topo = topo;
    const svg = this.svg; svg.innerHTML = '';
    const W = 1600, Hh = 520, pad = 16; this.W = W;
    svg.setAttribute('viewBox', `0 0 ${W} ${Hh}`);
    svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
    const k = topo.k, half = k / 2, hpe = topo.hosts_per_edge;
    const Y = this.Y = { c: 40, a: 160, e: 268, h: 364 };
    const podW = (W - 2 * pad) / k, perPod = half * hpe, slot = podW / perPod;
    this.slot = slot;
    const r = this.r = Math.min(13, slot * 0.27);
    const pos = this.pos = {};
    const byEdge = {};
    for (const h of topo.hosts) (byEdge[h.edge] = byEdge[h.edge] || []).push(h);
    this.hostInfo = {};
    for (let p = 1; p <= k; p++) {
      for (let j = 0; j < half; j++) {
        const e = `e${(p - 1) * half + j + 1}`, a = `a${(p - 1) * half + j + 1}`;
        const hs = byEdge[e] || [];
        let xs = 0;
        hs.forEach((h, m) => {
          const x = pad + (p - 1) * podW + (j * hpe + m + 0.5) * slot;
          pos[h.name] = [x, Y.h]; xs += x;
          this.hostInfo[h.name] = { edge: e, pod: p, role: h.role };
        });
        const ex = hs.length ? xs / hs.length : pad + (p - 1) * podW + (j + 0.5) * podW / half;
        pos[e] = [ex, Y.e]; pos[a] = [ex, Y.a];
      }
    }
    const cores = topo.switches.filter(s => s.kind === 'c');
    cores.forEach((c, i) => { pos[c.name] = [pad + (i + 0.5) * (W - 2 * pad) / cores.length, Y.c]; });

    const defs = S('defs', {}, svg);
    const f = S('filter', { id: 'glow', x: '-50%', y: '-50%', width: '200%', height: '200%' }, defs);
    S('feGaussianBlur', { stdDeviation: 3, result: 'b' }, f);
    const mg = S('feMerge', {}, f); S('feMergeNode', { in: 'b' }, mg); S('feMergeNode', { in: 'SourceGraphic' }, mg);

    this.gH = S('g', {}, svg); this.gL = S('g', {}, svg); this.gGhost = S('g', {}, svg);
    this.gRib = S('g', {}, svg); this.gFlow = S('g', {}, svg); this.gSw = S('g', {}, svg);
    this.gHost = S('g', {}, svg); this.gBadge = S('g', {}, svg); this.gFx = S('g', {}, svg);
    this.links = {};
    for (const [a, b, kind] of topo.links) {
      const [x1, y1] = pos[a], [x2, y2] = pos[b];
      if (kind === 'host') { S('line', { x1, y1, x2, y2, class: 'hlink' }, this.gH); continue; }
      const ln = S('line', { x1, y1, x2, y2, class: 'link', 'stroke-width': 3 }, this.gL);
      const [ux, uy, lx, ly] = y1 <= y2 ? [x1, y1, x2, y2] : [x2, y2, x1, y1];   // badge 38 % down from the upper end,
      this.links[lkey(a, b)] = { el: ln, mid: [ux + (lx - ux) * 0.38, uy + (ly - uy) * 0.38], a, b };  // so crossing links do not share it
    }
    this.sw = {};
    for (const s of topo.switches) {
      const [x, y] = pos[s.name], w = s.kind === 'c' ? 64 : 56, hh = s.kind === 'c' ? 32 : 28;
      const g = S('g', { class: `sw ${s.kind === 'c' ? 'core' : ''}` }, this.gSw);
      S('rect', { x: x - w / 2, y: y - hh / 2, width: w, height: hh, rx: 6 }, g);
      S('text', { x, y: y + 1, 'font-size': k > 4 ? 14 : 16 }, g).textContent = s.name;
      this.sw[s.name] = g;
    }
    this.hosts = {};
    for (const h of topo.hosts) {
      const [x, y] = pos[h.name];
      const g = S('g', { class: `host ${h.role}`, tabindex: 0, role: 'button', 'aria-label': `host ${h.name}` }, this.gHost);
      S('circle', { class: 'ring', cx: x, cy: y, r: r + 4 }, g);
      S('circle', { class: 'body', cx: x, cy: y, r }, g);
      S('text', { class: 'name', x, y: y + 0.5, 'font-size': Math.max(8, r * 0.92) }, g).textContent = h.name;
      const bar = S('rect', { x: x + r + 2, width: Math.max(3, r * 0.36), y: y + r, height: 0, rx: 1.5 }, g);
      const thr = S('line', { class: 'bar-thr', x1: x + r + 1, x2: x + r + 3 + Math.max(3, r * 0.36), y1: y + r - 12, y2: y + r - 12, visibility: 'hidden' }, g);
      const tvc = [];
      for (let i = 0; i < (topo.tvc_max || 3); i++) tvc.push(S('circle', { cx: x - r - 5, cy: y + r - 3 - i * 6, r: 2.4, fill: 'none', stroke: C.faint, 'stroke-width': 1 }, g));
      const tag = S('text', { class: 'tag', x, y: y + r + 12, 'font-size': Math.max(8, r * 0.85) }, g);
      g.addEventListener('click', () => this.onHost && this.onHost(h.name));
      g.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); this.onHost && this.onHost(h.name); } });
      this.hosts[h.name] = { g, bar, thr, tvc, tag };
    }
    for (let p = 1; p <= k; p++) {
      const t = S('text', { class: 'podlabel', x: pad + (p - 0.5) * podW, y: Hh - 6 }, svg);
      t.textContent = `pod ${p}` + (p === k ? ', servers' : ', clients');
    }
  }

  pointsOf(path, src, dst, off) {
    const pts = [];
    if (src) pts.push(this.pos[src]);
    for (const n of path) { const p = this.pos[n]; if (p) pts.push([p[0] + off, p[1]]); }
    if (dst) pts.push(this.pos[dst]);
    return pts;
  }

  update(v) {
    if (!this.topo) return;
    const high = this.topo.te_high || 0.8;
    // links
    for (const [k, L] of Object.entries(this.links)) {
      const u = v.util ? v.util[k] : undefined;
      const down = v.down && v.down.has(k);
      L.el.classList.toggle('down', !!down);
      if (isNum(u)) {
        L.el.style.stroke = utilColor(u, high);
        L.el.setAttribute('stroke-width', (3 + 5 * clamp(u, 0, 1.2)).toFixed(1));
      } else {
        L.el.style.stroke = ''; L.el.setAttribute('stroke-width', 3);
      }
    }
    for (const [name, g] of Object.entries(this.sw)) g.classList.toggle('flag', !!(v.flagSw && v.flagSw.has(name)));
    // badges: utilisation and link-down marks
    this.gBadge.innerHTML = '';
    const badge = (x, y, text, color) => {
      const g = S('g', { class: 'badge', style: `color:${color}` }, this.gBadge);
      const w = 10 + text.length * 8.2;
      S('rect', { x: x - w / 2, y: y - 11, width: w, height: 22, rx: 5 }, g);
      S('text', { x, y: y + 0.5 }, g).textContent = text;
    };
    for (const [k, L] of Object.entries(this.links)) {
      if (v.down && v.down.has(k)) { badge(L.mid[0], L.mid[1], '✕ down', C.hot); continue; }
      const u = v.util ? v.util[k] : undefined;
      if (isNum(u) && u >= 0.5) badge(L.mid[0], L.mid[1], `${Math.round(u * 100)}%`, utilColor(u, high));
    }
    for (const b of v.badges || []) {
      const L = this.links[b.link];
      if (L && !(v.down && v.down.has(b.link))) badge(L.mid[0], L.mid[1], b.text, b.color);
    }
    // hosts
    for (const [name, Hn] of Object.entries(this.hosts)) {
      const s = (v.hosts && v.hosts[name]) || {};
      const g = Hn.g;
      for (const c of ['blocked', 'quarantined', 'metered', 'trusted']) g.classList.toggle(c, s.status === c);
      g.classList.toggle('focus', v.focus === name);
      const [x, y] = this.pos[name];
      let ratio = null;
      if (isNum(s.thr_pps) && s.thr_pps > 0 && isNum(s.pps)) ratio = s.pps / s.thr_pps;
      if (isNum(s.thr_mbps) && s.thr_mbps > 0 && isNum(s.mbps)) ratio = Math.max(ratio || 0, s.mbps / s.thr_mbps);
      const active = (s.mbps || 0) > 0.02 || (s.pps || 0) > 5;
      const hgt = ratio !== null && active ? Math.min(34, 12 * ratio) : 0;
      Hn.bar.setAttribute('y', y + this.r - hgt); Hn.bar.setAttribute('height', hgt);
      Hn.bar.setAttribute('fill', ratio > 1 ? C.ddos : C.mid);
      Hn.thr.setAttribute('visibility', hgt > 0 ? 'visible' : 'hidden');
      Hn.tvc.forEach((c, i) => {
        const on = isNum(s.tvc) && s.tvc > i;
        c.setAttribute('fill', on ? C.ddos : 'none');
        c.setAttribute('stroke', on ? C.ddos : (isNum(s.tvc) && active ? C.faint : 'transparent'));
      });
      let tag = '', col = C.muted;
      if (s.status === 'blocked') { tag = 'blocked'; col = C.ddos; }
      else if (s.status === 'quarantined') { tag = 'quarantine'; col = C.quar; }
      else if (s.status === 'metered') { tag = isNum(s.meter_mbps) ? `meter ${f1(s.meter_mbps)}` : 'metered'; col = C.police; }
      else if (s.status === 'trusted') { tag = 'trusted'; col = C.trust; }
      Hn.tag.textContent = tag; Hn.tag.setAttribute('fill', col);
    }
    // ghost of an old path right after a reroute
    this.gGhost.innerHTML = '';
    for (const gh of v.ghosts || []) {
      const pts = this.pointsOf(gh.path, gh.src, gh.dst, 0);
      if (pts.length > 1) S('path', { class: 'ghost', d: 'M' + pts.map(p => p.join(',')).join('L') }, this.gGhost);
    }
    // flows on their fabric paths
    this.gFlow.innerHTML = '';
    (v.flows || []).forEach((fl, i) => {
      const off = ((i % 5) - 2) * 3.2;
      const w = clamp(2.5 + (fl.mbps || 0) * 0.45, 2.5, 7);
      if (fl.blockedAt) {
        const [x1, y1] = this.pos[fl.src], [x2, y2] = this.pos[fl.blockedAt];
        const mx = x1 + (x2 - x1) * 0.55, my = y1 + (y2 - y1) * 0.55;
        S('path', { class: 'flow', d: `M${x1},${y1}L${mx},${my}`, stroke: fl.color, 'stroke-width': w }, this.gFlow);
        S('text', { class: 'drop', x: mx, y: my - 2 }, this.gFlow).textContent = '✕';
        return;
      }
      if (!fl.path) return;
      const pts = this.pointsOf(fl.path, fl.src, fl.dst, off);
      S('path', { class: 'flow' + (fl.rerouted ? ' rr' : ''), d: 'M' + pts.map(p => p.join(',')).join('L'),
                  stroke: fl.rerouted ? C.te : fl.color, 'stroke-width': w }, this.gFlow);
    });
    // ribbons below the hosts: goodput measured at the receiver
    this.gRib.innerHTML = '';
    const y0 = this.Y.h + this.r + 20;
    for (const rb of v.ribbons || []) {
      const a = this.pos[rb.src], b = this.pos[rb.dst];
      if (!a || !b) continue;
      const dx = Math.abs(b[0] - a[0]), depth = clamp(12 + 55 * dx / this.W, 12, 60);
      const w = clamp(1.5 + (rb.mbps || 0) * 0.55, 1.5, 9);
      S('path', { class: 'ribbon', d: `M${a[0]},${y0}Q${(a[0] + b[0]) / 2},${y0 + depth * 2} ${b[0]},${y0}`,
                  stroke: rb.color, 'stroke-width': rb.mbps > 0.05 ? w : 1.2, 'stroke-dasharray': rb.mbps > 0.05 ? null : '3 5' }, this.gRib);
      S('circle', { cx: b[0], cy: y0, r: 3.2, fill: rb.color }, this.gRib);
    }
  }

  pulse(target, color) {
    if (reduced || !this.pos) return;
    let p = this.pos[target];
    if (!p && this.links[target]) p = this.links[target].mid;
    if (!p && /^h\d+>h\d+$/.test(target)) p = this.pos[target.split('>')[0]];
    if (!p) return;
    const c = S('circle', { class: 'pulse', cx: p[0], cy: p[1], r: 16, stroke: color }, this.gFx);
    setTimeout(() => c.remove(), 1500);
  }
}

// ---------------------------------------------------------------------------- line chart
function niceMax(v) {
  if (!(v > 0)) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}
function lineChart(el, o) {
  el.innerHTML = '';
  const w = el.clientWidth, h = el.clientHeight;
  if (w < 60 || h < 40) return;
  const has = (o.series || []).some(s => s.pts && s.pts.some(p => isNum(p[1])));
  if (!has) { el.append(H('div', { class: 'empty' }, o.empty || 'No data')); return; }
  const m = { l: 40, r: 10, t: 14, b: 20 };
  const capped = (o.series || []).filter(s => s.noScale);
  const svg = S('svg', { viewBox: `0 0 ${w} ${h}` }, el);
  let yMax = o.yMax;
  if (!yMax) {
    let mx = 0;
    for (const s of o.series) if (!s.noScale) for (const p of s.pts) if (isNum(p[1]) && p[0] >= o.x0 && p[0] <= o.x1) mx = Math.max(mx, p[1]);
    yMax = niceMax(mx * 1.08);
  }
  const X = t => m.l + (t - o.x0) / (o.x1 - o.x0) * (w - m.l - m.r);
  const Yf = v => h - m.b - clamp(v / yMax, 0, 1.05) * (h - m.t - m.b);
  const ax = S('g', { class: 'axis' }, svg);
  for (let i = 0; i <= 4; i++) {
    const v = yMax * i / 4, y = Yf(v);
    S('line', { x1: m.l, x2: w - m.r, y1: y, y2: y }, ax);
    S('text', { x: m.l - 6, y: y + 4, 'text-anchor': 'end' }, ax).textContent = v >= 100 ? Math.round(v) : +v.toFixed(v < 1 ? 2 : 1);
  }
  const span = o.x1 - o.x0, step = [5, 10, 15, 20, 30, 60, 120].find(s => span / s <= 7) || 300;
  for (let t = Math.ceil(o.x0 / step) * step; t <= o.x1; t += step) {
    S('text', { x: X(t), y: h - 4, 'text-anchor': 'middle' }, ax).textContent = o.xFmt ? o.xFmt(t) : t;
  }
  for (const b of o.bands || []) {
    const x1 = X(clamp(b.t1, o.x0, o.x1)), x2 = X(clamp(b.t2, o.x0, o.x1));
    if (x2 > x1) S('rect', { x: x1, y: m.t, width: x2 - x1, height: h - m.t - m.b, fill: b.color, opacity: 0.12 }, svg);
  }
  let lastX = -1e9, row = 0;
  for (const mk of [...(o.markers || [])].sort((a, b) => a.t - b.t)) {
    if (mk.t < o.x0 || mk.t > o.x1) continue;
    const x = X(mk.t);
    S('line', { x1: x, x2: x, y1: m.t, y2: h - m.b, stroke: mk.color, 'stroke-width': 1.5, 'stroke-dasharray': '3 3', opacity: 0.9 }, svg);
    if (!mk.label) continue;
    row = x - lastX < 70 ? (row + 1) % 3 : 0;
    lastX = x;
    S('text', { x: x + 3, y: m.t - 3 + row * 13, fill: mk.color, 'font-size': 12, 'font-family': 'Plex Cond', 'font-weight': 700 }, svg).textContent = mk.label;
  }
  for (const s of o.series) {
    let d = '', pen = false;
    for (const p of s.pts) {
      if (!isNum(p[1]) || p[0] < o.x0 - 2 || p[0] > o.x1 + 2) { pen = false; continue; }
      d += (pen ? 'L' : 'M') + X(p[0]).toFixed(1) + ',' + Yf(p[1]).toFixed(1); pen = true;
    }
    if (d) S('path', { d, fill: 'none', stroke: s.color, 'stroke-width': s.width || 2.2, 'stroke-dasharray': s.dash || null,
                       'stroke-linejoin': 'round', opacity: s.opacity || 1 }, svg);
  }
  if (isNum(o.playhead) && o.playhead >= o.x0 && o.playhead <= o.x1) {
    const x = X(o.playhead);
    S('line', { x1: x, x2: x, y1: m.t - 4, y2: h - m.b, stroke: C.text, 'stroke-width': 1.5 }, svg);
  }
}
function legend(el, items) {
  el.innerHTML = '';
  for (const it of items) el.append(H('span', {}, H('i', { style: { background: it.color } }), it.name));
}

// ---------------------------------------------------------------------------- incidents and the reaction chain
/* An incident is one decision of the app (BLOCK, METER, REROUTE, LINK_DOWN, ...) and what followed it.
 * Every step of a chain is read from recorded data. A step with no data says so. */
function buildIncidents(events, cfg) {
  const out = [], last = {};
  const open = (kind, subject, e) => {
    const inc = { key: `${kind}:${subject}:${e.t}`, kind, subject, t: e.t, ev: e, follow: [] };
    out.push(inc); last[`${kind}:${subject}`] = inc; return inc;
  };
  const attach = (kinds, subject, e) => {
    for (const k of kinds) { const inc = last[`${k}:${subject}`]; if (inc) { inc.follow.push(e); return inc; } }
    return null;
  };
  let lastDown = null;
  for (const e of events) {
    switch (e.event) {
      case 'BLOCK': case 'QUARANTINE': open('ddos', e.subject, e); break;
      case 'UNBLOCK': case 'UNQUARANTINE': attach(['ddos'], e.subject, e); break;
      case 'NORMAL': {
        const inc = last[`spared:${e.subject}`];
        if (inc && e.t - inc.t < 60) inc.follow.push(e); else open('spared', e.subject, e);
        break;
      }
      case 'METER': open('police', e.subject, e); break;
      case 'DECREASE': case 'RELEASE': attach(['police'], e.subject, e); break;
      case 'NO_METER': {
        const inc = last[`nometer:${e.subject}`];
        if (inc && e.t - inc.t < 60) inc.follow.push(e); else open('nometer', e.subject, e);
        break;
      }
      case 'REROUTE': open('te', e.subject, e); break;
      case 'RESTORE': attach(['te', 'repath'], e.subject, e); break;
      case 'LINK_DOWN': {
        const [a, b] = e.subject.split('-'); const k = lkey(a, b);
        if (lastDown && lastDown.subject === k && e.t - lastDown.t < 3) { lastDown.follow.push(e); break; }
        lastDown = open('linkfail', k, e); break;
      }
      case 'REPATH': if (lastDown) lastDown.follow.push(e); last[`repath:${e.subject}`] = lastDown; break;
      case 'LINK_UP': {
        const [a, b] = e.subject.split('-'); const inc = last[`linkfail:${lkey(a, b)}`];
        if (inc && !inc.follow.some(x => x.event === 'LINK_UP')) inc.follow.push(e);
        break;
      }
      case 'OVERRIDE': open('override', e.subject, e); break;
      default: break;
    }
  }
  return out;
}
function incidentLabel(inc) {
  const n = { ddos: inc.ev.event, spared: 'spared', police: 'METER', nometer: 'no meter', te: 'REROUTE',
              linkfail: 'LINK_DOWN', override: inc.ev.detail || 'override', pending: 'watching' }[inc.kind] || inc.kind;
  return `${inc.subject} ${n}`;
}
const INC_COLOR = { ddos: C.ddos, spared: C.monitor, police: C.police, nometer: C.police, te: C.te, linkfail: C.hot, override: C.trust, pending: C.muted };

function avgGoodput(flows, t1, t2) {
  let sum = 0, any = false;
  for (const f of flows) {
    const pts = (f.series || []).filter(p => p[0] > t1 && p[0] <= t2 && isNum(p[1]));
    if (pts.length) { any = true; sum += pts.reduce((a, p) => a + p[1], 0) / pts.length; }
  }
  return any ? sum : null;
}
function jainOf(xs) {
  xs = xs.filter(isNum);
  const s = xs.reduce((a, b) => a + b, 0), q = xs.reduce((a, b) => a + b * b, 0);
  return xs.length && q > 0 ? (s * s) / (xs.length * q) : null;
}

/* ctx: { now, events, flows: [{src,dst,role,kind,rate,pkt,start,end,series}], series(host) -> rows|null,
 *        cfg: {tvc_max, score_block, score_quarantine, te_high, poll}, phaseOff: metrics of the app-off phase,
 *        phaseOn: metrics of this phase, linkCmd(linkKey) -> time it was taken down (operator or experiment) } */
function chainSteps(inc, ctx) {
  const steps = [], cfg = ctx.cfg, now = ctx.now;
  const step = (state, title, detail, t, color) => steps.push({ state, title, detail, t, color });
  const flowsFrom = h => ctx.flows.filter(f => f.src === h && (f.start === undefined || f.start <= (inc.t + 1)));
  const rows = ctx.series(inc.subject);
  const startStep = (h, color) => {
    const fs = flowsFrom(h).sort((a, b) => a.start - b.start);
    const f = fs[fs.length - 1];
    if (f) {
      const pps = f.pps || (f.pkt ? f.rate * 1e6 / 8 / f.pkt : null);
      const what = f.role === 'flood' ? 'floods' : 'sends to';
      step('done', `${h} ${what} ${[...new Set(fs.map(x => x.dst))].join(', ')}`,
           `${f.pkt} B UDP packets, ${f1(f.rate, 1)} Mbit/s offered` + (pps ? ` (about ${fInt(pps)} pkt/s)` : ''), f.start, color);
      return f;
    }
    const first = rows && rows.find(r => r.mbps > 0.1 || r.pps > 50);
    if (first) step('done', `${h} starts sending`, `first seen at ${f1(first.mbps, 2)} Mbit/s, ${fInt(first.pps)} pkt/s (features.csv)`, first.t, color);
    else step('missing', `${h} starts sending`, 'start time not recorded', null, color);
    return null;
  };
  const crossSteps = (h, tStart, police) => {
    if (!rows) { step('missing', 'Rate crosses its adaptive threshold', 'per-round host rates not recorded for this run (no features.csv)', null, C.monitor); return; }
    const after = rows.filter(r => tStart === null || r.t >= tStart - 0.5);
    const over = after.find(r => (r.thr_pps > 0 && r.pps > r.thr_pps) || (r.thr_mbps > 0 && r.mbps > r.thr_mbps));
    if (!over) { step(inc.pending ? 'pending' : 'missing', 'Rate crosses its adaptive threshold', 'not over the threshold yet', null, C.monitor); return; }
    const byPps = over.pps / Math.max(1, over.thr_pps) >= over.mbps / Math.max(1e-6, over.thr_mbps);
    step('done', 'Rate crosses its adaptive threshold',
         byPps ? `${fInt(over.pps)} pkt/s, threshold ${fInt(over.thr_pps)} pkt/s` : `${f1(over.mbps, 2)} Mbit/s, threshold ${f1(over.thr_mbps, 2)} Mbit/s`, over.t, C.monitor);
    const tv = after.find(r => r.t >= over.t && r.tvc >= cfg.tvc_max);
    if (tv) step('done', `TVC reaches ${cfg.tvc_max}`, `over the threshold ${cfg.tvc_max} rounds in a row (${cfg.tvc_max * cfg.poll} s)`, tv.t, C.monitor);
    else if (police && !inc.pending) {
      const cur = after[after.length - 1];
      step('missing', 'Candidate for a meter', `threshold TVC stayed at ${cur ? cur.tvc : 0}. The other trigger is ${cfg.tvc_max} rounds above its fair share of a link at ${Math.round(cfg.te_high * 100)}% or more. That counter is not logged`, null, C.monitor);
    } else {
      const cur = after[after.length - 1];
      step(inc.pending ? 'pending' : 'missing', `TVC reaches ${cfg.tvc_max}`, cur ? `TVC ${cur.tvc} of ${cfg.tvc_max}` : 'no rounds yet', null, C.monitor);
    }
  };
  const effect = (title, flows, tAct, unit = 'Mbit/s', color = C.trust) => {
    const before = avgGoodput(flows, tAct - 6, tAct), after = avgGoodput(flows, tAct + 3, tAct + 9);
    if (before === null && after === null) { step('missing', title, 'no receiver logs for these flows', null, color); return; }
    if (after === null || now < tAct + 9) { step('pending', title, `before: ${fRate(before)} ${unit}, measuring after…`, null, color); return; }
    step('done', title, `${fRate(before)} → ${fRate(after)} ${unit} (receiver, 6 s windows)`, tAct + 6, color);
  };

  if (inc.kind === 'ddos' || inc.kind === 'spared' || (inc.kind === 'pending' && inc.role === 'flood')) {
    const h = inc.subject;
    const f = startStep(h, C.ddos);
    crossSteps(h, f ? f.start : null);
    const scored = inc.kind === 'pending' ? null : inc.ev;
    if (scored) {
      const p = RE_P.exec(scored.detail || ''), why = parseWhy(scored.detail);
      const P = p ? parseFloat(p[1]) : null;
      step('done', `Model scores P = ${P === null ? '?' : P.toFixed(2)}`,
           (why.length ? `top features: ${why.join(', ')}. ` : '') +
           (inc.kind === 'spared' ? `Below ${cfg.score_quarantine}: left alone` : `block at P ≥ ${cfg.score_block}, quarantine at P ≥ ${cfg.score_quarantine}`),
           scored.t, C.monitor);
      if (inc.kind === 'spared') {
        const n = inc.follow.length + 1;
        step('done', `${h} keeps its traffic`, `scored normal ${n} time${n > 1 ? 's' : ''}, no rule installed`, scored.t, C.trust);
        return steps;
      }
      const b = RE_BLOCKAT.exec(scored.detail || '');
      step('done', scored.event === 'BLOCK' ? `BLOCK at ${b ? b[1] : 'the edge'}` : `QUARANTINE ${h}`,
           scored.event === 'BLOCK' ? (b ? `drop rule on ${b[1]} port ${b[2]}, hold ${b[3]} s` : scored.detail) : scored.detail,
           scored.t, scored.event === 'BLOCK' ? C.ddos : C.quar);
      const victims = [...new Set(ctx.flows.filter(x => x.src === h).map(x => x.dst))];
      if (victims.length) {
        const v = victims[0];
        effect(`Flood reaching ${v} falls`, ctx.flows.filter(x => x.dst === v && x.role === 'flood'), scored.t, 'Mbit/s', C.ddos);
        const legit = ctx.flows.filter(x => x.dst === v && x.role !== 'flood');
        if (legit.length) effect(`Normal users of ${v}`, legit, scored.t);
      } else step('missing', 'Effect on the victim', 'no flow of this host in the recorded traffic', null, C.trust);
      const rel = inc.follow.find(x => x.event === 'UNBLOCK' || x.event === 'UNQUARANTINE');
      if (rel) step('done', rel.event, rel.detail, rel.t, C.app);
      else step('pending', 'Release', `after ${cfg.hold} s below ${'0.5'} × threshold`, null, C.app);
    } else {
      step('pending', 'Model scores the host', 'waiting for TVC', null, C.monitor);
      step('pending', 'Decision', '', null, C.ddos);
    }
    return steps;
  }

  if (inc.kind === 'police' || inc.kind === 'nometer' || (inc.kind === 'pending' && inc.role !== 'flood')) {
    const h = inc.subject;
    const f = startStep(h, C.police);
    crossSteps(h, f ? f.start : null, true);
    if (inc.kind === 'pending') { step('pending', 'Fair-share check', 'waiting for TVC', null, C.police); return steps; }
    const e = inc.ev, m = RE_AT.exec(e.detail || '');
    if (inc.kind === 'nometer') {
      step('done', 'No meter', `${e.detail}. No link above ${Math.round(cfg.te_high * 100)}%, so nobody is hurt`, e.t, C.police);
      return steps;
    }
    step('done', `METER ${h}`, e.detail, e.t, C.police);
    const dec = inc.follow.filter(x => x.event === 'DECREASE');
    if (dec.length) {
      const rates = [/meter ([\d.]+)/.exec(e.detail)].concat(dec.map(x => /-> ([\d.]+)/.exec(x.detail))).filter(Boolean).map(x => x[1]);
      step('done', 'AIMD steps the meter down', `${rates.join(' → ')} Mbit/s while the link stays hot (${dec.length} step${dec.length > 1 ? 's' : ''})`, dec[dec.length - 1].t, C.police);
    }
    const fair = ctx.flows.filter(x => x.role === 'main' || x.role === 'legit');     // same flows as measure.py's Jain
    const others = fair.filter(x => x.src !== h);
    const pre = others.map(x => avgGoodput([x], e.t - 6, e.t)), post = others.map(x => avgGoodput([x], e.t + 6, e.t + 14));
    const ja = jainOf(fair.map(x => avgGoodput([x], e.t - 6, e.t))), jb = jainOf(fair.map(x => avgGoodput([x], e.t + 6, e.t + 14)));
    if (now < e.t + 14) step('pending', 'Other users get their share', 'measuring…', null, C.trust);
    else if (ja !== null && jb !== null) {
      const worstA = Math.min(...pre.filter(isNum)), worstB = Math.min(...post.filter(isNum));
      step('done', 'Other users get their share', `Jain of measured goodput ${ja.toFixed(2)} → ${jb.toFixed(2)}` +
           (isFinite(worstA) && isFinite(worstB) ? `, worst other flow ${fRate(worstA)} → ${fRate(worstB)} Mbit/s` : ''), e.t + 10, C.trust);
    } else step('missing', 'Other users get their share', 'no receiver logs for the other flows', null, C.trust);
    const rel = inc.follow.find(x => x.event === 'RELEASE');
    if (rel) step('done', 'RELEASE', rel.detail, rel.t, C.app);
    else step('pending', 'Release', 'when demand stays under the meter', null, C.app);
    return steps;
  }

  if (inc.kind === 'te') {
    const e = inc.ev, [src, dst] = inc.subject.split('>');
    const fs = ctx.flows.filter(x => x.src === src && x.dst === dst);
    const all = ctx.flows.filter(x => x.role !== 'flood');
    if (all.length) {
      const t0 = Math.min(...all.map(x => x.start).filter(isNum));
      step('done', all.length > 1 ? `${all.length} flows cross the core` : '1 flow crosses the core', `${f1(all.reduce((a, x) => a + (x.rate || 0), 0), 0)} Mbit/s offered over ${cfg.fabric_bw || 10} Mbit/s links`, isFinite(t0) ? t0 : null, C.legit);
    }
    const m = RE_AT.exec(e.detail || '');
    if (m) step('done', `Link ${m[1]}-${m[2]} at ${m[3]}%`, `above te_high ${Math.round(cfg.te_high * 100)}% (port counters)`, e.t, C.hot);
    const p = parsePaths(e.detail), mx = /\(max (\d+)%\)/.exec(e.detail || '');
    step('done', `REROUTE ${inc.subject}`, p ? `${p.old ? p.old.join('-') : '?'} → ${p.now.join('-')}` + (mx ? `, new path peaks at ${mx[1]}%` : '') : e.detail, e.t, C.te);
    if (fs.length) effect(`Goodput of ${inc.subject}`, fs, e.t);
    else step('missing', `Goodput of ${inc.subject}`, 'no receiver log for this pair', null, C.trust);
    const rs = inc.follow.find(x => x.event === 'RESTORE');
    if (rs) step('done', 'RESTORE', rs.detail, rs.t, C.app);
    else step('pending', 'Restore', `when the old link would stay under ${Math.round((cfg.te_low || 0.5) * 100)}%`, null, C.app);
    return steps;
  }

  if (inc.kind === 'linkfail') {
    const e = inc.ev, tCmd = ctx.linkCmd ? ctx.linkCmd(inc.subject, e.t) : null;
    if (isNum(tCmd)) step('done', `${inc.subject} taken down`, ctx.linkCmdBy || 'configLinkStatus down', tCmd, C.hot);
    step('done', 'LINK_DOWN seen by the app', isNum(tCmd) ? `${f1(e.t - tCmd, 1)} s after the cut (link gone and port down)` : 'link gone and port down', e.t, C.hot);
    const rp = inc.follow.filter(x => x.event === 'REPATH');
    if (rp.length) step('done', `REPATH ${rp.length} pair${rp.length > 1 ? 's' : ''}`,
                        rp.map(x => `${x.subject} → ${(parsePaths(x.detail) || { now: ['?'] }).now.join('-')}`).join('; '), rp[0].t, C.te);
    else step(ctx.now - e.t < 6 ? 'pending' : 'missing', 'REPATH', 'no pair on the dead link was moved by the app', null, C.te);
    const hit = ctx.flows.filter(f => rp.some(x => x.subject === `${f.src}>${f.dst}`));
    if (hit.length) effect('Goodput of the moved flows', hit, e.t);
    if (ctx.outage) step('done', 'Measured outage (worst flow)', ctx.outage, null, C.ddos);
    const up = inc.follow.find(x => x.event === 'LINK_UP');
    if (up) step('done', 'LINK_UP', 'link back, LLDP sees it again', up.t, C.app);
    return steps;
  }

  if (inc.kind === 'override') {
    step('done', `Operator: ${inc.ev.detail} ${inc.subject}`, 'from the dashboard, through commands.jsonl', inc.ev.t, C.trust);
    return steps;
  }
  return steps;
}

function renderChain(el, incs, selKey, ctx, onSel, opts = {}) {
  el.innerHTML = '';
  el.append(H('h2', {}, 'Why it reacted'));
  if (!incs.length) {
    el.append(H('div', { class: 'empty' }, opts.empty || 'No decision yet. Start traffic and the chain fills in here: trigger, threshold, TVC, model score, action, effect.'));
    return;
  }
  const sel = incs.find(i => i.key === selKey) || incs[incs.length - 1];
  const bar = H('div', { class: 'incidents' });
  for (const inc of incs.slice(-6)) {
    bar.append(H('button', { 'aria-pressed': inc === sel ? 'true' : 'false', onclick: () => onSel(inc.key) },
      H('span', { class: 'k', style: { background: INC_COLOR[inc.kind] || C.muted } }), incidentLabel(inc)));
  }
  el.append(bar);
  const steps = chainSteps(sel, ctx);
  const t0 = (steps.find(s => isNum(s.t)) || {}).t;
  const ol = H('ol', { class: 'steps' });
  const seen = renderChain.seen || (renderChain.seen = new Set());
  for (const s of steps) {
    const id = `${sel.key}|${s.title}|${s.state}`;
    const li = H('li', { class: `${s.state} ${seen.has(id) || s.state !== 'done' ? '' : 'fresh'}`, style: { '--c': s.color || C.muted } },
      H('span', { class: 'dot' }),
      isNum(s.t) && isNum(t0) ? H('span', { class: 't' }, s.t === t0 ? 't = ' + (opts.tFmt ? opts.tFmt(s.t) : '0') : `+${f1(s.t - t0, 1)} s`) :
        H('span', { class: 't' }, s.state === 'pending' ? 'waiting' : s.state === 'missing' ? 'n/a' : ''),
      H('div', { class: 'h' }, s.title), s.detail ? H('div', { class: 'd' }, s.detail) : null);
    seen.add(id);
    ol.append(li);
  }
  el.append(ol);
  return sel;
}

function renderEvents(el, events, { tFmt, selKey, onPick, fresh }) {
  el.innerHTML = '';
  if (!events.length) { el.append(H('div', { class: 'sec sub' }, 'No events yet.')); return; }
  for (const e of [...events].reverse().slice(0, 200)) {
    const row = H('div', { class: 'ev' + (fresh && fresh.has(e) ? ' new' : ''), style: { borderLeftColor: eventColor(e) }, onclick: () => onPick(e) },
      H('div', { class: 't' }, tFmt(e.t)),
      H('div', { class: 'e', style: { color: eventColor(e) } }, e.event, H('span', {}, e.subject)),
      e.detail ? H('div', { class: 'w' }, e.detail) : null);
    el.append(row);
  }
}

function hostPanel(el, name, s, info, { live, why, score, onCmd, mini }) {
  el.innerHTML = '';
  if (!name) { el.append(H('h3', {}, 'Host'), H('div', { class: 'sub' }, 'Click a host on the map to see its rate, threshold, TVC and score.')); return; }
  s = s || {};
  const st = s.status || 'normal';
  el.append(H('div', { class: 'hp-head' }, H('span', { class: 'hp-name' }, name),
    H('span', { class: `hp-status ${st}` }, st), H('span', { class: 'sub' }, info ? `on ${info.edge}, pod ${info.pod}, ${info.role}` : '')));
  const overB = isNum(s.mbps) && isNum(s.thr_mbps) && s.mbps > s.thr_mbps, overP = isNum(s.pps) && isNum(s.thr_pps) && s.pps > s.thr_pps;
  const cell = (v, l, over) => H('div', {}, H('div', { class: 'v' + (over ? ' over' : '') }, v), H('div', { class: 'l' }, l));
  el.append(H('div', { class: 'hp-grid' },
    cell(fRate(s.mbps), `Mbit/s, thr ${fRate(s.thr_mbps)}`, overB),
    cell(fInt(s.pps), `pkt/s, thr ${fInt(s.thr_pps)}`, overP),
    cell(isNum(s.tvc) ? `${s.tvc}` : '–', 'TVC rounds over', s.tvc > 0),
    cell(isNum(score) ? score.toFixed(2) : '–', 'model P(attack)', score >= 0.5),
    cell(isNum(s.meter_mbps) ? f1(s.meter_mbps) : '–', 'meter Mbit/s', false),
    cell(isNum(s.avg_bytes) ? fInt(s.avg_bytes) : '–', 'avg packet B', false)));
  if (why && why.length) el.append(H('div', { class: 'why' }, why.map(w => H('span', {}, w))));
  if (mini) { const c = H('div', { class: 'chart', style: { minHeight: '40px' } }); el.append(c); requestAnimationFrame(() => lineChart(c, mini)); }
  if (live) {
    el.append(H('div', { class: 'hp-btns' },
      H('button', { class: 'chipbtn', onclick: () => onCmd('trust', name), title: 'app.py stops scoring this host and lifts any block' }, 'Trust'),
      H('button', { class: 'chipbtn', onclick: () => onCmd('untrust', name) }, 'Untrust'),
      H('button', { class: 'chipbtn', onclick: () => onCmd('unblock', name) }, 'Unblock')));
  }
}

// ---------------------------------------------------------------------------- header
const header = {
  set(kind, label, path, extra) {
    const el = $('#source'); el.innerHTML = '';
    el.append(H('span', { class: `pill ${kind}` }, label), H('span', { class: 'path', title: path }, path), extra ? H('span', { class: 'sub' }, extra) : null);
  },
};
setInterval(() => { $('#clock').textContent = new Date().toLocaleTimeString('en-GB'); }, 1000);

// ---------------------------------------------------------------------------- LIVE
const live = {
  data: null, topo: null, focus: null, incSel: null, follow: true, deck: 'presets', form: {}, pending: {},
  seenEvents: 0, timer: null, lastKey: '',
};
const liveTopo = new TopoView($('#live-topo'), { onHost: h => { live.focus = h; live.follow = false; renderLive(); pollLive(); } });

async function pollLive() {
  try {
    const d = await api('/api/live' + (live.focus ? `?focus=${live.focus}` : ''));
    live.data = d;
    if (!live.topo || live.needTopo) { live.topo = await api('/api/topology'); live.needTopo = false; }
    if (d.demo && d.demo.cfg && live.topo.k !== d.demo.cfg.k) live.needTopo = true;
    $('#live-dot').classList.toggle('on', d.mode === 'live');
    if (view === 'live') renderLive();
  } catch (e) {
    live.data = { mode: 'none', error: e.message, events: [] };
    if (view === 'live') renderLive();
  }
}

function liveEvents(d) {
  return (d.events || []).map(r => ({ t: parseFloat(r.time), feature: r.feature, event: r.event, subject: r.subject, detail: r.detail }));
}
function liveFlows(d) {
  return ((d.demo && d.demo.flows) || []).map(f => ({ ...f, series: f.series || [] }));
}

function renderLive() {
  const d = live.data || { mode: 'none', events: [] };
  const st = d.state, demo = d.demo, now = d.now || Date.now() / 1000;
  // header
  if (d.mode === 'live') header.set('live', 'LIVE', d.source, `state.json ${f1(d.age, 1)} s old` + (demo && demo.alive ? ', demo driver on' : ''));
  else if (d.mode === 'starting') header.set('live', 'STARTING', d.source, demo ? `${demo.phase}: ${demo.detail}` : '');
  else if (d.mode === 'stale') header.set('stale', 'NOT LIVE', d.source, `newest state.json was written ${fAgo(d.age)} ago. Use Replay for recorded runs`);
  else header.set('none', 'NO LIVE DATA', d.root || '', d.error || 'start ./run.sh demo, or use Replay');
  if (!live.topo) return;
  liveTopo.build(live.topo);
  const cfg = { ...live.topo, ...(demo ? demo.cfg : {}) };
  const isLive = d.mode === 'live';
  const events = isLive || d.mode === 'starting' ? liveEvents(d) : [];
  const flows = isLive || d.mode === 'starting' ? liveFlows(d) : [];
  const hosts = isLive && st ? st.hosts || {} : {};
  // utilisation, undirected
  const util = {};
  if (isLive && st) for (const [k, u] of Object.entries(st.links || {})) {
    const [a, b] = k.split('-'); const kk = lkey(a, b); util[kk] = Math.max(util[kk] || 0, u);
  }
  // links down: the driver's list, plus LINK_DOWN events without a LINK_UP after them
  const down = new Set();
  if (demo && demo.alive) for (const [a, b] of demo.links_down || []) down.add(lkey(a, b));
  else for (const e of events) {
    if (e.event !== 'LINK_DOWN' && e.event !== 'LINK_UP') continue;
    const [a, b] = e.subject.split('-');
    if (e.event === 'LINK_DOWN') down.add(lkey(a, b)); else down.delete(lkey(a, b));
  }
  // paths from installed rules
  const moved = new Set((st && st.moved) || []);
  const blocked = new Set((st && st.blocked) || []);
  const running = flows.filter(f => f.status === 'running');
  const drawn = [];
  const paths = (isLive && demo && demo.alive && demo.paths) || {};      // a stopped driver's paths are not current
  const flowIdx = new Map(running.map((f, i) => [`${f.src}>${f.dst}`, [f, i]]));
  for (const [pair, p] of Object.entries(paths)) {
    const [src, dst] = pair.split('>');
    const hit = flowIdx.get(pair);
    if (!hit && !(p.mbps > 0.3)) continue;
    const f = hit ? hit[0] : { role: 'legit' };
    drawn.push({ src, dst, path: p.path, mbps: hit ? (f.mbps || p.mbps) : p.mbps, color: flowColor(f, hit ? hit[1] : 7),
                 rerouted: moved.has(pair) || p.prio === 40000, blockedAt: blocked.has(src) ? (st.host_at || {})[src] : null });
  }
  for (const [pair, [f, i]] of flowIdx) {
    if (!paths[pair] && blocked.has(f.src)) drawn.push({ src: f.src, dst: f.dst, color: flowColor(f, i), blockedAt: (st.host_at || {})[f.src] || liveTopo.hostInfo[f.src].edge });
  }
  const ghosts = [];
  for (const e of events) if (e.event === 'REROUTE' && now - e.t < 8) {
    const p = parsePaths(e.detail); const [s, t] = e.subject.split('>');
    if (p && p.old) ghosts.push({ path: p.old, src: s, dst: t });
  }
  const flagSw = new Set();
  for (const e of events) if (e.event === 'BLOCK' && blocked.has(e.subject)) { const m = RE_BLOCKAT.exec(e.detail); if (m) flagSw.add(m[1]); }
  const ribbons = flows.filter(f => f.status === 'running' || (f.status === 'ended' && now - f.end < 4))
    .map((f, i) => ({ src: f.src, dst: f.dst, mbps: f.mbps || 0, color: flowColor(f, i) }));
  liveTopo.update({ util: isLive ? util : null, down, flows: drawn, ribbons, hosts, focus: live.focus, ghosts, flagSw });
  // pulses for new events
  if (events.length && live.seenEvents && events.length > live.seenEvents) {
    for (const e of events.slice(live.seenEvents)) liveTopo.pulse(e.subject.includes('-') && !e.subject.includes('>') ? lkey(...e.subject.split('-')) : e.subject, eventColor(e));
  }
  const freshSet = new Set(live.seenEvents ? events.slice(live.seenEvents) : []);
  live.seenEvents = events.length;
  // KPIs
  const lastFlood = [...flows].filter(f => f.role === 'flood' && f.status !== 'ended').sort((a, b) => b.start - a.start)[0];
  const victim = lastFlood ? lastFlood.dst : (running[running.length - 1] || {}).dst;
  const sum = arr => arr.reduce((a, f) => a + (f.mbps || 0), 0);
  const legitIn = running.filter(f => f.dst === victim && f.role !== 'flood'), floodIn = running.filter(f => f.dst === victim && f.role === 'flood');
  let hot = null;
  for (const [k, u] of Object.entries(util)) if (!hot || u > hot[1]) hot = [k, u];
  const nb = (st && st.blocked || []).length, nq = (st && st.quarantined || []).length, nm = Math.max(0, (st && st.policed || []).length - nq);
  if (!isLive) kpis($('#live-kpis'), ['victim goodput', 'flood reaching the victim', 'hottest link', 'mitigated hosts', 'pairs rerouted by te'].map(l => ({ v: '–', l: `${l}: no live data`, cls: 'dim' })));
  else kpis($('#live-kpis'), [
    victim ? { v: fRate(sum(legitIn)), u: 'Mbit/s', l: legitIn.length ? `normal users' goodput at ${victim}` : `no normal users of ${victim} running`, cls: legitIn.length ? '' : 'dim' }
           : { v: fRate(sum(running)), u: 'Mbit/s', l: running.length ? 'goodput of demo flows' : 'no demo traffic running', cls: running.length ? '' : 'dim' },
    { v: victim && floodIn.length ? fRate(sum(floodIn)) : '–', u: victim && floodIn.length ? 'Mbit/s' : '', l: victim && floodIn.length ? `flood reaching ${victim}` : 'no flood running', cls: floodIn.length ? (sum(floodIn) > 0.5 ? 'alert' : 'good') : 'dim' },
    { v: hot ? `${Math.round(hot[1] * 100)}%` : '–', l: hot ? `hottest link ${hot[0]}` : 'link utilisation', cls: hot && hot[1] >= cfg.te_high ? 'warn' : (hot ? '' : 'dim') },
    { v: st ? `${nb + nq + nm}` : '–', l: st ? `${nb} blocked, ${nq} quarantined, ${nm} metered` : 'mitigated hosts', cls: nb + nq ? 'alert' : (st ? '' : 'dim') },
    { v: st ? `${moved.size}` : '–', l: 'pairs rerouted by te', cls: st ? '' : 'dim' },
  ]);
  legend($('#live-legend'), [
    { name: 'link colour = utilisation (ONOS port stats)', color: utilColor(0.85) },
    { name: 'moving dots = path from installed rules', color: C.legit },
    { name: 'rerouted by te', color: C.te },
    { name: 'arcs under hosts = goodput at the receiver', color: C.mid },
  ]);
  $('#live-notice').innerHTML = isLive ? '' : `<b>No live data.</b> ${d.mode === 'stale' ? 'The newest state.json is old, so the map shows nothing as live.' : 'Nothing is running.'} Recorded runs are under Replay.`;
  // incidents and chain
  const incs = buildIncidents(events, cfg);
  for (const f of running) {           // traffic the operator started that the app has not acted on yet
    if (!['flood', 'greedy'].includes(f.kind) || now - f.start > 90) continue;
    if (!incs.some(i => i.subject === f.src && i.t >= f.start - 1)) incs.push({ key: `pending:${f.src}:${f.start}`, kind: 'pending', role: f.role, subject: f.src, t: f.start, ev: null, follow: [], pending: true });
  }
  incs.sort((a, b) => a.t - b.t);
  if (live.follow && incs.length) {
    const newest = incs[incs.length - 1];
    if (live.incSel !== newest.key) { live.incSel = newest.key; if (/^h\d+$/.test(newest.subject) && live.focus !== newest.subject) { live.focus = newest.subject; setTimeout(pollLive, 50); } }
  }
  const hist = (d.history || []).map(r => ({ t: +r.time, pps: +r.pps, mbps: +r.mbps, thr_pps: +r.thr_pps, thr_mbps: +r.thr_mbps, tvc: +r.tvc, status: r.status }));
  const linkLog = (demo && demo.link_log) || [];
  const ctx = {
    now, events, flows, cfg: { ...cfg, te_low: 0.5 },
    series: h => (h === live.focus && hist.length ? hist : null),
    linkCmd: (k, tEv) => { const l = [...linkLog].reverse().find(x => x.state === 'down' && lkey(x.a, x.b) === k && x.t <= tEv + 1); return l ? l.t : null; },
    linkCmdBy: 'operator pressed Fail link (configLinkStatus down)',
  };
  const clock = t => new Date(t * 1000).toLocaleTimeString('en-GB');
  renderChain($('#live-chain'), incs, live.incSel, ctx, k => { live.incSel = k; live.follow = false; const i = incs.find(x => x.key === k); if (i && /^h\d+$/.test(i.subject)) { live.focus = i.subject; pollLive(); } renderLive(); },
              { tFmt: clock, empty: isLive ? undefined : 'Nothing is running. The chain fills in when app.py makes a decision.' });
  const t0 = (events.find(e => e.event === 'START') || events[0] || { t: now }).t;
  renderEvents($('#live-events'), events, {
    tFmt: t => `+${fSec(t - t0)}`, fresh: freshSet,
    onPick: e => {
      live.follow = false;
      const i = [...incs].reverse().find(x => x.subject === e.subject || (x.follow || []).includes(e) || x.ev === e);
      if (i) live.incSel = i.key;
      if (/^h\d+$/.test(e.subject)) live.focus = e.subject;
      renderLive(); pollLive();
    },
  });
  // host panel
  const hs = live.focus ? hosts[live.focus] : null;
  const why = hs && hs.why ? hs.why : [];
  hostPanel($('#live-host'), live.focus, hs, live.focus ? liveTopo.hostInfo[live.focus] : null, {
    live: isLive, why, score: hs ? hs.score : null, onCmd: sendOverride,
    mini: hist.length ? { x0: now - 120, x1: now, series: [{ pts: hist.map(r => [r.t, r.pps]), color: C.mid, width: 2 }, { pts: hist.map(r => [r.t, r.thr_pps]), color: C.muted, dash: '4 3', width: 1.5 }], xFmt: t => `${Math.round(t - now)}s` } : null,
  });
  // charts
  const gp = flows.map((f, i) => ({ name: `${f.kind} ${f.src}>${f.dst}`, color: flowColor(f, i), pts: f.series, dash: f.role === 'flood' ? '5 3' : null }));
  const markers = events.filter(e => ['BLOCK', 'QUARANTINE', 'METER', 'REROUTE', 'REPATH', 'LINK_DOWN', 'UNBLOCK'].includes(e.event) && e.t > now - 120)
    .map(e => ({ t: e.t, color: eventColor(e), label: e.event === 'LINK_DOWN' ? 'link down' : `${e.event} ${e.subject}` }));
  legend($('#live-gp-legend'), gp.slice(0, 10));
  lineChart($('#live-gp'), { x0: now - 120, x1: now, series: gp, markers, xFmt: t => `${Math.round(t - now)} s`,
    empty: demo && demo.alive ? 'Start traffic with the buttons. Each flow\'s receiver reports its goodput every second.' : 'Goodput comes from the demo driver (./run.sh demo).' });
  const probes = (demo && demo.probes) || [];
  legend($('#live-rtt-legend'), probes.map((p, i) => ({ name: `${p.src}>${p.dst}` + (p.lost ? `, ${p.lost} lost` : ''), color: FLOW_TINTS[(i + 2) % 8] })));
  lineChart($('#live-rtt'), { x0: now - 120, x1: now, series: probes.map((p, i) => ({ pts: p.series, color: FLOW_TINTS[(i + 2) % 8] })), markers,
    xFmt: t => `${Math.round(t - now)} s`, empty: 'Start a ping probe (Ping probe, or the TC4 scenario) to see the victim\'s response time.' });
  renderDeck(d, cfg);
}

function fAgo(s) {
  if (!isNum(s)) return '?';
  if (s < 120) return `${Math.round(s)} s`;
  if (s < 7200) return `${Math.round(s / 60)} min`;
  if (s < 172800) return `${Math.round(s / 3600)} h`;
  return `${Math.round(s / 86400)} days`;
}

function kpis(el, items) {
  el.innerHTML = '';
  for (const k of items) el.append(H('div', { class: `kpi ${k.cls || ''}` }, H('div', { class: 'v num' }, k.v, k.u && k.v !== '–' ? H('small', {}, k.u) : null), H('div', { class: 'l', title: k.title || k.l }, k.l)));
}

async function sendOverride(cmd, host) {
  try { await api('/api/override', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cmd, host }) }); toast(`${cmd} ${host} sent to app.py. It shows as OVERRIDE within one round.`); }
  catch (e) { toast(e.message, true); }
}

// ---------------------------------------------------------------------------- live command deck
const DECK = [
  { id: 'presets', label: 'Scenarios', color: C.te },
  { id: 'flood', label: 'DDoS flood', color: C.ddos },
  { id: 'greedy', label: 'Greedy user', color: C.police },
  { id: 'elephants', label: 'Elephant flows', color: C.legit },
  { id: 'legit', label: 'Normal users', color: C.legit },
  { id: 'voip', label: 'VoIP-like host', color: C.trust },
  { id: 'probe', label: 'Ping probe', color: C.monitor },
  { id: 'link', label: 'Link failure', color: C.hot },
];
const hostsOf = s => String(s || '').split(/[\s,;]+/).filter(Boolean);
const pairsOf = s => String(s || '').split(/[\s,;]+/).filter(Boolean).map(p => p.replace('>', ':').split(':'));
function specPairs(spec) { return String(spec || '').split(',').map(x => x.trim().split('@')[0]).filter(Boolean).join(', '); }
function deckDefaults(cfg) {
  return {
    flood: { srcs: 'h11, h15', dst: 'h25', pkt: '64', rate: '4', pps: '', duration: '60', delay: '0' },
    greedy: { src: 'h5', dst: 'h27', rate: '30', duration: '60' },
    elephants: { pairs: specPairs(cfg.te_pairs || 'h1:h25,h2:h26,h3:h29,h4:h30,h9:h27,h10:h31'), rate: '4', duration: '90' },
    legit: { pairs: specPairs(cfg.ddos_legit || 'h17:h25,h18:h25'), rate: '2', duration: '120' },
    voip: { src: 'h21', dst: 'h27', rate: '3', pkt: '120', duration: '60' },
    probe: { src: 'h19', dst: 'h25', duration: '120' },
    link: { link: (cfg.link_fail || 'e1:a2').replace(':', '-') },
  };
}
const PRESETS = [
  { name: 'TC4 flood', what: 'normal users h17, h18 > h25, probe h19 > h25, then h11 + h15 flood h25 after 10 s',
    cmds: [{ action: 'legit', pairs: [['h17', 'h25'], ['h18', 'h25']], rate: 2, duration: 120 }, { action: 'probe', src: 'h19', dst: 'h25', duration: 120 },
           { action: 'flood', srcs: ['h11', 'h15'], dst: 'h25', rate: 4, pkt: 64, duration: 60, delay: 10 }] },
  { name: 'TC1 congestion', what: 'the 6 te pairs at 4 Mbit/s each across the core, probe h5 > h28',
    cmds: [{ action: 'elephants', pairs: 'preset', rate: 4, duration: 90 }, { action: 'probe', src: 'h5', dst: 'h28', duration: 90 }] },
  { name: 'TC2 greedy host', what: 'h5 sends 30 Mbit/s next to small users h6, h7 at 3 Mbit/s, probe h8 > h32',
    cmds: [{ action: 'greedy', src: 'h5', dst: 'h27', rate: 30, duration: 90 }, { action: 'legit', pairs: [['h6', 'h28'], ['h7', 'h31']], rate: 3, duration: 90 },
           { action: 'probe', src: 'h8', dst: 'h32', duration: 90 }] },
  { name: 'TC11 hard floods', what: 'low-rate flood h11 > h25 at 1500 pkt/s, 4-host flood > h26 at 700 pkt/s each, VoIP host h21 > h27',
    cmds: [{ action: 'legit', pairs: [['h17', 'h25'], ['h18', 'h26']], rate: 2, duration: 90 }, { action: 'voip', src: 'h21', dst: 'h27', rate: 3, pkt: 120, duration: 90 },
           { action: 'flood', srcs: ['h11'], dst: 'h25', pps: 1500, pkt: 64, duration: 60, delay: 10 },
           { action: 'flood', srcs: ['h15', 'h16', 'h23', 'h24'], dst: 'h26', pps: 700, pkt: 64, duration: 60, delay: 10 }] },
  { name: 'TC8 link failure', what: 'the 6 te pairs, then e1-a2 goes down 20 s later (this page sends the link command, keep it open)',
    cmds: [{ action: 'elephants', pairs: 'preset', rate: 4, duration: 90 }], later: [20, { action: 'link', a: 'e1', b: 'a2', state: 'down' }] },
];

async function sendDemo(cmd, label) {
  try {
    const r = await api('/api/demo', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cmd) });
    live.pending[r.id] = label || cmd.action;
    setTimeout(pollLive, 300);
    return r;
  } catch (e) { toast(e.message, true, 6000); return null; }
}
function checkResults(demo) {
  for (const r of (demo && demo.results) || []) {
    if (live.pending[r.id]) { toast((r.ok ? '' : 'Refused: ') + r.msg, !r.ok, r.ok ? 3500 : 7000); delete live.pending[r.id]; }
  }
}

function renderDeck(d, cfg) {
  const el = $('#deck'), demo = d.demo;
  checkResults(demo);
  const ready = demo && demo.alive && demo.phase === 'ready';
  const key = `${!!ready}|${live.deck}|${demo ? demo.phase : ''}|${demo && demo.app ? demo.app.running : ''}`;
  if (!live.formDefaults && demo) live.formDefaults = deckDefaults(demo.cfg || {});
  if (!live.formDefaults) live.formDefaults = deckDefaults({});
  if (el.dataset.key !== key) { el.dataset.key = key; buildDeck(el, d, cfg, ready); }
  renderRunning(d);
}
function buildDeck(el, d, cfg, ready) {
  el.innerHTML = '';
  const demo = d.demo;
  if (!demo || !demo.alive) {
    el.append(H('div', { class: 'blocked-msg' }, 'The buttons drive a running Mininet network. Start it with ',
      H('code', {}, './run.sh demo'), ' (ONOS first: ', H('code', {}, 'docker start onos'), '). ',
      demo && demo.phase === 'error' ? `Last demo run ended with an error: ${demo.detail}` : 'Replay works without it.'));
    return;
  }
  if (demo.phase !== 'ready') {
    el.append(H('div', { class: 'blocked-msg' }, `Demo network ${demo.phase}: ${demo.detail}`));
    return;
  }
  const acts = H('div', { class: 'acts', role: 'tablist', 'aria-label': 'Actions' });
  for (const a of DECK) acts.append(H('button', { role: 'tab', 'aria-selected': live.deck === a.id ? 'true' : 'false', style: { '--c': a.color },
    onclick: () => { live.deck = a.id; el.dataset.key = ''; renderLive(); } }, a.label));
  const form = H('div', { class: 'form' });
  const F = live.form[live.deck] = live.form[live.deck] || { ...live.formDefaults[live.deck] };
  const field = (label, k, cls = 'mid', type = 'text', opts) => {
    const inp = opts ? H('select', { onchange: e => { F[k] = e.target.value; } }, opts.map(o => H('option', { value: o, selected: String(F[k]) === String(o) }, o)))
                     : H('input', { class: cls, type, value: F[k] ?? '', oninput: e => { F[k] = e.target.value; }, 'aria-label': label });
    return H('label', { class: 'field' }, label, inp);
  };
  const go = (label, fn, color) => H('button', { class: 'go', style: { '--c': color }, onclick: fn }, label);
  const num = v => (v === '' || v === undefined ? undefined : Number(v));
  const A = live.deck;
  const color = (DECK.find(x => x.id === A) || {}).color;
  if (A === 'presets') {
    form.append(H('div', { class: 'what' }, 'One click starts the traffic of a test case on the live network. Watch the chain on the right.'));
    for (const p of PRESETS) form.append(H('button', { class: 'chipbtn', title: p.what, onclick: async () => {
      for (const c of p.cmds) if (!(await sendDemo(c, `${p.name}: ${c.action}`))) return;
      if (p.later) { toast(`${p.name}: link command in ${p.later[0]} s`); setTimeout(() => sendDemo(p.later[1], `${p.name}: link down`), p.later[0] * 1000); }
    } }, p.name));
    form.append(H('div', { class: 'what' }, PRESETS.map(p => `${p.name}: ${p.what}.`).join(' ')));
  } else if (A === 'flood') {
    form.append(H('div', { class: 'what' }, 'Small UDP packets from one or more hosts at one victim. Leave pkt/s empty to use the rate.'),
      field('From (hosts)', 'srcs', 'wide'), field('Victim', 'dst', 'small'), field('Packet B', 'pkt', '', 'text', ['32', '64', '128', '256', '512', '1470']),
      field('Mbit/s each', 'rate', 'small'), field('pkt/s each', 'pps', 'small'), field('Seconds', 'duration', 'small'), field('Start after s', 'delay', 'small'),
      go('Launch flood', () => sendDemo({ action: 'flood', srcs: hostsOf(F.srcs), dst: F.dst.trim(), pkt: num(F.pkt), duration: num(F.duration), delay: num(F.delay),
        ...(F.pps ? { pps: num(F.pps) } : { rate: num(F.rate) }) }, `flood ${F.srcs} > ${F.dst}`), color));
  } else if (A === 'greedy') {
    form.append(H('div', { class: 'what' }, 'One host far above its fair share. Police meters it when a link it uses runs hot.'),
      field('From', 'src', 'small'), field('To', 'dst', 'small'), field('Mbit/s', 'rate', 'small'), field('Seconds', 'duration', 'small'),
      go('Start greedy user', () => sendDemo({ action: 'greedy', src: F.src.trim(), dst: F.dst.trim(), rate: num(F.rate), duration: num(F.duration) }, `greedy ${F.src}`), color));
  } else if (A === 'elephants' || A === 'legit') {
    form.append(H('div', { class: 'what' }, A === 'elephants' ? 'Large flows that cross the core. te moves the heaviest one off a link above te_high.' : 'Ordinary clients at a modest rate. Their goodput shows whether a defence hurts or helps them.'),
      field('Pairs src:dst', 'pairs', 'wide'), field('Mbit/s each', 'rate', 'small'), field('Seconds', 'duration', 'small'),
      go(A === 'elephants' ? 'Start elephant flows' : 'Start normal users', () => sendDemo({ action: A, pairs: pairsOf(F.pairs), rate: num(F.rate), duration: num(F.duration) }, A), color));
  } else if (A === 'voip') {
    form.append(H('div', { class: 'what' }, 'Legitimate small packets at a high packet rate. The model should leave it alone.'),
      field('From', 'src', 'small'), field('To', 'dst', 'small'), field('Mbit/s', 'rate', 'small'), field('Packet B', 'pkt', 'small'), field('Seconds', 'duration', 'small'),
      go('Start VoIP host', () => sendDemo({ action: 'voip', src: F.src.trim(), dst: F.dst.trim(), rate: num(F.rate), pkt: num(F.pkt), duration: num(F.duration) }, 'voip'), color));
  } else if (A === 'probe') {
    form.append(H('div', { class: 'what' }, `Ping every ${cfg.ping_interval || 0.5} s. Shows the response time a normal client sees.`),
      field('From', 'src', 'small'), field('To', 'dst', 'small'), field('Seconds', 'duration', 'small'),
      go('Start probe', () => sendDemo({ action: 'probe', src: F.src.trim(), dst: F.dst.trim(), duration: num(F.duration) }, 'probe'), color));
  } else if (A === 'link') {
    const fab = (live.topo.links || []).filter(l => l[2] === 'fabric').map(l => `${l[0]}-${l[1]}`);
    form.append(H('div', { class: 'what' }, 'Takes a fabric link down in Mininet (configLinkStatus). te repaths the pairs that used it.'),
      field('Link', 'link', '', 'text', fab),
      go('Fail link', () => { const [a, b] = F.link.split('-'); sendDemo({ action: 'link', a, b, state: 'down' }, `link ${F.link} down`); }, C.hot),
      H('button', { class: 'go ghostbtn', onclick: () => { const [a, b] = F.link.split('-'); sendDemo({ action: 'link', a, b, state: 'up' }, `link ${F.link} up`); } }, 'Restore link'));
  }
  const run = H('div', { class: 'running' }, H('h3', {}, 'Running traffic'), H('div', { class: 'list', id: 'deck-list' }),
    H('div', { class: 'btns' },
      H('button', { class: 'chipbtn', onclick: () => sendDemo({ action: 'stop' }, 'stop all') }, 'Stop all traffic'),
      H('button', { class: 'chipbtn', onclick: () => sendDemo({ action: 'reset' }, 'reset') }, 'Reset network'),
      demo.app && !demo.app.running ? H('button', { class: 'chipbtn', onclick: () => sendDemo({ action: 'restart_app' }, 'restart app') }, 'Restart app.py') : null));
  el.append(acts, form, run);
}
function renderRunning(d) {
  const list = $('#deck-list'); if (!list) return;
  list.innerHTML = '';
  const fl = ((d.demo && d.demo.flows) || []).filter(f => f.status !== 'ended');
  if (!fl.length) { list.append(H('div', { class: 'sub' }, 'Nothing running.')); }
  fl.forEach((f, i) => list.append(H('div', { class: 'row' }, H('i', { style: { background: flowColor(f, i) } }),
    H('span', {}, `${f.kind} ${f.src}>${f.dst}`), H('span', { class: 'num' }, f.status === 'pending' ? 'starting' : `${fRate(f.mbps)} Mbit/s`),
    H('button', { title: 'stop this group', 'aria-label': `stop ${f.kind}`, onclick: () => sendDemo({ action: 'stop', group: f.group }, `stop ${f.kind}`) }, '×'))));
  const ap = d.demo && d.demo.app;
  if (ap && !ap.running) list.append(H('div', { class: 'sub', style: { color: C.hot } }, `app.py is not running (exit ${ap.exit}). See app.log.`));
}

// ---------------------------------------------------------------------------- REPLAY
const rp = { runs: [], data: null, set: 'final', rep: 1, scen: 'ddos', phase: 'after', t: 0, tMax: 60, playing: false, speed: 2,
             focus: null, incSel: null, follow: true, last: 0, chartMode: 'goodput' };
const rpTopo = new TopoView($('#rp-topo'), { onHost: h => { rp.focus = h; rp.follow = false; renderReplay(); } });

async function initReplay() {
  try { rp.runs = await api('/api/runs'); } catch (e) { toast(e.message, true); return; }
  const setSel = $('#rp-set'); setSel.innerHTML = '';
  for (const r of rp.runs) setSel.append(H('option', { value: r.set }, `${r.path} (k=${r.k}, ${r.modes.police} police, ${r.modes.detect} detector)`));
  setSel.value = rp.set;
  setSel.onchange = () => { rp.set = setSel.value; fillReplayPickers(); loadReplay(); };
  $('#rp-rep').onchange = e => { rp.rep = +e.target.value; loadReplay(); };
  $('#rp-scen').onchange = e => { rp.scen = e.target.value; loadReplay(); };
  fillReplayPickers();
  const sp = $('#rp-speed'); sp.innerHTML = '';
  for (const s of [1, 2, 4, 8]) sp.append(H('button', { 'aria-pressed': rp.speed === s ? 'true' : 'false', onclick: () => { rp.speed = s; [...sp.children].forEach(b => b.setAttribute('aria-pressed', b.textContent === `${s}×` ? 'true' : 'false')); } }, `${s}×`));
  const ph = $('#rp-phase'); ph.innerHTML = '';
  for (const [k, l] of [['before', 'Map: app off'], ['after', 'Map: app on']]) ph.append(H('button', { 'aria-pressed': rp.phase === k ? 'true' : 'false', onclick: () => { rp.phase = k; rp.incSel = null; rp.follow = true; [...ph.children].forEach((b, i) => b.setAttribute('aria-pressed', (i === 0) === (k === 'before') ? 'true' : 'false')); renderReplay(); } }, l));
  $('#rp-play').onclick = () => togglePlay();
  $('#rp-scrub').oninput = e => { rp.t = +e.target.value; renderReplay(); };
  await loadReplay();
}
const SCEN_NAMES = { te: 'TC1 te: congestion', police: 'TC2 police: greedy host', 'te+police': 'TC3 te+police', ddos: 'TC4 ddos: 2-host flood',
  'ddos+te': 'TC5 ddos+te', 'ddos+police': 'TC6 ddos+police', 'ddos+te+police': 'TC7 everything at once', linkfail: 'TC8 linkfail: e1-a2 fails',
  burst: 'TC9 burst: heavy and bursty users', hard: 'TC11 hard: low-rate and 4-host floods' };
function fillReplayPickers() {
  const r = rp.runs.find(x => x.set === rp.set) || rp.runs[0];
  if (!r) return;
  rp.set = r.set;
  const rep = $('#rp-rep'); rep.innerHTML = '';
  for (const n of r.reps) rep.append(H('option', { value: n }, `rep${n}`));
  if (!r.reps.includes(rp.rep)) rp.rep = r.reps[0];
  rep.value = rp.rep;
  const sc = $('#rp-scen'); sc.innerHTML = '';
  for (const s of r.scenarios) sc.append(H('option', { value: s }, SCEN_NAMES[s] || s));
  if (!r.scenarios.includes(rp.scen)) rp.scen = r.scenarios.includes('ddos') ? 'ddos' : r.scenarios[0];
  sc.value = rp.scen;
}
async function loadReplay() {
  try {
    rp.data = await api(`/api/replay?set=${encodeURIComponent(rp.set)}&rep=${rp.rep}&scenario=${encodeURIComponent(rp.scen)}`);
  } catch (e) { toast(e.message, true); return; }
  const D = rp.data;
  let mx = 0;
  for (const P of Object.values(D.phases)) {
    mx = Math.max(mx, (P.meta.duration || 40) + 4);
    for (const s of Object.values(P.series)) for (const p of s.pts) mx = Math.max(mx, p[0]);
    for (const e of P.events) mx = Math.max(mx, e.t + 2);
  }
  rp.tMax = Math.ceil(mx);
  rp.tMin = Math.floor(Math.min(0, ...Object.values(D.phases).flatMap(P => P.events.map(e => e.t))));
  const sc = $('#rp-scrub'); sc.min = rp.tMin; sc.max = rp.tMax;
  rp.t = 0; rp.incSel = null; rp.follow = true; rp.focus = null;
  if (!D.phases[rp.phase]) rp.phase = D.phases.after ? 'after' : 'before';
  rpTopo.key = null;
  rpTopo.build(D.topology);
  renderReplay();
}
function togglePlay(force) {
  rp.playing = force === undefined ? !rp.playing : force;
  $('#rp-play').innerHTML = rp.playing ? '&#10074;&#10074;' : '&#9654;';
  $('#rp-play').setAttribute('aria-label', rp.playing ? 'Pause' : 'Play');
  if (rp.playing) {
    if (rp.t >= rp.tMax - 0.1) rp.t = rp.tMin;
    rp.last = performance.now();
    requestAnimationFrame(tick);
  }
}
function tick(now) {
  if (!rp.playing) return;
  const dt = (now - rp.last) / 1000;
  if (dt >= 0.1) {                    // about 10 frames a second is enough and spares the battery
    rp.last = now;
    rp.t = Math.min(rp.tMax, rp.t + dt * rp.speed);
    renderReplay();
    if (rp.t >= rp.tMax) { togglePlay(false); return; }
  }
  requestAnimationFrame(tick);
}

function phaseFlows(P) {
  return (P.meta.flows || []).map((f, i) => ({
    ...f, start: f.offset || 0, end: (f.offset || 0) + (f.length || P.meta.duration), greedy: f.role === 'main' && f.rate >= 10,
    series: (P.series[`${f.src}-${f.dst}`] || { pts: [] }).pts, idx: i,
  }));
}
function hostRows(P, cols) {
  const ix = Object.fromEntries(cols.map((c, i) => [c, i]));
  const by = {};
  for (const r of P.rounds) for (const [h, v] of Object.entries(r.hosts)) {
    (by[h] = by[h] || []).push({ t: r.t, pps: v[ix.pps], mbps: v[ix.mbps], thr_pps: v[ix.thr_pps], thr_mbps: v[ix.thr_mbps], tvc: v[ix.tvc], status: v[ix.status], avg_bytes: v[ix.avg_bytes] });
  }
  return by;
}
function statusFromEvents(events) {
  const st = {};
  for (const e of events) {
    if (!/^h\d+$/.test(e.subject)) continue;
    const s = st[e.subject] = st[e.subject] || {};
    if (e.event === 'BLOCK') s.status = 'blocked';
    else if (e.event === 'QUARANTINE') s.status = 'quarantined';
    else if (e.event === 'METER') { s.status = 'metered'; const m = /meter ([\d.]+)/.exec(e.detail); if (m) s.meter_mbps = +m[1]; }
    else if (e.event === 'DECREASE') { const m = /-> ([\d.]+)/.exec(e.detail); if (m) s.meter_mbps = +m[1]; }
    else if (['UNBLOCK', 'UNQUARANTINE', 'RELEASE'].includes(e.event)) { s.status = 'normal'; s.meter_mbps = null; }
    else if (e.event === 'OVERRIDE' && e.detail === 'trust') s.status = 'trusted';
    const p = RE_P.exec(e.detail || '');
    if (p) { s.score = +p[1]; s.why = parseWhy(e.detail); s.scoreT = e.t; }
  }
  return st;
}
function valueAt(pts, t) {           // receiver goodput of the iperf second that contains t
  for (let i = pts.length - 1; i >= 0; i--) if (pts[i][0] - 1 <= t + 1e-6) return pts[i][0] >= t - 0.5 ? pts[i][1] : null;
  return null;
}
const SCALE_METRICS = [['goodput_total', 'goodput', 'Mbit/s'], ['loss_mean', 'loss', '%'], ['jain', 'Jain', ''], ['ping_ms', 'RTT', 'ms'],
  ['flood_goodput', 'flood at victim', 'Mbit/s'], ['detect_s', 'detection', 's'], ['blocked', 'stopped', ''], ['false_pos', 'false pos', ''],
  ['outage_s', 'outage', 's'], ['repath_s', 'repath', 's'], ['metered', 'metered', ''], ['voip_goodput', 'VoIP', 'Mbit/s'], ['heavy_goodput', 'heavy user', 'Mbit/s']];
function metricLine(el, m) {
  el.innerHTML = '';
  if (!m) return;
  for (const [k, l, u] of SCALE_METRICS) if (m[k] !== undefined && m[k] !== null) el.append(H('span', {}, `${l} `, H('b', {}, `${typeof m[k] === 'number' ? +m[k].toFixed(2) : m[k]}${u ? ' ' + u : ''}`)));
}

function renderReplay() {
  const D = rp.data; if (!D) return;
  const P = D.phases[rp.phase]; if (!P) return;
  const t = rp.t;
  header.set('rec', 'RECORDED', `${P.dir}`, `${new Date(P.meta.t0 * 1000).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}, not live`);
  $('#clock').dataset.mode = 'rec';
  $('#rp-scrub').value = t;
  $('#rp-t').textContent = `t = ${f1(t, 1)} s`;
  const cfg = { ...D.topology, ...D.cfg };
  const evAll = P.events, events = evAll.filter(e => e.t <= t);
  const flows = phaseFlows(P);
  const rows = P.recorded.features ? hostRows(P, P.feature_cols) : null;
  const evSt = statusFromEvents(events);
  const hosts = {};
  for (const name of Object.keys(rpTopo.hosts)) {
    const r = rows && rows[name] ? [...rows[name]].reverse().find(x => x.t <= t) : null;
    const s = { ...(r || {}) };
    const es = evSt[name];
    if (es) { if (!r) s.status = es.status; s.meter_mbps = es.meter_mbps; s.score = es.score; s.why = es.why; }
    if (s.status === 'metered' && !isNum(s.meter_mbps) && es) s.meter_mbps = es.meter_mbps;
    hosts[name] = s;
  }
  // fabric paths that events recorded
  const paths = {};
  for (const e of events) {
    if (e.event === 'REROUTE' || e.event === 'REPATH') { const p = parsePaths(e.detail); if (p) paths[e.subject] = p.now; }
    if (e.event === 'RESTORE') delete paths[e.subject];
  }
  const down = new Set();
  for (const e of events) if (e.event === 'LINK_DOWN' || e.event === 'LINK_UP') { const [a, b] = e.subject.split('-'); if (e.event === 'LINK_DOWN') down.add(lkey(a, b)); else down.delete(lkey(a, b)); }
  if (rp.phase === 'before' && P.meta.link_fail && t >= P.meta.link_fail_at && t < P.meta.duration + 4) { const [a, b] = P.meta.link_fail.split(':'); down.add(lkey(a, b)); }
  const badges = [];
  for (const e of events) if (t - e.t < 6) { const m = RE_AT.exec(e.detail || ''); if (m) badges.push({ link: lkey(m[1], m[2]), text: `${m[3]}%`, color: utilColor(+m[3] / 100, cfg.te_high) }); }
  const ghosts = [];
  for (const e of events) if (e.event === 'REROUTE' && t - e.t < 6) { const p = parsePaths(e.detail); const [s, d] = e.subject.split('>'); if (p && p.old) ghosts.push({ path: p.old, src: s, dst: d }); }
  const active = flows.filter(f => t >= f.start && t <= f.end + 1);
  const drawn = [], ribbons = [];
  const flagSw = new Set();
  for (const f of active) {
    const g = valueAt(f.series, t);
    const color = flowColor(f, f.idx);
    ribbons.push({ src: f.src, dst: f.dst, mbps: g || 0, color });
    const key = `${f.src}>${f.dst}`;
    if (hosts[f.src] && hosts[f.src].status === 'blocked') {
      const be = [...events].reverse().find(e => e.event === 'BLOCK' && e.subject === f.src);
      const m = be ? RE_BLOCKAT.exec(be.detail) : null;
      if (m) flagSw.add(m[1]);
      drawn.push({ src: f.src, dst: f.dst, color, blockedAt: m ? m[1] : rpTopo.hostInfo[f.src].edge, mbps: g });
    } else if (paths[key]) drawn.push({ src: f.src, dst: f.dst, path: paths[key], mbps: g, color, rerouted: true });
  }
  rpTopo.update({ util: null, down, flows: drawn, ribbons, hosts, focus: rp.focus, ghosts, badges, flagSw });
  // pulses when the playhead crosses an event
  if (rp.prevT !== undefined && t > rp.prevT && t - rp.prevT < 3) for (const e of evAll) if (e.t > rp.prevT && e.t <= t) rpTopo.pulse(e.subject.includes('>') || /^h\d+$/.test(e.subject) ? e.subject : lkey(...e.subject.split('-')), eventColor(e));
  rp.prevT = t;
  legend($('#rp-legend'), [
    { name: 'moving dots = path recorded by a REROUTE or REPATH event', color: C.te },
    { name: 'arcs under hosts = goodput at the receiver (iperf log)', color: C.legit },
    { name: 'link % = utilisation the app reported in that event', color: utilColor(0.9) },
  ]);
  $('#rp-notice').innerHTML = `<b>Recorded, not live.</b> Link load was not logged over time. A path shows only where an app event recorded it.${P.recorded.features ? '' : ' No per-host features.csv in this run.'}`;
  // KPIs at t
  const val = fs => { let s = 0, any = false; for (const f of fs) { const v = valueAt(f.series, t); if (isNum(v)) { s += v; any = true; } } return any ? s : null; };
  const measured = active.filter(f => ['main', 'legit'].includes(f.role)), flood = active.filter(f => f.role === 'flood');
  const nb = Object.values(hosts).filter(s => s.status === 'blocked' || s.status === 'quarantined').length;
  const nm = Object.values(hosts).filter(s => s.status === 'metered').length;
  const pingNow = (() => { for (let i = P.ping.length - 1; i >= 0; i--) if (P.ping[i][0] <= t) return P.ping[i][0] > t - 1.5 ? P.ping[i][1] : undefined; return undefined; })();
  kpis($('#rp-kpis'), [
    { v: fRate(val(measured)), u: 'Mbit/s', l: `goodput of ${measured.length} measured flows now`, cls: measured.length ? '' : 'dim' },
    flood.length ? { v: fRate(val(flood)), u: 'Mbit/s', l: `flood reaching ${[...new Set(flood.map(f => f.dst))].join(', ')} now`, cls: (val(flood) || 0) > 0.5 ? 'alert' : 'good' }
                 : { v: pingNow === null ? 'lost' : isNum(pingNow) ? fInt(pingNow) : '–', u: isNum(pingNow) ? 'ms' : '', l: `probe RTT ${P.meta.ping ? P.meta.ping.src + '>' + P.meta.ping.dst : ''} now`, cls: pingNow === null ? 'alert' : '' },
    { v: `${nb + nm}`, l: `${nb} blocked, ${nm} metered now`, cls: nb ? 'alert' : '' },
    { v: `${Object.keys(paths).length}`, l: 'pairs moved by te now', cls: '' },
    { v: isNum(P.metrics.goodput_total) ? f1(P.metrics.goodput_total, 2) : '–', u: 'Mbit/s', l: `steady goodput, ${rp.phase === 'after' ? 'app-on' : 'app-off'} phase`, title: 'mean goodput of the main and legit flows after the settle time, measure.py' },
  ]);
  // incidents
  const incs = buildIncidents(events, cfg);
  if (rp.follow && incs.length) {
    const newest = incs[incs.length - 1];
    if (rp.incSel !== newest.key) { rp.incSel = newest.key; if (/^h\d+$/.test(newest.subject)) rp.focus = newest.subject; }
  }
  const other = D.phases[rp.phase === 'after' ? 'before' : 'after'];
  const ctx = {
    now: t, events, flows, cfg: { ...cfg, te_low: 0.5 },
    series: h => (rows && rows[h] ? rows[h].filter(r => r.t <= t) : null),
    linkCmd: () => (P.meta.link_fail_at ?? null), linkCmdBy: 'experiment.py configLinkStatus down (meta.json link_fail_at)',
    outage: P.metrics.outage_s !== undefined ? (() => {
      const mine = rp.phase === 'after' ? P : other, theirs = rp.phase === 'after' ? other : P;
      let txt = `this repeat: ${mine ? mine.metrics.outage_s : '?'} s with the app, ${theirs ? theirs.metrics.outage_s : '?'} s without`;
      const r = resultRow('linkfail', 'Outage');
      if (r) txt += `. Over all repeats (RESULTS.md): ${r.b} s with the app, ${r.a} s without`;
      return txt;
    })() : null,
  };
  renderChain($('#rp-chain'), incs, rp.incSel, ctx, k => { rp.incSel = k; rp.follow = false; const i = incs.find(x => x.key === k); if (i && /^h\d+$/.test(i.subject)) rp.focus = i.subject; renderReplay(); },
    { tFmt: x => `${f1(x, 1)} s`, empty: rp.phase === 'before' ? 'App off: ONOS reactive forwarding only. No decisions are made in this phase. Switch the map to "app on" to see the reactions.' : (evAll.length ? 'No decision yet at this point of the run. Press play.' : 'This phase recorded no app events.') });
  renderEvents($('#rp-events'), events.filter(e => e.event !== 'START'), {
    tFmt: x => `${f1(x, 1)} s`,
    onPick: e => { rp.follow = false; rp.t = Math.max(rp.t, e.t); const i = [...incs].reverse().find(x => x.ev === e || x.follow.includes(e)); if (i) rp.incSel = i.key; if (/^h\d+$/.test(e.subject)) rp.focus = e.subject; renderReplay(); },
  });
  $('#rp-ev-sub').textContent = rp.phase === 'before' ? 'app off: no app, no events' : `${events.length} of ${evAll.length} events up to the playhead`;
  // host panel
  const hs = rp.focus ? hosts[rp.focus] : null;
  const hr = rows && rp.focus && rows[rp.focus] ? rows[rp.focus] : null;
  hostPanel($('#rp-host'), rp.focus, hs, rp.focus ? rpTopo.hostInfo[rp.focus] : null, {
    live: false, why: hs && hs.why, score: hs && hs.score,
    mini: hr ? { x0: rp.tMin, x1: rp.tMax, playhead: t, series: [{ pts: hr.map(r => [r.t, r.pps]), color: C.mid, width: 2 }, { pts: hr.map(r => [r.t, r.thr_pps]), color: C.muted, dash: '4 3', width: 1.5 }], xFmt: x => `${x}` } : null,
  });
  if (rp.focus && !hr) $('#rp-host').append(H('div', { class: 'sub' }, P.recorded.features ? 'This host sent nothing the app recorded.' : 'Per-round host rates were not recorded in this run (no features.csv).'));
  // before vs after charts, same scale
  let yMax = 0;
  for (const Q of Object.values(D.phases)) for (const s of Object.values(Q.series)) if (s.role !== 'bulk') for (const p of s.pts) yMax = Math.max(yMax, p[1]);
  yMax = niceMax(yMax * 1.05);
  for (const ph of ['before', 'after']) {
    const Q = D.phases[ph], el = $(`#rp-${ph}`);
    if (!Q) { el.innerHTML = ''; el.append(H('div', { class: 'empty' }, 'not recorded')); continue; }
    $(`#rp-${ph}-sub`).textContent = `${Q.dir.split('/').slice(-2).join('/')}, goodput per flow at the receiver, Mbit/s`;
    metricLine($(`#rp-${ph}-m`), Q.metrics);
    const fl = phaseFlows(Q);
    const markers = Q.events.filter(e => ['BLOCK', 'QUARANTINE', 'METER', 'REROUTE', 'REPATH', 'LINK_DOWN'].includes(e.event))
      .map(e => ({ t: e.t, color: eventColor(e), label: e.event === 'REROUTE' || e.event === 'REPATH' ? '' : e.event.replace('LINK_DOWN', 'link down') }));
    if (ph === 'before' && Q.meta.link_fail) markers.push({ t: Q.meta.link_fail_at, color: C.hot, label: 'link down' });
    const fls = fl.filter(f => f.role === 'flood');
    if (fls.length && !markers.some(m => m.label === 'flood')) markers.push({ t: Math.min(...fls.map(f => f.start)), color: C.ddos, label: 'flood starts' });
    lineChart(el, { x0: rp.tMin, x1: rp.tMax, yMax, playhead: t, markers,
      bands: [{ t1: 0, t2: Q.meta.settle || 15, color: C.faint }],
      series: fl.map(f => ({ pts: f.series, color: flowColor(f, f.idx), dash: f.role === 'flood' ? '5 3' : null, width: f.role === 'bulk' ? 1.5 : 2.2, noScale: f.role === 'bulk' })),
      xFmt: x => `${x} s` });
    if (ph === 'after') legend($('#rp-legend2'), fl.map(f => ({ name: `${f.src}>${f.dst} ${f.role === 'main' ? (f.greedy ? 'greedy' : '') : f.role}` + (f.role === 'bulk' ? ` ${f1(f.rate, 0)} Mbit/s, off the scale` : ''), color: flowColor(f, f.idx) })));
  }
}

// ---------------------------------------------------------------------------- RESULTS
const rs = { data: null, sel: 'weak' };
async function initResults() {
  try { rs.data = await api('/api/results'); } catch (e) { toast(e.message, true); return; }
  renderResults();
}
function sectionId(s, i) { return `s${i}`; }
function renderResults() {
  const R = rs.data; if (!R) return;
  header.set('rec', 'RECORDED', R.source, 'tables generated by report_tables.py from the run folders');
  const nav = $('#rnav'); nav.innerHTML = '';
  const items = [{ id: 'weak', b: 'Weak spots', span: `${R.weak.length} found in the tables`, weak: true }];
  let grp = null;
  R.sections.forEach((s, i) => {
    if (!s.tables.length) return;
    const g = (s.group || '').replace(/\s*\([^()]*\)$/, '').replace(/`/g, '');
    items.push({ id: sectionId(s, i), b: s.tc ? `${s.tc}${s.scenario ? ' ' + s.scenario : ''}` : (s.title || s.group).split(':')[0],
                 span: s.name || (s.title || s.group).split(':').slice(1).join(':').trim() || '', grp: g !== grp ? (grp = g) : null });
  });
  for (const it of items) {
    if (it.grp) nav.append(H('div', { class: 'grp' }, it.grp));
    nav.append(H('button', { role: 'tab', class: it.weak ? 'weak' : '', 'aria-selected': rs.sel === it.id ? 'true' : 'false', onclick: () => { rs.sel = it.id; renderResults(); } },
      H('b', {}, it.b), H('span', {}, it.span)));
  }
  rs.items = items;
  const main = $('#rmain'); main.innerHTML = ''; main.scrollTop = 0;
  if (rs.sel === 'weak') return renderWeak(main, R);
  const i = +rs.sel.slice(1), s = R.sections[i];
  main.append(H('h1', {}, s.tc && s.name ? `${s.tc} ${s.name}` : (s.title || s.group).replace(/`/g, '')));
  main.append(H('div', { class: 'src' }, (s.scenario ? `scenario ${s.scenario}, ` : '') + `${R.source}, section "${(s.group || '').replace(/`/g, '')}"`));
  for (const t of s.text) {
    const imp = /^XGBoost feature importance \(gain\):\s*(.*)$/.exec(t);
    if (!imp) { main.append(H('p', { class: 'lede' }, t.replace(/`/g, ''))); continue; }
    const pairs = imp[1].split(',').map(x => x.trim().split(/\s+/)).filter(x => x.length === 2).map(([k, v]) => [k, +v]);
    const mx = Math.max(...pairs.map(p => p[1]), 1);
    const box = H('div', { class: 'imp' }, H('h3', {}, 'What the XGBoost detector looks at (gain, from RESULTS.md)'));
    for (const [k, v] of pairs) box.append(H('div', { class: 'impr' }, H('span', {}, k), H('div', { class: 'impb' }, H('i', { style: { width: `${80 * v / mx}%` } }), H('b', {}, v))));
    main.append(box);
  }
  for (const tb of s.tables) renderTable(main, tb, s);
  if (s.scenario === 'linkfail') main.append(tc8Note());
  const scen = s.scenario;
  if (scen && rp.runs.some(r => r.scenarios.includes(scen))) main.append(H('button', { class: 'chipbtn', onclick: () => { const r = rp.runs.find(x => x.set === (s.group.includes('final_old') ? 'final_old' : 'final') && x.scenarios.includes(scen)) || rp.runs.find(x => x.scenarios.includes(scen)); rp.set = r.set; rp.scen = scen; fillReplayPickers(); loadReplay(); showView('replay'); } }, `Replay ${scen} (rep1)`));
}
function renderTable(main, tb, s) {
  const h = tb.header;
  if (h.length === 3 || (h.length === 4 && tb.metric_col === 1)) {
    const two = h.length === 3 ? [1, 2] : [2, 3];
    const grid = H('div', { class: 'pairs' });
    for (const r of tb.rows) {
      const metric = tb.metric_col === 1 ? `${r[0]}: ${r[1].raw}` : r[0];
      const a = r[two[0]], b = r[two[1]];
      const mx = Math.max(...[a, b].map(c => (c.mean || 0) + (c.std || 0)), 1e-9);
      const bar = (c, label, color) => {
        const tr = H('div', { class: 'track' });
        if (isNum(c.mean)) {
          const w = 72 * c.mean / mx;
          tr.append(H('div', { class: 'fill', style: { width: `${Math.max(w, c.mean > 0 ? 0.6 : 0)}%`, background: color } }));
          if (c.std) { const lo = Math.max(0, c.mean - c.std), hi = c.mean + c.std;
            tr.append(H('div', { class: 'err', style: { left: `${72 * lo / mx}%`, width: `${72 * (hi - lo) / mx}%` } })); }
          tr.append(H('div', { class: 'val', style: { left: `${72 * ((c.mean + (c.std || 0)) / mx)}%` } }, c.raw));
        } else tr.append(H('div', { class: 'val', style: { left: 0, color: C.faint } }, c.raw === '-' ? 'not measured' : c.raw));
        return H('div', { class: 'b' }, H('div', { class: 'lab' }, label), tr);
      };
      const metricName = tb.metric_col === 1 ? r[1].raw : r[0];
      const v = verdictJS(metricName, a, b);
      grid.append(H('div', { class: 'm' }, metric, H('small', {}, DIRECTION_NOTE(metricName))),
        H('div', { class: 'bars' }, bar(a, h[two[0]], C.slate), bar(b, h[two[1]], C.te)),
        H('div', { class: `verdict ${v || 'na'}` }, v === 'better' || v === 'worse' ? `${v} ${sideName(h[two[1]])}` : v === 'same' ? 'same' : 'count'));
    }
    main.append(grid);
    return;
  }
  const isCIC = h.includes('Model P / R / F1');
  const isDet = h[0] === 'Detector';
  const t = H('table', { class: 'rtable' }, H('tr', {}, h.map(x => H('th', {}, x)), isDet ? H('th', {}, 'F1') : null));
  for (const r of tb.rows) {
    const cells = r.slice(1);
    const model = isCIC ? cells[h.indexOf('Model P / R / F1') - 1] : null;
    const miss = model && model.triple && model.triple[1] < 0.1 && r[0] !== '**all**';
    const tr = H('tr', { class: miss ? 'miss' : '' }, H('td', {}, r[0].replace(/\*/g, '')), cells.map(c => H('td', {}, c.raw)));
    if (isDet) { const f = cells[h.indexOf('F1') - 1]; tr.append(H('td', { class: 'bar' }, H('div', { style: { width: `${(f.mean || 0) * 100}%`, background: f.mean > 0.9 ? C.te : C.slate } }))); }
    t.append(tr);
  }
  main.append(t);
  if (isCIC) main.append(H('p', { class: 'lede' }, 'Rows in red: the model trained on our Mininet data misses that attack family (recall under 0.1).'));
}
const sideName = b => b === 'App on' ? 'with the app' : b.startsWith('k=') ? `at ${b}` : `with ${b.toLowerCase()}`;
const LOWER = ['Loss', 'Ping RTT', 'Ping loss', 'Flood reaching', 'Detection', 'False positives', 'Outage', 'Loop round', 'FPR', 'Model FPR'];
const HIGHER = ['Goodput', 'Jain', 'Worst flow', 'Flooders stopped', 'Heavy user', 'VoIP goodput', 'Precision', 'Recall', 'F1'];
const dirOf = m => LOWER.some(p => m.startsWith(p)) ? 'lower' : HIGHER.some(p => m.startsWith(p)) ? 'higher' : null;
const DIRECTION_NOTE = m => ({ lower: 'lower is better', higher: 'higher is better' }[dirOf(m)] || 'a count, no better or worse');
function verdictJS(m, a, b) {          // same rule as dashboard.py verdict()
  const d = dirOf(m);
  if (!d || !isNum(a.mean) || !isNum(b.mean)) return null;
  if (Math.abs(b.mean - a.mean) <= Math.max(0.01, 0.02 * Math.max(Math.abs(a.mean), Math.abs(b.mean)))) return 'same';
  return (b.mean < a.mean) === (d === 'lower') ? 'better' : 'worse';
}
function resultRow(scenario, prefix) {
  const R = rs.data; if (!R) return null;
  const s = R.sections.find(x => x.scenario === scenario && x.tables.length);
  const r = s && s.tables[0].rows.find(x => x[0].startsWith(prefix));
  return r ? { a: r[1].raw, b: r[2].raw } : null;
}
function tc8Note() {
  const o = resultRow('linkfail', 'Outage'), rpth = resultRow('linkfail', 'Repath');
  return H('div', { class: 'note' }, H('b', {}, 'Shown on purpose: the app makes the link-failure outage longer. '),
    o ? `Outage ${o.b} s with the app vs ${o.a} s with plain ONOS forwarding` + (rpth ? `, repath ${rpth.b} s. ` : '. ') : '',
    'The team\'s best guess, not proven (PROJECT_EXPLAINED.md): the reroute rules are permanent, so traffic on them keeps going into the dead link until the next round moves it, while ONOS repairs its own short-lived rules faster. The ± is large over 3 repeats.');
}
function renderWeak(main, R) {
  main.append(H('h1', {}, 'Weak spots'),
    H('p', { class: 'lede' }, 'Every row of RESULTS.md where the app, the new algorithms or the bigger fabric did worse, where a change is smaller than the spread of the 3 repeats, and every attack family the detector missed in the outside check. Found by rule, not picked by hand.'));
  const list = H('div', { class: 'weaklist' });
  for (const w of R.weak) {
    list.append(H('div', { class: 'weak-item' },
      H('div', {}, H('div', { class: 'k' }, w.kind), H('div', { class: 'w' }, w.where.replace(/`/g, ''))),
      H('div', { class: 'mm' }, w.metric),
      H('div', { class: 'ab' }, w.a ? [H('span', {}, w.a_label), w.a, H('span', {}, w.b_label), w.b] : [H('span', {}, w.b_label), w.b])));
  }
  main.append(list);
  main.append(tc8Note());
}

// ---------------------------------------------------------------------------- views and boot
let view = null;
function showView(v) {
  view = v;
  for (const b of document.querySelectorAll('nav.tabs button')) b.setAttribute('aria-selected', b.dataset.view === v ? 'true' : 'false');
  for (const s of document.querySelectorAll('.view')) s.classList.toggle('on', s.id === `view-${v}`);
  if (v !== 'replay') togglePlay(false);
  if (v === 'live') { renderLive(); }
  if (v === 'replay') { if (!rp.runs.length) initReplay(); else renderReplay(); }
  if (v === 'results') { if (!rs.data) initResults(); else renderResults(); }
  try { localStorage.setItem('dcn-view', v); } catch (e) { /* storage may be blocked */ }
}
for (const b of document.querySelectorAll('nav.tabs button')) b.addEventListener('click', () => showView(b.dataset.view));
document.addEventListener('keydown', e => {
  if (e.target.closest('input, select, textarea')) return;
  if (e.key === '1') showView('live'); else if (e.key === '2') showView('replay'); else if (e.key === '3') showView('results');
  else if (view === 'replay' && e.key === ' ') { e.preventDefault(); togglePlay(); }
  else if (view === 'replay' && e.key === 'ArrowRight') { rp.t = Math.min(rp.tMax, rp.t + 1); renderReplay(); }
  else if (view === 'replay' && e.key === 'ArrowLeft') { rp.t = Math.max(rp.tMin, rp.t - 1); renderReplay(); }
  else if (view === 'results' && (e.key === 'ArrowDown' || e.key === 'ArrowUp') && rs.items) {
    e.preventDefault();
    const i = rs.items.findIndex(x => x.id === rs.sel), j = clamp(i + (e.key === 'ArrowDown' ? 1 : -1), 0, rs.items.length - 1);
    rs.sel = rs.items[j].id; renderResults();
  }
});
let resizeT;
addEventListener('resize', () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if (view === 'live') renderLive(); if (view === 'replay') renderReplay(); }, 150); });

(async function boot() {
  await pollLive();
  const q = new URLSearchParams(location.search);
  let saved = null;
  try { saved = localStorage.getItem('dcn-view'); } catch (e) { /* ignore */ }
  const want = q.get('view') || (live.data && ['live', 'starting'].includes(live.data.mode) ? 'live' : (saved && saved !== 'live' ? saved : 'replay'));
  if (q.get('set')) rp.set = q.get('set');
  if (q.get('scenario')) rp.scen = q.get('scenario');
  if (q.get('rep')) rp.rep = +q.get('rep');
  if (q.get('t')) rp.t0q = +q.get('t');
  if (q.get('phase')) rp.phase = q.get('phase');
  if (q.get('section')) rs.sel = q.get('section');
  try { rs.data = await api('/api/results'); } catch (e) { /* the Results view retries */ }
  if (!rp.runs.length) await initReplay();
  if (isNum(rp.t0q)) { rp.t = rp.t0q; }
  showView(want);
  let n = 0;                          // 1 s on the live view, 5 s elsewhere (only the tab dot needs it)
  setInterval(() => { n++; if (document.visibilityState !== 'visible') return; if (view === 'live' || n % 5 === 0) pollLive(); }, 1000);
})();
