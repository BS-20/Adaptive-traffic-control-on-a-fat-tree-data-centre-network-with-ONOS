// Network: the live fat-tree. Map in the middle, a control tray on the right, charts and the app's
// decisions below. Everything shown comes from demo.json (the driver) and state.json (app.py).
import { h, post, snack, fmt, icon, field, select, sourceLine, explain, byHost, ROLE_COLOR, ROLE_NAME, clock } from "./ui.js";
import { createMap } from "./topo.js";
import { lineChart, legend } from "./chart.js";

let el, map = null, mapKey = "", picked = null, focusOn = true, store_;

export function mount(root, store) {
  store_ = store;
  el = h("div", { class: "view" });
  root.append(el);
  mapKey = "";
  build(store);
}
export function unmount() { el = null; map = null; mapKey = ""; }

const isUp = s => s.live?.demo?.alive && s.liveTopo;
const ready = s => isUp(s) && s.live.demo.phase === "ready";

function build(store) {
  if (!isUp(store)) {
    el.replaceChildren(
      h("div", { class: "view-head" }, h("div", {}, h("h1", {}, "Network"),
        h("p", {}, "The live fat-tree, as ONOS and our app see it. Nothing is running yet."))),
      h("div", { class: "card", style: { padding: "48px 24px", textAlign: "center" } },
        h("h2", { style: { fontSize: "18px", marginBottom: "8px" } }, "No network is running"),
        h("p", { class: "muted", style: { marginBottom: "18px" } },
          store.facts.onos ? "ONOS is up. Start the k=2 intro network or the k=4 network from Setup."
                           : "Start ONOS first, then a network. Both are buttons in Setup."),
        h("button", { class: "btn filled", onclick: () => (location.hash = "setup") }, "Open Setup"),
        " ", h("button", { class: "btn outlined", onclick: () => (location.hash = "compare") }, "Watch a recorded run instead")));
    mapKey = "";
    return;
  }
  const demo = store.live.demo;
  el.replaceChildren(
    h("div", { class: "view-head" },
      h("div", {}, h("h1", {}, `Network · k=${demo.cfg.k} fat-tree`),
        h("p", {}, `${store.liveTopo.switches.length} switches, ${store.liveTopo.hosts.length} hosts, ${demo.cfg.fabric_bw} Mbit/s fabric links. ` +
                   "Coloured links carry traffic, red ones are above 80 %. Click a host for its numbers.")),
      h("div", { class: "row", id: "phase" })),
    h("div", { class: "netgrid" },
      h("div", {},
        h("div", { class: "card map-card" },
          h("div", { class: "map-tools" },
            h("strong", {}, "Topology"), h("span", { class: "grow" }),
            h("div", { class: "seg", id: "focusSeg" },
              h("button", { "aria-pressed": String(focusOn), onclick: () => setFocus(true) }, "Focus on the test"),
              h("button", { "aria-pressed": String(!focusOn), onclick: () => setFocus(false) }, "Whole network"))),
          h("div", { class: "kpis", id: "kpis" }),
          h("div", { class: "map-wrap", id: "map" }),
          h("div", { class: "legend" },
            leg("var(--c-legit)", "normal traffic"), leg("var(--c-main)", "elephant / bulk"), leg("var(--c-flood)", "flood"),
            leg("var(--c-transfer)", "file transfer"), leg("#d98a00", "link 50-80 %"), leg("#c62828", "link over 80 %"),
            h("span", {}, h("span", { class: "dot", style: { background: "var(--c-flood)" } }), "blocked host"),
            h("span", {}, h("span", { class: "dot", style: { background: "#fff4e2", border: "2px solid var(--c-meter)" } }), "capped by a meter")),
          sourceLine("GET /api/live", `${store.live.demo_dir}/demo.json`, "state.json from controller/app.py", "dashboard/js/topo.js")),
        h("div", { class: "below" },
          h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, "Goodput at the receivers"), h("span", { class: "small muted" }, "last 2 minutes")),
            h("div", { class: "chart card-body", id: "gchart" }), h("div", { id: "gleg" })),
          h("div", { class: "card" }, h("div", { class: "card-head" }, h("h3", {}, "What the app decided"), h("span", { class: "small muted" }, "newest first")),
            h("div", { class: "events", id: "events" })))),
      h("div", { class: "tray", id: "tray" })));
  map = createMap(el.querySelector("#map"), store.liveTopo, { onHost: hh => { picked = hh; renderTray(store_); } });
  mapKey = store.liveTopoKey;
  renderTray(store);
  update(store);
}

