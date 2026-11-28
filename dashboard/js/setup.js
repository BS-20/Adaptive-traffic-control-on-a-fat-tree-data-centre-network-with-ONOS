// Setup: the viva steps in order. Left: the stepper. Right: what the step does, the exact commands
// it runs, a Run button, and its output tailed like a terminal.
import { h, get, post, snack, icon, sourceLine } from "./ui.js";

let el, store_, selected = null, termId = null, tailTimer = 0, lastSig = "";

export function mount(root, store) {
  el = h("div", { class: "view" },
    h("div", { class: "view-head" }, h("div", {},
      h("h1", {}, "Setup"),
      h("p", {}, "Run these in order. Each button runs the commands shown next to it on this machine, and the output appears below. Optional steps can be skipped."))),
    h("div", { class: "setup" },
      h("div", { class: "card stepper", id: "stepper" }),
      h("div", { class: "card step-detail", id: "detail" })));
  root.append(el);
  selected = selected || firstOpen(store.steps);
  update(store);
}

export function unmount() { clearInterval(tailTimer); tailTimer = 0; termId = null; el = null; }

function firstOpen(steps) {
  const s = steps.find(x => x.state.status !== "done" && !x.optional) || steps[0];
  return s ? s.id : null;
}

export function update(store, why) {
  if (!el) return;
  store_ = store;
  const steps = store.steps;
  if (!steps.length) return;
  const sig = JSON.stringify(steps.map(s => [s.id, s.state.status, s.blocked])) + selected + JSON.stringify(store.facts);
  if (sig === lastSig && why) return;          // nothing changed: keep the DOM (and the text selection)
  lastSig = sig;
  renderStepper(store);
  renderDetail(store);
}

function statusMark(s, i) {
  const st = s.state.status;
  if (st === "running") return h("span", { class: "num" }, h("span", { class: "spin" }));
  if (st === "done") return h("span", { class: "num" }, icon("check"));
  if (st === "failed") return h("span", { class: "num" }, icon("x"));
  return h("span", { class: "num" }, String(i + 1));
}

function renderStepper(store) {
  const box = el.querySelector("#stepper");
  const kids = [];
  let group = "";
  store.steps.forEach((s, i) => {
    if (s.group !== group) { group = s.group; kids.push(h("div", { class: "group" }, group)); }
    const sub = { running: "running…", done: s.state.note || "done", failed: `failed (exit ${s.state.rc})`, idle: s.blocked ? "not now" : "" }[s.state.status];
    kids.push(h("button", { class: `step ${s.state.status}`, "aria-current": s.id === selected ? "step" : null,
                            onclick: () => { selected = s.id; lastSig = ""; update(store); } },
      statusMark(s, i),
      h("span", {}, h("div", { class: "t" }, s.title), sub ? h("div", { class: "s" }, sub) : null),
      s.optional ? h("span", { class: "opt" }, "optional") : h("span")));
  });
  box.replaceChildren(...kids);
}

function cmdBlock(lines) {
  return h("pre", { class: "cmd" }, lines.map((l, i) => [i ? "\n" : "",
    l.trim().startsWith("#") ? h("span", { class: "c" }, l) : l.startsWith("http") ? l : ["$ ", l]]));
}

function codeBlock(lines) {           // the bash a step's command runs, shown as-is
  return h("pre", { class: "cmd" }, lines.map((l, i) => [i ? "\n" : "",
    l.trim().startsWith("#") ? h("span", { class: "c" }, l) : l]));
}

