// Compare: the recorded app-off and app-on phases of one test, side by side on one clock.
// Same traffic, same seed; only the controller app differs. Numbers are the recorded ones.
import { h, get, fmt, icon, select, sourceLine, explain, ROLE_COLOR, ROLE_NAME } from "./ui.js";
import { createMap } from "./topo.js";
import { lineChart, legend } from "./chart.js";
import { resTable } from "./results.js";

let el, data = null, t = 0, playing = false, speed = 2, timer = 0, maps = {}, results = null, choice = null;

export function mount(root, store) {
  el = h("div", { class: "view" });
  root.append(el);
  const opts = options(store);
  if (store.compareWith) {
    const want = opts.find(o => o.set === store.compareWith.set && o.scenario === store.compareWith.scenario);
    if (want) choice = { ...want, rep: want.reps[0] };
    store.compareWith = null;
  }
  choice = choice || (opts.find(o => o.scenario === "ddos") ? { ...opts.find(o => o.scenario === "ddos"), rep: 1 } : opts[0] && { ...opts[0], rep: opts[0].reps[0] });
  shell(store, opts);
  load(store);
}
export function unmount() { clearInterval(timer); playing = false; el = null; maps = {}; }
export function update() {}

function options(store) {
  const out = [];
  for (const r of store.runs) {
    for (const sc of r.scenarios) {
      const c = store.cases.find(x => x.key === sc);
      const label = r.set === "k6" ? `TC12 · k=6 fat-tree · ${c ? c.title : sc}` : c ? `${c.tc} · ${c.title}` : sc;
      out.push({ set: r.set, scenario: sc, reps: r.reps, label, order: r.set === "k6" ? 120 : c ? parseInt(c.tc.slice(2), 10) : 99 });
    }
  }
  return out.sort((a, b) => a.order - b.order);
}

function shell(store, opts) {
  const runSel = select(opts.map((o, i) => [i, o.label]), opts.findIndex(o => o.set === choice?.set && o.scenario === choice?.scenario));
  const repSel = select((choice?.reps || [1]).map(r => [r, `repeat ${r}`]), choice?.rep);
  runSel.addEventListener("change", () => { const o = opts[+runSel.value]; choice = { ...o, rep: o.reps[0] }; shell(store, opts); load(store); });
  repSel.addEventListener("change", () => { choice.rep = +repSel.value; load(store); });
  el.replaceChildren(
    h("div", { class: "view-head" },
      h("div", {}, h("h1", {}, "Compare: without and with our app"),
        h("p", {}, "The same recorded traffic twice. Left: ONOS's own forwarding only. Right: ONOS with our controller app. Both sides play on one clock.")),
      h("div", { class: "row" }, h("div", { class: "field", style: { minWidth: "320px" } }, h("label", {}, "Test"), runSel),
                                h("div", { class: "field", style: { width: "130px" } }, h("label", {}, "Run"), repSel))),
    h("div", { class: "card" },
      h("div", { class: "player" },
        h("button", { class: "btn filled small", id: "play", onclick: toggle }, icon("play"), "Play"),
        h("span", { class: "t", id: "clock" }, "0 s"),
        h("input", { type: "range", id: "scrub", min: 0, max: 40, step: 0.1, value: 0, "aria-label": "time in the run",
                     oninput: e => { t = +e.target.value; draw(); } }),
        h("div", { class: "seg" }, [1, 2, 4].map(s => h("button", { "aria-pressed": String(s === speed), onclick: ev => {
          speed = s; ev.target.parentNode.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === ev.target)));
        } }, `${s}×`))))),
    h("div", { class: "duo" }, side("off", "ONOS only", "our app off"), side("on", "ONOS + our app", "our app on")),
    h("div", { class: "below" },
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, "What the app decided (right side)"), h("span", { class: "small muted" }, "up to the play head")),
        h("div", { class: "events", id: "cevents" })),
      h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, "Over all repeats"), h("span", { class: "small muted" }, "mean ± sample std, results/RESULTS.md")),
        h("div", { id: "ctable" }))),
    h("div", { class: "card", style: { marginTop: "16px" } }, h("div", { id: "csource" })));
}

function side(id, title, tag) {
  return h("div", { class: `card side ${id}` },
    h("div", { class: "card-head" }, h("h3", {}, title), h("span", { class: "tag" }, tag)),
    h("div", { class: "kpis", id: `k-${id}` }),
    h("div", { class: "map-wrap", id: `m-${id}` }),
    h("div", { class: "chart card-body", id: `c-${id}` }),
    h("div", { id: `l-${id}` }));
}

