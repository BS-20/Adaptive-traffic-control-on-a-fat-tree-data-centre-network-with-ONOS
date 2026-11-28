// The fat-tree map. Drawn once from /api/topology, then updated in place: link load, links down,
// host roles and status, real ONOS paths (live) or host-to-host arcs (recorded runs), focus zoom.
import { svg, byHost } from "./ui.js";

const W = 1200;
const Y = { ctrl: 26, c: 92, a: 206, e: 300, h: 392 };

export function layout(t) {
  const hosts = [...t.hosts].sort((a, b) => byHost(a.name, b.name));
  const slot = (W - 40) / hosts.length;
  const pos = {};
  hosts.forEach((hh, i) => (pos[hh.name] = [20 + (i + 0.5) * slot, Y.h + (hosts.length > 16 && i % 2 ? 0 : 0)]));
  const edges = t.switches.filter(s => s.kind === "e");
  for (const e of edges) {
    const xs = hosts.filter(hh => hh.edge === e.name).map(hh => pos[hh.name][0]);
    pos[e.name] = [xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length), Y.e];
  }
  const pods = [...new Set(t.switches.filter(s => s.pod).map(s => s.pod))];
  const podSpan = {};
  for (const p of pods) {
    const xs = edges.filter(e => e.pod === p).flatMap(e => hosts.filter(hh => hh.edge === e.name).map(hh => pos[hh.name][0]));
    podSpan[p] = [Math.min(...xs) - slot / 2, Math.max(...xs) + slot / 2];
    const aggs = t.switches.filter(s => s.kind === "a" && s.pod === p);
    const [lo, hi] = podSpan[p];
    aggs.forEach((a, i) => (pos[a.name] = [lo + (i + 0.5) * (hi - lo) / aggs.length, Y.a]));
  }
  const cores = t.switches.filter(s => s.kind === "c");
  cores.forEach((c, i) => (pos[c.name] = [W / 2 + (i - (cores.length - 1) / 2) * Math.min(220, (W - 200) / Math.max(1, cores.length)), Y.c]));
  return { pos, podSpan, hosts };
}

const linkKey = (a, b) => [a, b].sort().join("-");