function leg(color, text) { return h("span", {}, h("i", { class: "ln", style: { background: color } }), text); }

function setFocus(on) {
  focusOn = on;
  el.querySelectorAll("#focusSeg button").forEach((b, i) => b.setAttribute("aria-pressed", String(i === 0 ? on : !on)));
  applyFocus(store_);
}
function applyFocus(store) {
  if (!map) return;
  const sc = store.live?.demo?.scenario;
  const c = sc && store.cases.find(x => x.key === sc.key);
  let nodes = store.focus || (c && sc.status === "running" ? c.focus : null);
  if (!nodes && store.focusFlows) {            // a file or flood sent from this page: its hosts + the route ONOS uses
    const paths = store.live?.demo?.paths || {};
    nodes = store.focusFlows.flatMap(([a, b]) => [a, b, ...(paths[`${a}>${b}`]?.path || [])]);
  }
  map.focus(focusOn && nodes || null);
}

export function update(store, why) {
  store_ = store;
  if (!el) return;
  if (!isUp(store) || mapKey !== store.liveTopoKey) return build(store);
  if (why === "steps") return;
  const demo = store.live.demo, st = store.live.state || {};
  // phase chips
  const sc = demo.scenario;
  el.querySelector("#phase").replaceChildren(...[
    h("span", { class: `chip ${demo.phase === "ready" ? "ok" : "warn"}` }, demo.phase === "ready" ? "Ready" : `${demo.phase}: ${demo.detail}`),
    h("span", { class: `chip ${demo.app.running ? "info" : "warn"}` }, demo.app.running ? "ONOS + our app" : "ONOS only (app off)"),
    sc && sc.status === "running" ? h("span", { class: "chip info" }, `Running ${caseName(store, sc.key)}`) : null].filter(Boolean));
  // KPIs
  const flows = demo.flows || [];
  const active = flows.filter(f => f.status === "running");
  const flood = active.filter(f => f.role === "flood").reduce((a, f) => a + (f.mbps || 0), 0);
  const blocked = (st.blocked || []).length, metered = (st.policed || []).length;
  el.querySelector("#kpis").replaceChildren(
    kpi(active.length, "flows running"), kpi(fmt(flood, 2), "flood reaching victims, Mbit/s", flood > 0.5 ? "bad" : ""),
    kpi(blocked, "hosts blocked", blocked ? "good" : ""), kpi(metered, "hosts capped by a meter"));
  // map
  const hosts = {};
  const touch = (hh, cls) => ((hosts[hh] ||= { cls: [] }).cls.push(cls));
  const blockedSet = new Set(Object.entries(st.hosts || {}).filter(([, i]) => i.status === "blocked").map(([n]) => n));
  const cut = f => f.role === "flood" && blockedSet.has(f.src);     // flood from a blocked host: dropped at its edge switch
  for (const f of active) {
    if (cut(f)) continue;                                             // no red ring on it, and its victim is not marked for it
    touch(f.src, f.role === "flood" ? "flood" : "active");
    touch(f.dst, f.role === "flood" ? "victim" : "active");
  }
  for (const [name, info] of Object.entries(st.hosts || {})) {
    if (info.status === "blocked") { touch(name, "blocked"); hosts[name].tag = "BLOCKED"; }
    else if (info.status === "quarantined") { touch(name, "metered"); hosts[name].tag = "LIMITED"; hosts[name].tagColor = "#b26a00"; }
    if (info.meter_mbps) { touch(name, "metered"); hosts[name].tag = `CAP ${fmt(info.meter_mbps, 1)}`; hosts[name].tagColor = "#b26a00"; }
  }
  if (picked) touch(picked, "victim");
  const paths = [], arcs = [];
  for (const f of active) {
    const p = demo.paths?.[`${f.src}>${f.dst}`];
    const color = ROLE_COLOR[f.kind] || ROLE_COLOR[f.role] || "#2b5cad";
    if (cut(f)) {                                                      // grey stub to the edge switch, where the drop rule is
      if (p?.path?.length) paths.push({ nodes: [f.src, p.path[0]], color: "#9e9e9e", dash: "3 4", width: 2,
                                        title: `${f.src} is blocked: its packets are dropped at ${p.path[0]}` });
      continue;
    }
    if (p && p.path?.length) paths.push({ nodes: [f.src, ...p.path, f.dst], color, anim: true, width: 2 + Math.min(4, (f.mbps || 1) / 2),
                                          title: `${f.src} > ${f.dst}: ${fmt(f.mbps, 2)} Mbit/s via ${p.path.join(" > ")}` });
    else arcs.push({ src: f.src, dst: f.dst, color, width: 1.5 + Math.min(4, (f.mbps || 0.5) / 2) });
  }
  map.update({ links: st.links || {}, down: (demo.links_down || []).map(l => l.join("-")), hosts, paths, arcs });
  applyFocus(store);
  // chart
  const now = store.live.now;
  const recent = flows.filter(f => f.series?.length && (f.status === "running" || now - f.end < 120)).slice(-10);
  const series = recent.map(f => ({ name: `${f.src} > ${f.dst} (${ROLE_NAME[f.kind] || ROLE_NAME[f.role] || f.role})`,
                                    color: ROLE_COLOR[f.kind] || ROLE_COLOR[f.role], pts: f.series.map(p => [p[0] - now, p[1]]) }));
  const marks = (demo.link_log || []).map(l => ({ t: l.t - now, label: `${l.a}-${l.b} ${l.state}` }));
  for (const e of (st.events || []).slice(-30)) {
    if (["BLOCK", "REROUTE", "REPATH", "METER"].includes(e[2])) marks.push({ t: e[0] - now, label: `${e[2]} ${e[3]}`, color: e[2] === "BLOCK" ? "#c62828" : "#2e7d32" });
  }
  lineChart(el.querySelector("#gchart"), { series, x0: -120, x1: 0, markers: marks.slice(-6), xLabel: "seconds ago" });
  el.querySelector("#gleg").replaceChildren(series.length ? legend(series) : h("div", { class: "legend" }, "No flows yet. Run a test case or send a file from the tray."));
  // events
  const evs = (st.events || []).map(e => ({ t: e[0], feature: e[1], event: e[2], subject: e[3], detail: e[4] }))
    .map(e => [e, explain(e)]).filter(x => x[1]).slice(-60).reverse();
  el.querySelector("#events").replaceChildren(...(evs.length ? evs.map(([e, [what, why]]) =>
    h("div", { class: "ev" }, h("time", {}, `-${Math.max(0, Math.round(now - e.t))}s`), h("span", { class: "what" }, what), h("span", { class: "why" }, why)))
    : [h("div", { class: "card-body muted" }, "No decisions yet. The app logs every block, cap and reroute here, with the reason.")]));
  renderTrayLive(store);
}