async function load(store) {
  if (!choice) return;
  clearInterval(timer); playing = false;
  try {
    [data, results] = await Promise.all([get(`/api/replay?set=${choice.set}&rep=${choice.rep}&scenario=${encodeURIComponent(choice.scenario)}`),
                                         results ? Promise.resolve(results) : get("/api/results")]);
  } catch (e) { el.querySelector("#csource").replaceChildren(h("div", { class: "card-body" }, e.message)); return; }
  if (!el) return;
  const c = store.cases.find(x => x.key === choice.scenario);
  const focusNodes = choice.set === "tc13_hping" || choice.set === "final" ? c?.focus : null;
  for (const id of ["off", "on"]) {
    maps[id] = createMap(el.querySelector(`#m-${id}`), data.topology, { compact: true, showCtrl: false });
    maps[id].focus(focusNodes || hostsOf(data.phases.after));
  }
  const dur = Math.max(...["before", "after"].flatMap(p => Object.values(data.phases[p].series).flatMap(s => s.pts.map(x => x[0]))), data.phases.after.meta.duration);
  el.querySelector("#scrub").max = Math.ceil(dur);
  t = 0;
  kpis();
  table(store, c);
  el.querySelector("#csource").replaceChildren(sourceLine("GET /api/replay", `${data.source}/${choice.scenario}_before`, `${data.source}/${choice.scenario}_after`,
    "iperf and ping logs, events.csv, meta.json"));
  draw();
}

function hostsOf(phase) {
  const s = new Set();
  for (const f of phase.meta.flows) { s.add(f.src); s.add(f.dst); }
  return [...s];
}

function at(pts, time) {
  let v = null;
  for (const p of pts) { if (p[0] <= time + 1e-6) v = p[1]; else break; }
  return v;
}

function status(phase, time) {
  const st = {};
  for (const e of phase.events) {
    if (e.t > time) break;
    if (["BLOCK"].includes(e.event)) st[e.subject] = { cls: ["blocked"], tag: "BLOCKED" };
    else if (e.event === "QUARANTINE") st[e.subject] = { cls: ["metered"], tag: "LIMITED", tagColor: "#b26a00" };
    else if (e.event === "METER" || e.event === "DECREASE") st[e.subject] = { cls: ["metered"], tag: "CAPPED", tagColor: "#b26a00" };
    else if (["UNBLOCK", "RELEASE", "UNQUARANTINE"].includes(e.event)) delete st[e.subject];
  }
  return st;
}

function draw() {
  if (!el || !data) return;
  el.querySelector("#clock").textContent = `${fmt(t, 1)} s`;
  el.querySelector("#scrub").value = t;
  const peakOf = {};                                   // each flow's peak over both phases
  for (const p of ["before", "after"]) for (const [n, sr] of Object.entries(data.phases[p].series))
    peakOf[n] = Math.max(peakOf[n] || 0, ...sr.pts.map(x => x[1] ?? 0));
  const peaks = Object.values(peakOf).sort((a, b) => b - a);
  const big = peaks.length > 1 && peaks[0] > 3 * peaks[1] ? peaks[0] : null;   // TC4's 30 Mbit/s bulk trap
  const top = Math.max(1, ...peaks.filter(v => v !== big));
  const x1 = +el.querySelector("#scrub").max;
  for (const [id, key] of [["off", "before"], ["on", "after"]]) {
    const ph = data.phases[key];
    const hosts = status(ph, t);
    const arcs = [];
    for (const f of ph.meta.flows) {
      const name = `${f.src}-${f.dst}`, s = ph.series[name];
      const g = s ? at(s.pts, t) : null;
      const startsAt = f.offset || 0;
      if (t < startsAt) continue;
      for (const [hh, cls] of [[f.src, f.role === "flood" ? "flood" : "active"], [f.dst, f.role === "flood" ? "victim" : "active"]]) {
        if (!hosts[hh]) hosts[hh] = { cls: [] };
        if (!hosts[hh].cls.includes("blocked")) hosts[hh].cls.push(cls);
      }
      arcs.push({ src: f.src, dst: f.dst, color: ROLE_COLOR[f.role] || "#2b5cad", width: g === null ? 1 : 1 + Math.min(7, g * 1.2),
                  title: `${f.src} > ${f.dst} (${ROLE_NAME[f.role] || f.role}): ${g === null ? "no data" : fmt(g, 2) + " Mbit/s"} at ${fmt(t, 0)} s` });
    }
    const failAt = ph.meta.link_fail_at ?? (data.cfg.link_fail && choice.scenario === "linkfail" ? data.cfg.link_fail_at : null);
    const down = failAt !== null && failAt !== undefined && t >= failAt ? [data.cfg.link_fail.replace(":", "-")] : [];
    maps[id]?.update({ hosts, arcs, down });
    const series = Object.entries(ph.series).map(([n, s]) => {
      const pk = Math.max(0, ...s.pts.map(x => x[1] ?? 0));
      return { name: `${n.replace("-", " > ")} (${ROLE_NAME[s.role] || s.role})` + (big && peakOf[n] === big ? ` · off the scale, ~${big.toFixed(0)} Mbit/s` : ""),
               color: ROLE_COLOR[s.role] || "#2b5cad", pts: s.pts, dash: s.role === "flood" ? "5 3" : null };
    });
    const marks = [];
    const floodStart = Math.min(...ph.meta.flows.filter(f => f.role === "flood").map(f => f.offset || 0));
    if (Number.isFinite(floodStart)) marks.push({ t: floodStart, label: "flood starts" });
    if (down.length || failAt) marks.push({ t: failAt, label: "link fails" });
    for (const e of ph.events) if (["BLOCK", "REROUTE", "REPATH", "METER"].includes(e.event)) marks.push({ t: e.t, label: `${e.event} ${e.subject}`, color: e.event === "BLOCK" ? "#c62828" : "#2e7d32" });
    lineChart(el.querySelector(`#c-${id}`), { series, x0: 0, x1, yMax: top * 1.1, cursor: t, markers: marks.slice(0, 6), height: 200 });
    el.querySelector(`#l-${id}`).replaceChildren(legend(series));
  }
  const evs = data.phases.after.events.filter(e => e.t <= t).map(e => [e, explain(e)]).filter(x => x[1]).reverse();
  el.querySelector("#cevents").replaceChildren(...(evs.length ? evs.map(([e, [what, why]]) =>
    h("div", { class: "ev" }, h("time", {}, `${fmt(e.t, 1)} s`), h("span", { class: "what" }, what), h("span", { class: "why" }, why)))
    : [h("div", { class: "card-body muted" }, "Nothing yet at this point. Press Play.")]));
}

