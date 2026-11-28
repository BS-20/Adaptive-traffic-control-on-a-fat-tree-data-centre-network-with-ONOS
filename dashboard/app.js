// DCN Task 2 dashboard: shell, shared state and polling. Each view lives in js/<view>.js.
import { h, get, icon } from "./js/ui.js";
import * as setup from "./js/setup.js";
import * as network from "./js/network.js";
import * as cases from "./js/cases.js";
import * as compare from "./js/compare.js";
import * as results from "./js/results.js";

const VIEWS = [
  ["setup", "Setup", setup], ["network", "Network", network], ["cases", "Test cases", cases],
  ["compare", "Compare", compare], ["results", "Results", results],
];

// Shared state. Views read it in update(); the pollers below keep it fresh.
export const store = {
  facts: {}, steps: [], local: true, live: null, liveTopo: null, liveTopoKey: "",
  cases: [], runs: [], topo4: null,
  focus: null,          // nodes to zoom into on the Network map (set by "Run live" on a test case)
  compareWith: null,    // scenario key to open in Compare
};
let current = null, currentId = "";
const main = document.getElementById("main");
const rail = document.getElementById("rail");

for (const [id, label] of VIEWS) {
  rail.append(h("button", { "data-view": id, onclick: () => (location.hash = id) },
                h("span", { class: "ind" }, icon(id)), label));
}

export function go(id) { location.hash = id; }

function show() {
  const id = (location.hash || "#setup").slice(1);
  const entry = VIEWS.find(v => v[0] === id) || VIEWS[0];
  if (entry[0] === currentId) return;
  current?.unmount?.();
  currentId = entry[0];
  current = entry[2];
  rail.querySelectorAll("button").forEach(b => b.dataset.view === currentId ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  main.replaceChildren();
  main.scrollTop = 0;
  current.mount(main, store);
}
addEventListener("hashchange", show);

function pill(label, cls, title) {
  return h("span", { class: `pill ${cls}`, title }, h("i"), label);
}
function renderStatus() {
  const f = store.facts, demo = store.live?.demo;
  const net = demo && demo.alive ? demo : null;
  const app = net?.app?.running;
  document.getElementById("status").replaceChildren(...[
    pill(f.onos ? "ONOS up" : "ONOS off", f.onos ? "on" : "", "ONOS REST API on port 8181"),
    pill(net ? `Network k=${net.cfg.k} · ${net.phase}` : "No network", net ? (net.phase === "ready" ? "on" : "warn") : "",
         net ? net.detail : "Start one from Setup"),
    pill(net ? (app ? "App on" : "App off") : "App –", net ? (app ? "on" : "warn") : "", "controller/app.py"),
    f.studio ? pill("Mininet Studio running", "warn", "Stop it before starting a network here") : null,
  ].filter(Boolean));
}

async function pollSteps() {
  try {
    const s = await get("/api/steps");
    store.facts = s.facts; store.steps = s.steps; store.local = s.local;
  } catch { /* the dashboard server restarted; try again */ }
  renderStatus();
  current?.update?.(store, "steps");
}
async function pollLive() {
  try {
    store.live = await get("/api/live");
    const demo = store.live.demo;
    const key = demo && demo.alive ? `${store.live.demo_dir}:${demo.cfg.k}` : "";
    if (key && key !== store.liveTopoKey) {
      store.liveTopo = await get("/api/topology");
      store.liveTopoKey = key;
    } else if (!key) {
      store.liveTopo = null; store.liveTopoKey = "";
    }
  } catch { /* keep the last state */ }
  renderStatus();
  current?.update?.(store, "live");
}

async function boot() {
  [store.cases, store.runs] = await Promise.all([get("/api/testcases"), get("/api/runs")]);
  const any = store.runs.find(r => r.set === "final") || store.runs[0];
  if (any) store.topo4 = (await get(`/api/replay?set=${any.set}&rep=${any.reps[0]}&scenario=${encodeURIComponent(any.scenarios[0])}`)).topology;
  await Promise.all([pollSteps(), pollLive()]);
  show();
  setInterval(pollSteps, 2000);
  setInterval(pollLive, 1000);
}
boot();