function kpi(v, label, cls = "") { return h("div", { class: `kpi ${cls}` }, h("b", {}, String(v)), h("span", {}, label)); }
function caseName(store, key) { const c = store.cases.find(x => x.key === key); return c ? `${c.tc} ${c.title}` : key; }

// ---------- control tray ----------
function panel(title, open, ...body) {
  return h("details", { class: "panel", open: open || null },
    h("summary", {}, title, icon("chev", "chev")), h("div", { class: "pbody" }, ...body));
}
async function send(cmd, ok) {
  try { const r = await post("/api/demo", cmd); snack(ok || `Sent: ${r.cmd.action}`); return r; }
  catch (e) { snack(e.message, true); }
}

function renderTray(store) {
  const tray = el?.querySelector("#tray");
  if (!tray) return;
  const t = store.liveTopo, hostsList = t.hosts.map(x => x.name).sort(byHost);
  const k4 = store.live.demo.cfg.k >= 4;
  const runnable = store.cases.filter(c => c.live);
  const links = t.links.filter(l => l[2] === "fabric").map(l => `${l[0]}-${l[1]}`);

  const caseSel = select(runnable.map(c => [c.key, `${c.tc} · ${c.title}`]), runnable[3]?.key, { id: "caseSel" });
  const caseInfo = h("p", { id: "caseInfo" });
  const showInfo = () => { const c = runnable.find(x => x.key === caseSel.value); caseInfo.textContent = c ? c.setup : ""; };
  caseSel.addEventListener("change", showInfo); showInfo();

  const fFrom = select(hostsList, hostsList[0]), fTo = select(hostsList, hostsList[hostsList.length - 1]);
  const fSize = h("input", { type: "number", min: 1, max: 500, value: 20, step: 1 }), fIn = h("input", { type: "number", min: 0, max: 30, value: 0 });
  const aFrom = select(hostsList, k4 ? "h11" : hostsList[1]), aFrom2 = select([["", "none"], ...hostsList], k4 ? "h15" : "");
  const aTo = select(hostsList, k4 ? "h25" : hostsList[hostsList.length - 1]), aRate = h("input", { type: "number", min: 0.5, max: 8, value: 4, step: 0.5 });
  const lSel = select(links, links[0]);

  tray.replaceChildren(
    h("div", { id: "hostCard" }),
    panel("Controller app", true,
      h("label", { class: "switch" }, h("input", { type: "checkbox", id: "appSw", onchange: e => send({ action: "app", state: e.target.checked ? "on" : "off" }) }),
        h("span", { id: "appTxt" })),
      h("p", {}, "Off: only ONOS's reactive forwarding runs (the 'before' case). On: our app watches every 2 s and acts.")),
    panel("Run a test case", true,
      field("Test case", caseSel), caseInfo,
      h("div", { id: "scState" }),
      h("div", { class: "row" },
        h("button", { class: "btn filled small", disabled: !k4 || null, onclick: () => {
          const c = runnable.find(x => x.key === caseSel.value);
          store.focus = c?.focus || null; store.focusFlows = null;
          send({ action: "scenario", key: caseSel.value }, `Started ${c.tc}: ${c.title}`);
        } }, icon("run"), "Run on this network"),
        h("button", { class: "btn text small", onclick: () => { store.caseKey = caseSel.value; location.hash = "cases"; } }, "Commands")),
      k4 ? null : h("p", {}, "Test cases use hosts h1 to h32, so they need the k=4 network.")),
    panel("Send a file", true,
      h("div", { class: "form" }, field("From", fFrom), field("To", fTo), field("Size (MB)", fSize), field("Start in (s)", fIn)),
      h("button", { class: "btn tonal small", onclick: () => (store.focus = null, store.focusFlows = [[fFrom.value, fTo.value]], applyFocus(store), send({ action: "transfer", src: fFrom.value, dst: fTo.value, size_mb: +fSize.value, delay: +fIn.value },
                                                                 `File ${fSize.value} MB ${fFrom.value} > ${fTo.value} queued`)) }, "Send file"),
      h("div", { class: "list", id: "xfers" })),
    panel("Start a flood (DDoS)", false,
      h("div", { class: "form" }, field("Attacker", aFrom), field("Second attacker", aFrom2), field("Victim", aTo), field("Rate each (Mbit/s)", aRate)),
      h("p", {}, "Small 64-byte UDP packets, like the TC4 flood. Watch the app flag and block the attackers in about 6 s."),
      h("button", { class: "btn danger small", onclick: () => (store.focus = null, store.focusFlows = [aFrom.value, aFrom2.value].filter(Boolean).map(x => [x, aTo.value]), applyFocus(store),
                                                                   send({ action: "flood", srcs: [aFrom.value, aFrom2.value].filter(Boolean), dst: aTo.value, rate: +aRate.value, duration: 60 },
                                                                   "Flood started")) }, "Start flood")),
    panel("Break a link", false,
      field("Fabric link", lSel),
      h("div", { class: "row" },
        h("button", { class: "btn outlined danger small", onclick: () => { const [a, b] = lSel.value.split("-"); store.focus = [a, b]; store.focusFlows = null; applyFocus(store); send({ action: "link", a, b, state: "down" }, `${lSel.value} down`); } }, "Take down"),
        h("button", { class: "btn outlined small", onclick: () => { const [a, b] = lSel.value.split("-"); send({ action: "link", a, b, state: "up" }, `${lSel.value} up`); } }, "Bring up"))),
    h("div", { class: "row" },
      h("button", { class: "btn outlined small", onclick: () => send({ action: "stop" }, "Stopped all traffic") }, icon("stop"), "Stop all traffic"),
      h("button", { class: "btn text small", onclick: () => send({ action: "reset" }, "Traffic stopped, every link up") }, "Reset links")));
  renderTrayLive(store);
}