function kpis() {
  const A = data.phases.after.metrics, B = data.phases.before.metrics;
  const has = v => v !== null && v !== undefined;
  const all = [["flood_goodput", "flood at the victim, Mbit/s", 2, "low"], ["detect_s", "detection, s", 2, "low"],
               ["loss_mean", "mean loss, %", 1, "low"], ["jain", "fairness (Jain)", 3, "high"], ["ping_ms", "ping time, ms", 1, "low"],
               ["goodput_total", "goodput, Mbit/s", 2, "high"], ["outage_s", "outage, s", 2, "low"]];
  const differs = ([k]) => has(A[k]) && (!has(B[k]) || Math.abs(A[k] - B[k]) > 1e-9);
  const pick = [...all.filter(differs), ...all.filter(p => has(A[p[0]]) && !differs(p))].slice(0, 4);   // same columns both sides
  for (const [id, m, o] of [["off", B, A], ["on", A, B]]) {
    el.querySelector(`#k-${id}`).replaceChildren(...pick.map(([k, label, d, want]) => {
      const cmp = id === "on" && has(m[k]) && has(o[k]) && Math.abs(m[k] - o[k]) > 1e-9;
      const better = cmp && (want === "low" ? m[k] < o[k] : m[k] > o[k]);
      return h("div", { class: `kpi ${cmp ? (better ? "good" : "bad") : ""}` }, h("b", {}, has(m[k]) ? fmt(m[k], d) : "–"), h("span", {}, label));
    }));
  }
}

function table(store, c) {
  const box = el.querySelector("#ctable");
  const sec = results?.sections.find(s => s.scenario === choice.scenario && s.tc === c?.tc) ||
              results?.sections.find(s => c && s.tc === c.tc);
  if (!sec || !sec.tables.length || choice.set === "k6") {
    box.replaceChildren(h("div", { class: "card-body muted" }, choice.set === "k6" ? "TC12 compares k=4 with k=6 (both app on). See Results." : "No repeat table for this test."));
    return;
  }
  box.replaceChildren(resTable(sec.tables[0]));
}

function toggle() {
  playing = !playing;
  const b = el.querySelector("#play");
  b.replaceChildren(icon(playing ? "pause" : "play"), playing ? "Pause" : "Play");
  clearInterval(timer);
  if (!playing) return;
  const max = +el.querySelector("#scrub").max;
  if (t >= max) t = 0;
  timer = setInterval(() => {
    t = Math.min(max, t + 0.1 * speed);
    draw();
    if (t >= max) toggle();
  }, 100);
}
