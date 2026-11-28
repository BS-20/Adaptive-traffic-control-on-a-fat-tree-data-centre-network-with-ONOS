// A small SVG line chart: several series, time on x, a cursor line and event markers.
import { svg } from "./ui.js";

export function lineChart(container, { series = [], x0 = 0, x1 = 40, yMax, yLabel = "Mbit/s", cursor = null,
                                       markers = [], height = 190, xLabel = "time (s)" } = {}) {
  const W = 640, H = height, m = { l: 40, r: 12, t: 12, b: 28 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const peak = s => Math.max(0, ...s.pts.map(p => p[1] ?? 0));
  const peaks = series.map(peak).sort((a, b) => b - a);
  // one series far above the rest (TC4's 30 Mbit/s bulk trap) would flatten every other line:
  // scale to the others and say so in its legend name
  const offScale = peaks.length > 1 && peaks[0] > 3 * peaks[1] && !yMax ? peaks[0] : null;
  if (offScale) for (const s of series) if (peak(s) === offScale && !s.name.includes("off the scale")) s.name += ` · off the scale, ${offScale.toFixed(0)} Mbit/s`;
  const vals = series.filter(s => peak(s) !== offScale).flatMap(s => s.pts.map(p => p[1]).filter(v => v !== null && v !== undefined));
  const top = yMax || niceMax(Math.max(1, ...vals) * 1.15);
  const X = t => m.l + ((t - x0) / Math.max(1e-6, x1 - x0)) * iw;
  const Yv = v => m.t + ih - (Math.min(v, top) / top) * ih;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${yLabel} over time` });
  const grid = svg("g", { class: "grid" }), axis = svg("g", { class: "axis" });
  for (let i = 0; i <= 4; i++) {
    const v = (top * i) / 4, y = Yv(v);
    grid.append(svg("line", { x1: m.l, x2: W - m.r, y1: y, y2: y }));
    axis.append(svg("text", { x: m.l - 6, y: y + 3.5, "text-anchor": "end" }, fmtTick(v)));
  }
  const step = niceStep((x1 - x0) / 6);
  for (let t = Math.ceil(x0 / step) * step; t <= x1 + 1e-9; t += step) {
    axis.append(svg("text", { x: X(t), y: H - 10, "text-anchor": "middle" }, `${Math.round(t)}`));
  }
  axis.append(svg("text", { x: W - m.r, y: H - 10, "text-anchor": "end" }, xLabel),
              svg("text", { x: m.l, y: m.t - 2, "text-anchor": "start" }, yLabel));
  root.append(grid, axis);
  let row = 0;
  for (const mk of markers) {
    if (mk.t < x0 || mk.t > x1) continue;
    const ly = m.t + 10 + (row++ % 3) * 12;                      // stagger labels so close events stay readable
    root.append(svg("line", { x1: X(mk.t), x2: X(mk.t), y1: m.t, y2: m.t + ih, stroke: mk.color || "#c62828",
                              "stroke-dasharray": "3 3", "stroke-width": 1.2 }),
                svg("text", { x: X(mk.t) + 4, y: ly, fill: mk.color || "#c62828", "font-size": 10.5, "font-weight": 600 }, mk.label));
  }
  for (const s of series) {
    const pts = s.pts.filter(p => p[1] !== null && p[1] !== undefined && p[0] >= x0 - 1 && p[0] <= x1 + 1);
    if (!pts.length) continue;
    root.append(svg("polyline", { points: pts.map(p => `${X(p[0]).toFixed(1)},${Yv(p[1]).toFixed(1)}`).join(" "),
                                  fill: "none", stroke: s.color, "stroke-width": s.width || 2, "stroke-linejoin": "round",
                                  "stroke-dasharray": s.dash || null }, svg("title", {}, s.name)));
  }
  if (cursor !== null && cursor >= x0 && cursor <= x1) {
    root.append(svg("line", { x1: X(cursor), x2: X(cursor), y1: m.t, y2: m.t + ih, stroke: "#1a1c1f", "stroke-width": 1 }));
  }
  container.replaceChildren(root);
}

export function legend(series) {
  const wrap = document.createElement("div");
  wrap.className = "legend";
  for (const s of series) {
    const span = document.createElement("span");
    span.innerHTML = `<i class="ln" style="background:${s.color}"></i>`;
    span.append(s.name);
    wrap.append(span);
  }
  return wrap;
}

function niceMax(v) { const p = Math.pow(10, Math.floor(Math.log10(v))); return Math.ceil(v / p * 2) / 2 * p; }
function niceStep(v) { const p = Math.pow(10, Math.floor(Math.log10(Math.max(v, 1e-6)))); const n = v / p; return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * p; }
function fmtTick(v) { return v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(0) : v.toFixed(1); }