function renderTrayLive(store) {
  if (!el || !el.querySelector("#tray")) return;
  const demo = store.live.demo, st = store.live.state || {};
  const sw = el.querySelector("#appSw");
  if (sw && document.activeElement !== sw) { sw.checked = !!demo.app.running; }
  const txt = el.querySelector("#appTxt");
  if (txt) txt.textContent = demo.app.running ? "On: ONOS + our app" : "Off: ONOS only";
  const sc = demo.scenario, now = store.live.now;
  const scBox = el.querySelector("#scState");
  if (scBox) scBox.replaceChildren(...(sc ? [
    h("div", { class: "row small" }, h("strong", {}, caseName(store, sc.key)), h("span", { class: "grow" }),
      h("span", { class: "muted" }, sc.status === "running" ? `${clock(now - sc.start)} / ${clock(sc.end - sc.start)}` : sc.status)),
    h("div", { class: "bar" }, h("i", { style: { width: `${Math.min(100, Math.max(0, (now - sc.start) / (sc.end - sc.start) * 100))}%` } })),
    sc.status === "running" ? h("button", { class: "btn text small", onclick: () => send({ action: "stop", group: sc.group }, "Test case stopped") }, "Stop this test") : null,
  ] : []));
  const xf = (demo.flows || []).filter(f => f.kind === "transfer").slice(-5).reverse();
  const xBox = el.querySelector("#xfers");
  if (xBox) xBox.replaceChildren(...xf.map(f => h("div", { class: "item" },
    h("span", { class: "dot", style: { background: "var(--c-transfer)" } }),
    h("span", {}, `${f.src} > ${f.dst} · ${fmt(f.size_mb, 0)} MB`),
    h("span", { class: "muted" }, f.done_s ? `done in ${fmt(f.done_s, 1)} s (${fmt(f.mbps, 1)} Mbit/s)` : f.status === "pending" ? `starts in ${Math.max(0, Math.round(f.start - now))} s`
                                 : f.status === "running" ? `${fmt(f.mbps, 1)} Mbit/s…` : "stopped"))));
  const hc = el.querySelector("#hostCard");
  if (hc) {
    const info = picked && st.hosts?.[picked];
    hc.replaceChildren(...(picked ? [h("div", { class: "panel" }, h("div", { class: "pbody", style: { paddingTop: "12px" } },
      h("div", { class: "row" }, h("strong", {}, `${picked} · 10.0.0.${picked.slice(1)}`), h("span", { class: "grow" }),
        h("button", { class: "btn text small", onclick: () => { picked = null; renderTrayLive(store_); } }, "Close")),
      info ? [
        h("div", { class: "row small" }, chipFor(info.status), info.meter_mbps ? h("span", { class: "chip warn" }, `meter ${fmt(info.meter_mbps, 1)} Mbit/s`) : null),
        h("div", { class: "small" }, `Sending ${fmt(info.mbps, 2)} Mbit/s, ${Math.round(info.pps || 0)} packets/s. Threshold ${fmt(info.thr_mbps, 1)} Mbit/s, ${info.thr_pps} pkt/s.`),
        info.score !== null && info.score !== undefined ? h("div", { class: "small" }, `Flood probability (XGBoost): ${fmt(info.score, 2)}`) : null,
        info.why?.length ? h("div", { class: "small muted" }, `Why: ${info.why.join(", ")}`) : null,
        info.status === "blocked" ? h("button", { class: "btn outlined small", onclick: () => override("unblock", picked) }, "Unblock (engineer override)") : null,
      ] : h("div", { class: "small muted" }, "No numbers yet: the app has not polled this host.")))] : []));
  }
}
function chipFor(s) { return h("span", { class: `chip ${s === "blocked" ? "bad" : s === "quarantined" ? "warn" : "ok"}` }, s || "normal"); }
async function override(cmd, host) {
  try { await post("/api/override", { cmd, host }); snack(`${cmd} ${host} sent to the app`); } catch (e) { snack(e.message, true); }
}