export function createMap(container, topo, { onHost, compact = false, showCtrl = true } = {}) {
  const L = layout(topo);
  const height = compact ? 480 : 470;
  const root = svg("svg", { class: "topo", viewBox: `0 0 ${W} ${height}`, role: "img",
                            "aria-label": `k=${topo.k} fat-tree, ${topo.switches.length} switches, ${topo.hosts.length} hosts` });
  const gPods = svg("g"), gLinks = svg("g"), gArcs = svg("g"), gPaths = svg("g"), gNodes = svg("g"), gTags = svg("g");
  root.append(gPods, gLinks, gArcs, gPaths, gNodes, gTags);

  if (showCtrl) {
    const cx = W / 2;
    gPods.append(svg("line", { class: "ofline", x1: cx, y1: Y.ctrl + 12, x2: cx, y2: Y.c - 16 }),
                 svg("text", { class: "pod-label", x: cx + 8, y: Y.ctrl + 36, "text-anchor": "start" },
                     `OpenFlow 1.3 to all ${topo.switches.length} switches`),
                 svg("g", { class: "ctrl" }, svg("rect", { x: cx - 58, y: Y.ctrl - 12, width: 116, height: 24, rx: 5 }),
                     svg("text", { x: cx, y: Y.ctrl }, "ONOS + our app")));
  }
  for (const [p, [lo, hi]] of Object.entries(L.podSpan)) {
    gPods.append(svg("rect", { x: lo + 2, y: Y.a - 26, width: hi - lo - 4, height: Y.h - Y.a + 52, rx: 10,
                               fill: "none", stroke: "#e3e6ea", "stroke-dasharray": "4 4" }),
                 svg("text", { class: "pod-label", x: (lo + hi) / 2, y: Y.h + 40 }, `pod ${p}`));
  }

  const linkEls = {};
  for (const [a, b, kind] of topo.links) {
    if (!L.pos[a] || !L.pos[b]) continue;
    const [x1, y1] = L.pos[a], [x2, y2] = L.pos[b];
    const el = svg("line", { class: kind === "fabric" ? "link" : "hlink", x1, y1, x2, y2, "data-a": a, "data-b": b });
    el.append(svg("title", {}, `${a}-${b}`));
    gLinks.append(el);
    linkEls[linkKey(a, b)] = el;
  }
  const nodeEls = {};
  for (const s of topo.switches) {
    const [x, y] = L.pos[s.name];
    const g = svg("g", { class: `sw ${s.kind === "c" ? "core" : ""}`, transform: `translate(${x},${y})` },
                  svg("rect", { x: -19, y: -11, width: 38, height: 22, rx: 5 }), svg("text", {}, s.name),
                  svg("title", {}, `${s.name}: ${{ c: "core", a: "aggregation", e: "edge" }[s.kind]} switch`));
    gNodes.append(g);
    nodeEls[s.name] = g;
  }
  for (const hh of L.hosts) {
    const [x, y] = L.pos[hh.name];
    const g = svg("g", { class: "host", transform: `translate(${x},${y})`, style: onHost ? "cursor:pointer" : null },
                  svg("circle", { r: 8 }), svg("text", { y: 22 }, hh.name),
                  svg("title", {}, `${hh.name}  10.0.0.${hh.name.slice(1)}  on ${hh.edge}`));
    if (onHost) g.addEventListener("click", () => onHost(hh.name));
    gNodes.append(g);
    nodeEls[hh.name] = g;
  }

  let view = [0, 0, W, height], target = view, raf = 0;
  function animateView() {
    cancelAnimationFrame(raf);
    const from = view.slice(), t0 = performance.now();
    const step = now => {
      const k = Math.min(1, (now - t0) / 450), e = 1 - Math.pow(1 - k, 3);
      view = from.map((v, i) => v + (target[i] - v) * e);
      root.setAttribute("viewBox", view.map(v => v.toFixed(1)).join(" "));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  }

  function pathD(nodes) {
    const pts = nodes.map(n => L.pos[n]).filter(Boolean);
    return pts.length > 1 ? "M" + pts.map(p => p.map(v => v.toFixed(1)).join(",")).join("L") : "";
  }

  const api = {
    root, layout: L,
    focus(nodes) {
      const set = new Set(nodes || []);
      const on = set.size > 0;
      for (const [n, el] of Object.entries(nodeEls)) el.classList.toggle("dim", on && !set.has(n));
      for (const el of Object.values(linkEls)) {
        el.classList.toggle("dim", on && !(set.has(el.dataset.a) && set.has(el.dataset.b)));
      }
      if (!on) { target = [0, 0, W, height]; animateView(); return; }
      const pts = [...set].map(n => L.pos[n]).filter(Boolean);
      const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
      let x0 = Math.min(...xs) - 50, x1 = Math.max(...xs) + 50;
      const y0 = Math.min(Y.ctrl - 20, Math.min(...ys) - 40), y1 = height;
      const minW = (y1 - y0) * W / height;               // keep the aspect ratio of the full map
      if (x1 - x0 < minW) { const c = (x0 + x1) / 2; x0 = c - minW / 2; x1 = c + minW / 2; }
      target = [x0, y0, x1 - x0, (x1 - x0) * height / W];
      animateView();
    },
    // links: {"a-b": utilisation 0..1}, down: ["a-b"], hosts: {h: {cls: [...], tag, tagColor}},
    // paths: [{nodes, color, anim, width}], arcs: [{src, dst, color, width}]
    update({ links = {}, down = [], hosts = {}, paths = [], arcs = [] } = {}) {
      const util = {};
      for (const [k, u] of Object.entries(links)) {
        const [a, b] = k.split("-");
        const key = linkKey(a, b);
        util[key] = Math.max(util[key] || 0, u || 0);
      }
      const downSet = new Set(down.map(d => linkKey(...d.split("-"))));
      for (const [key, el] of Object.entries(linkEls)) {
        if (!el.classList.contains("link")) continue;
        const u = util[key] || 0;
        el.classList.toggle("down", downSet.has(key));
        el.style.stroke = downSet.has(key) ? "" : u >= 0.8 ? "#c62828" : u >= 0.5 ? "#d98a00" : u > 0.05 ? "#2b5cad" : "";
        el.style.strokeWidth = downSet.has(key) ? "" : (1.4 + Math.min(u, 1.2) * 4).toFixed(2);
        el.querySelector("title").textContent = `${key}: ${Math.round(u * 100)} % of capacity` + (downSet.has(key) ? " (down)" : "");
      }
      gTags.replaceChildren();
      for (const hh of L.hosts) {
        const el = nodeEls[hh.name], st = hosts[hh.name] || {};
        el.setAttribute("class", ["host", ...(st.cls || []), el.classList.contains("dim") ? "dim" : ""].join(" "));
        if (st.tag) {
          const [x, y] = L.pos[hh.name], w = 8 + st.tag.length * 6.2;
          gTags.append(svg("g", { class: "tagbox", transform: `translate(${x},${y - 22})` },
                           svg("rect", { x: -w / 2, y: -8, width: w, height: 16, fill: st.tagColor || "#c62828" }),
                           svg("text", {}, st.tag)));
        }
      }
      gPaths.replaceChildren(...paths.map(p => {
        const d = pathD(p.nodes);
        return d ? svg("path", { class: "path" + (p.anim ? " anim" : ""), d, stroke: p.color,   // style: CSS .path would override attributes
                                 style: `stroke-width:${p.width || 3}px` + (p.dash ? `;stroke-dasharray:${p.dash}` : "") + (p.opacity != null ? `;opacity:${p.opacity}` : "") },
                       svg("title", {}, p.title || p.nodes.join(" > "))) : null;
      }).filter(Boolean));
      gArcs.replaceChildren(...arcs.map(a => {
        const p1 = L.pos[a.src], p2 = L.pos[a.dst];
        if (!p1 || !p2) return null;
        const mx = (p1[0] + p2[0]) / 2, dy = 28 + Math.abs(p2[0] - p1[0]) * 0.12;
        return svg("path", { class: "arc", d: `M${p1[0]},${p1[1] + 10} Q${mx},${p1[1] + 10 + dy} ${p2[0]},${p2[1] + 10}`,
                             stroke: a.color, "stroke-width": a.width || 2 }, svg("title", {}, a.title || `${a.src} > ${a.dst}`));
      }).filter(Boolean));
    },
  };
  container.replaceChildren(root);
  return api;
}
