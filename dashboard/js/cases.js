// Test cases: pick one, read what it does and the exact commands, then run it live or watch the
// recorded app-off vs app-on run.
import { h, post, snack, icon, sourceLine, copyText, ROLE_COLOR, ROLE_NAME, fmt } from "./ui.js";
import { createMap } from "./topo.js";

let el, sel = null;

export function mount(root, store) {
  sel = store.caseKey ? store.cases.find(c => c.key === store.caseKey)?.tc : sel;
  store.caseKey = null;
  sel = sel || store.cases[0]?.tc;
  el = h("div", { class: "view" },
    h("div", { class: "view-head" }, h("div", {}, h("h1", {}, "Test cases"),
      h("p", {}, "Thirteen tests. Each runs twice in the experiments: ONOS alone, then ONOS with our app. Pick one to see what it sends and why."))),
    h("div", { class: "cases" }, h("div", { class: "card tc-list", id: "list" }), h("div", { class: "card detail", id: "detail" })));
  root.append(el);
  render(store);
}
export function unmount() { el = null; }
export function update(store, why) {
  if (el && why === "live") renderButtons(store);
}

function render(store) {
  el.querySelector("#list").replaceChildren(...store.cases.map(c =>
    h("button", { class: "tc", "aria-current": c.tc === sel ? "true" : null, onclick: () => { sel = c.tc; render(store); } },
      h("span", { class: "id" }, c.tc), h("span", {}, h("div", { class: "t" }, c.title), h("div", { class: "s" }, c.job)),
      h("span", { class: `chip ${c.live ? "" : "warn"}` }, c.live ? `${c.duration} s` : "offline"))));
  const c = store.cases.find(x => x.tc === sel);
  const box = el.querySelector("#detail");
  if (!c) return box.replaceChildren();
  box.replaceChildren(
    h("div", { class: "card-head" }, h("div", {}, h("div", { class: "small muted" }, `${c.tc} · ${c.job}`), h("h2", {}, c.title)),
      c.key ? h("code", { class: "chip" }, c.key) : null),
    h("div", { class: "card-body" },
      h("div", { class: "sec" }, h("h3", {}, "What we send"), h("p", {}, c.setup)),
      h("div", { class: "sec" }, h("h3", {}, "What should happen"), h("p", {}, c.expect)),
      c.live ? h("div", { class: "sec" }, h("h3", {}, "Where it happens"), h("div", { class: "map-wrap", id: "preview", style: { borderRadius: "8px" } })) : null,
      c.flows.length ? h("div", { class: "sec" }, h("h3", {}, `Flows (${c.flows.length}) and the probe ping`),
        h("table", { class: "flows" },
          h("thead", {}, h("tr", {}, ["From", "To", "Kind", "Rate", "Starts at", "Tool"].map(x => h("th", {}, x)))),
          h("tbody", {}, c.flows.map(f => h("tr", {},
            h("td", {}, f.src), h("td", {}, f.dst),
            h("td", {}, h("span", { class: "dot", style: { background: ROLE_COLOR[f.role] || "#888", marginRight: "6px" } }), ROLE_NAME[f.role] || f.role),
            h("td", {}, `${fmt(f.rate, 1)} Mbit/s`), h("td", {}, `${fmt(f.start, 0)} s`), h("td", {}, f.proto === "hping" ? "hping3" : "iperf UDP"))),
            h("tr", {}, h("td", {}, c.ping[0]), h("td", {}, c.ping[1]), h("td", {}, "probe ping"), h("td", {}, "every 0.5 s"), h("td", {}, "0 s"), h("td", {}, "ping"))))) : null,
      h("div", { class: "sec" }, h("h3", {}, c.live ? "Commands typed into the Mininet hosts" : "Command"),
        h("pre", { class: "cmd" }, c.commands.map((l, i) => {
          const m = l.match(/^(h\d+)\$ (.*)$/);
          return [i ? "\n" : "", l.startsWith("#") ? h("span", { class: "c" }, l) : m ? [h("span", { class: "host" }, `${m[1]}$ `), m[2]] : ["$ ", l]];
        })),
        h("div", { class: "row", style: { marginTop: "8px" } },
          h("button", { class: "btn text small", onclick: () => copyText(c.commands.join("\n")) }, icon("copy"), "Copy commands"),
          h("span", { class: "small muted" }, "Full experiment, app off then on, 3 repeats:"), h("code", { class: "small" }, c.full_run))),
      h("div", { class: "sec row", id: "actions" })),
    sourceLine("GET /api/testcases", "dashboard/testcases.py", "commands from network/traffic.py"));
  if (c.live && store.topo4) {
    const m = createMap(box.querySelector("#preview"), store.topo4, { showCtrl: false });
    const hosts = {};
    for (const f of c.flows) {
      (hosts[f.src] ||= { cls: [] }).cls.push(f.role === "flood" ? "flood" : "active");
      (hosts[f.dst] ||= { cls: [] }).cls.push(f.role === "flood" ? "victim" : "active");
    }
    m.update({ hosts, arcs: c.flows.map(f => ({ src: f.src, dst: f.dst, color: ROLE_COLOR[f.role], width: 1.5 + f.rate / 3,
                                                 title: `${f.src} > ${f.dst}: ${f.rate} Mbit/s ${ROLE_NAME[f.role] || f.role}` })),
               down: c.link_fail ? [c.link_fail] : [] });
    m.focus(c.focus);
  }
  renderButtons(store);
}

function renderButtons(store) {
  const box = el?.querySelector("#actions");
  const c = store.cases.find(x => x.tc === sel);
  if (!box || !c) return;
  const demo = store.live?.demo;
  const up = demo?.alive && demo.phase === "ready";
  const k4 = up && demo.cfg.k >= 4;
  const why = !c.live ? "Runs offline, not on the live network." : !up ? "Start the k=4 network in Setup to run this live."
            : !k4 ? "This test uses hosts h1 to h32: start the k=4 network." : "";
  const recorded = store.runs.find(r => r.set === c.recorded && r.scenarios.includes(c.key));
  box.replaceChildren(...[
    c.live ? h("button", { class: "btn filled", disabled: !k4 || null, onclick: async () => {
      try {
        await post("/api/demo", { action: "scenario", key: c.key });
        store.focus = c.focus;
        snack(`Running ${c.tc} on the live network`);
        location.hash = "network";
      } catch (e) { snack(e.message, true); }
    } }, icon("run"), "Run it live") : null,
    recorded ? h("button", { class: "btn tonal", onclick: () => { store.compareWith = { set: c.recorded, scenario: c.key }; location.hash = "compare"; } },
      "Watch the recorded run: app off vs on") : null,
    why ? h("span", { class: "small muted" }, why) : null].filter(Boolean));
}
