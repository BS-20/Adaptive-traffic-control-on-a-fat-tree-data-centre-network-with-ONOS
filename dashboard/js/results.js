// Results: every table of results/RESULTS.md, with the weak spots on top. Recorded numbers only.
import { h, get, sourceLine } from "./ui.js";

const LOWER = /^(Loss|Ping RTT|Ping loss|Flood|Detection|Outage|Repath|Loop|False positives|TCP retransmits|TCP RTT|Busiest link)/;
const HIGHER = /^(Goodput|Jain|Worst flow|Flooders stopped|VoIP|Heavy user|Core links)/;

// 'better' / 'worse' / '' going from cell a to cell b of a metric row.
export function verdictOf(metric, a, b) {
  if (!a || !b || a.mean === undefined || b.mean === undefined) return "";
  const dir = LOWER.test(metric) ? "lower" : HIGHER.test(metric) ? "higher" : null;
  if (!dir || Math.abs(b.mean - a.mean) <= Math.max(0.01, 0.02 * Math.max(Math.abs(a.mean), Math.abs(b.mean)))) return "";
  return (b.mean < a.mean) === (dir === "lower") ? "better" : "worse";
}

export function resTable(tb) {
  const mc = tb.metric_col || 0;
  return h("table", { class: "res" },
    h("thead", {}, h("tr", {}, tb.header.map(x => h("th", {}, x)))),
    h("tbody", {}, tb.rows.map(r => {
      const metric = mc ? r[1]?.raw ?? r[1] : r[0];
      const last = r.length - 1;
      return h("tr", {}, r.map((c, i) => {
        const text = typeof c === "string" ? c : c.raw;
        const cls = i === last && i > mc + 1 ? verdictOf(String(metric), r[last - 1], c) : "";
        return h("td", { class: cls }, text);
      }));
    })));
}

let el;
export async function mount(root) {
  el = h("div", { class: "view" },
    h("div", { class: "view-head" }, h("div", {}, h("h1", {}, "Results"),
      h("p", {}, "Every table, generated from the raw logs by analysis/report_tables.py. Mean ± sample standard deviation over 3 repeats. TC1T to TC8T are the same tests in real TCP. Green: the app did better. Red: it did worse."))));
  root.append(el);
  let r;
  try { r = await get("/api/results"); } catch (e) { el.append(h("div", { class: "card card-body" }, e.message)); return; }
  if (!el) return;
  const weak = h("div", { class: "card", style: { marginBottom: "16px" } },
    h("div", { class: "card-head" }, h("h2", {}, "Weak spots"), h("span", { class: "small muted" }, "found by rule, not picked by hand")),
    h("div", { class: "card-body" }, h("div", { class: "list" }, r.weak.map(w =>
      h("div", { class: "item", style: { gridTemplateColumns: "auto 1fr" } },
        h("span", { class: `chip ${/worse|missed/.test(w.kind) ? "bad" : "warn"}` }, w.kind.split(",")[0]),
        h("span", {}, h("b", {}, w.where.replace(/`/g, "")), ` · ${w.metric}: ${w.a_label || ""} ${w.a ?? ""} → ${w.b_label || ""} ${w.b ?? ""}`))))));
  const cards = r.sections.filter(s => s.tables.length).map(s =>
    h("div", { class: "card" },
      h("div", { class: "card-head" }, h("h3", {}, (s.title || s.group).replace(/`/g, "")), s.tc ? h("span", { class: "chip" }, s.tc) : null),
      s.text.length ? h("div", { class: "card-body small muted" }, s.text.join(" ")) : null,
      s.tables.map(resTable)));
  el.append(weak, h("div", { class: "res-grid" }, cards), h("div", { class: "card", style: { marginTop: "16px" } },
    sourceLine("GET /api/results", r.source, "analysis/report_tables.py", "results/runs/final, k6, tc13_hping")));
}
export function unmount() { el = null; }
export function update() {}