function renderDetail(store) {
  const s = store.steps.find(x => x.id === selected);
  const box = el.querySelector("#detail");
  if (!s) return box.replaceChildren();
  const st = s.state.status, idx = store.steps.indexOf(s);
  const next = store.steps[idx + 1];
  const running = st === "running";
  const isOpen = s.kind === "open";
  const actions = h("div", { class: "row" },
    isOpen
      ? h("button", { class: "btn filled", onclick: () => run(s) }, icon("open"), "Open")
      : h("button", { class: "btn filled", disabled: running || !!s.blocked || !store.local || null, onclick: () => run(s) },
          icon("run"), st === "done" || st === "failed" ? "Run again" : "Run"),
    running ? h("button", { class: "btn outlined danger", onclick: () => stop(s) }, icon("stop"), "Stop") : null,
    s.url && !isOpen && st === "done" ? h("button", { class: "btn tonal", onclick: () => window.open(s.url, "_blank") }, icon("open"), s.url_label || "Open it") : null,
    s.kind === "net" && st === "done" ? h("button", { class: "btn tonal", onclick: () => (location.hash = "network") }, "Go to Network") : null,
    h("span", { class: "grow" }),
    next ? h("button", { class: "btn text", onclick: () => { selected = next.id; lastSig = ""; update(store); } }, `Next: ${next.title}`) : null);
  box.replaceChildren(
    h("div", { class: "card-head" },
      h("div", {}, h("div", { class: "small muted" }, `Step ${idx + 1} of ${store.steps.length} · ${s.group}`), h("h2", {}, s.title)),
      chip(st)),
    h("div", { class: "card-body" },
      h("p", { class: "lead" }, s.what),
      s.blocked && st !== "running" ? h("div", { class: "blocked", style: { marginTop: "12px" } }, s.blocked) : null,
      !store.local ? h("div", { class: "blocked", style: { marginTop: "12px" } }, "This dashboard listens on the network, so it does not run commands. Open it on 127.0.0.1.") : null,
      h("div", { class: "term-head" }, h("h3", {}, isOpen ? "Address" : "Commands this step runs")),
      cmdBlock(s.show),
      s.code ? [h("div", { class: "term-head" }, h("h3", {}, "What that command runs")), codeBlock(s.code)] : null,
      h("div", { style: { marginTop: "14px" } }, actions),
      isOpen ? null : h("div", {},
        h("div", { class: "term-head" }, h("h3", {}, "Output"), h("span", { class: "small muted", id: "termstate" }, termLabel(s))),
        h("div", { class: "terminal", id: "term" }))),
    sourceLine("dashboard/steps.py", "POST /api/steps/run", s.state.log || `results/logs/steps/${s.id}.log`));
  startTail(s);
}

function chip(st) {
  return { running: h("span", { class: "chip info" }, h("span", { class: "spin" }), "Running"),
           done: h("span", { class: "chip ok" }, "Done"), failed: h("span", { class: "chip bad" }, "Failed"),
           idle: h("span", { class: "chip" }, "Not run yet") }[st];
}
function termLabel(s) {
  const st = s.state;
  if (st.status === "running") return `running for ${Math.round(Date.now() / 1000 - st.started)} s`;
  if (st.note) return st.note;
  if (st.status === "done" || st.status === "failed") return `finished in ${Math.round(st.ended - st.started)} s, exit code ${st.rc}`;
  return "";
}

function colour(text) {
  const frag = document.createDocumentFragment();
  for (const line of text.replace(/\x1b\[[0-9;]*m/g, "").split(/(?<=\n)/)) {
    const cls = line.startsWith("$ ") ? "p" : /\b(ok|ready|up|done)\b/i.test(line) && !/not|error|fail/i.test(line) ? "ok"
              : /error|fail|refused|missing|not answer|denied/i.test(line) ? "err" : "";
    frag.append(cls ? h("span", { class: cls }, line) : line);
  }
  return frag;
}

function startTail(s) {
  // Every second: fetch the whole log and redraw it if it changed. Stateless on purpose: no byte offsets,
  // so a re-render, a re-run or a slow reply can never leave the terminal empty or doubled.
  clearInterval(tailTimer);
  if (s.kind === "open") return;
  termId = s.id;
  const pull = async () => {
    try {
      const r = await get(`/api/steps/log?id=${s.id}&since=0`);
      const t = el && termId === s.id ? el.querySelector("#term") : null;
      if (!t) return;
      if (t._text !== r.text) {
        const atEnd = t.scrollTop + t.clientHeight >= t.scrollHeight - 30;
        t.replaceChildren(colour(r.text));
        t._text = r.text;
        if (atEnd) t.scrollTop = t.scrollHeight;
      }
      const ts = el.querySelector("#termstate");
      if (ts) ts.textContent = termLabel({ state: r.state });
    } catch { /* server restarting: next tick */ }
  };
  pull();
  tailTimer = setInterval(pull, 1000);
}

async function run(s) {
  try {
    if (s.kind === "open") window.open(s.url, "_blank");
    const r = await post("/api/steps/run", { id: s.id });
    applyState(s, r);
    snack(s.kind === "open" ? `Opened ${s.url}` : `Started: ${s.title}`);
  } catch (e) { snack(e.message, true); }
}
async function stop(s) {
  try { applyState(s, await post("/api/steps/stop", { id: s.id })); snack(`Stopped: ${s.title}`); }
  catch (e) { snack(e.message, true); }
}
// Show the new job at once: fresh terminal, Running chip, tail from byte 0. Without this the view
// waits for the 2 s steps poll, which misses a job that ends inside 2 s and keeps the old log.
function applyState(s, r) {
  if (!r?.state || !store_) return;
  const live = store_.steps.find(x => x.id === s.id);
  if (live) live.state = r.state;
  lastSig = "";
  update(store_);
}
