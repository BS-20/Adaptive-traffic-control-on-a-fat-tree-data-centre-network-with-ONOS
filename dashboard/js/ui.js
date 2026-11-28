// Small helpers shared by every view: element builder, API calls, formatting, icons, snackbar.

export function h(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(tag.startsWith("svg:") ? "http://www.w3.org/2000/svg" : "http://www.w3.org/1999/xhtml",
                                      tag.replace("svg:", ""));
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.setAttribute("class", v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") el.innerHTML = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
export const svg = (tag, attrs, ...kids) => h("svg:" + tag, attrs, ...kids);

export async function get(path) {
  const r = await fetch(path, { cache: "no-store" });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `${path}: HTTP ${r.status}`);
  return body;
}
export async function post(path, obj) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json", "X-DCN": "1" },
                                body: JSON.stringify(obj) });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
  return body;
}

let snackTimer;
export function snack(msg, err = false) {
  const el = document.getElementById("snackbar");
  el.textContent = msg;
  el.className = "snackbar show" + (err ? " err" : "");
  clearTimeout(snackTimer);
  snackTimer = setTimeout(() => (el.className = "snackbar"), err ? 7000 : 3500);
}

export const fmt = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v)) ? "–" : Number(v).toFixed(d);
export const hostNum = h => parseInt(String(h).slice(1), 10);
export const byHost = (a, b) => hostNum(a) - hostNum(b);
export function clock(s) {
  s = Math.max(0, Math.round(s));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export const ROLE_COLOR = { legit: "var(--c-legit)", main: "var(--c-main)", bulk: "var(--c-bulk)", flood: "var(--c-flood)",
                            voip: "var(--c-voip)", transfer: "var(--c-transfer)", greedy: "var(--c-meter)",
                            elephants: "var(--c-main)", attack: "var(--c-flood)" };
export const ROLE_NAME = { legit: "normal client", main: "elephant flow", bulk: "big transfer", flood: "flood",
                           voip: "VoIP-like", transfer: "file transfer", greedy: "greedy host", elephants: "elephant flow" };

const P = {
  setup: "M4 6h10M4 12h16M4 18h7M17 4v4M20 6h-6M10 16v4M13 18H7",
  network: "M12 3v4M6 11v3M18 11v3M12 7H6v4M12 7h6v4M4 14h4v4H4zM16 14h4v4h-4zM10 3h4v4h-4z",
  cases: "M5 4h14v16H5zM9 9h6M9 13h6M9 17h3",
  compare: "M4 5h7v14H4zM13 5h7v14h-7zM7 14l1.5-3 2 2M16 14l1.5-4 2 3",
  results: "M5 20V10M10 20V4M15 20v-7M20 20v-4M3 20h18",
  play: "M8 5v14l11-7z", pause: "M7 5h4v14H7zM13 5h4v14h-4z", stop: "M6 6h12v12H6z",
  run: "M8 5v14l11-7z", open: "M14 4h6v6M20 4l-9 9M18 14v5H5V6h5", chev: "M6 9l6 6 6-6",
  check: "M5 12l5 5 9-10", x: "M6 6l12 12M18 6L6 18", copy: "M8 8h11v11H8zM5 16V5h11",
};
export function icon(name, cls = "") {
  return svg("svg", { viewBox: "0 0 24 24", class: cls, "aria-hidden": "true" }, svg("path", { d: P[name] }));
}

export function sourceLine(...parts) {
  return h("div", { class: "source" }, h("b", {}, "Where this comes from:"),
           parts.map((p, i) => [i ? " · " : "", h("code", {}, p)]));
}

export function field(label, control, hint) {
  return h("div", { class: "field" }, h("label", {}, label), control, hint ? h("div", { class: "hint" }, hint) : null);
}
export function select(options, value, attrs = {}) {
  const el = h("select", attrs);
  for (const o of options) {
    const [v, t] = Array.isArray(o) ? o : [o, o];
    el.append(h("option", { value: v, selected: String(v) === String(value) || null }, t));
  }
  return el;
}
export function copyText(text) {
  navigator.clipboard?.writeText(text).then(() => snack("Copied"), () => snack("Copy failed", true));
}

// Plain-English reading of an app event, for the event log and the "why it reacted" lines.
export function explain(ev) {
  const e = ev.event, s = ev.subject, d = ev.detail || "";
  const p = (d.match(/P=([\d.]+)/) || [])[1];
  switch (e) {
    case "BLOCK": return [`${s} blocked`, `Scored as a flood${p ? ` (probability ${p})` : ""}. A drop rule at its edge switch stops its traffic.`];
    case "UNBLOCK": return [`${s} unblocked`, "Its rate stayed low for the hold time, so the drop rule is removed."];
    case "QUARANTINE": return [`${s} rate-limited`, `Suspicious${p ? ` (probability ${p})` : ""}: a meter slows it instead of a full block.`];
    case "METER": return [`${s} capped`, `Above its fair share. An OpenFlow meter limits it. ${d}`];
    case "DECREASE": return [`${s} cap lowered`, `Still above its fair share, so the meter steps down (AIMD). ${d}`];
    case "RELEASE": return [`${s} cap removed`, "Back under its fair share for long enough."];
    case "NO_METER": return [`${s} not capped`, d];
    case "UNQUARANTINE": return [`${s} released`, "Its traffic looks normal again."];
    case "RESTORE": return [`Flow restored`, `The link is back, so ${s} returns to its normal path. ${d}`];
    case "LINK_UP": return [`Link ${s} up`, "ONOS reports the port up again."];
    case "LINK_LOST": return [`Link ${s} lost`, d];
    case "OVERRIDE": return [`Engineer override on ${s}`, d];
    case "REROUTE": return [`Flow moved`, `A link was over the threshold, so ${s} now takes an idle path. ${d}`];
    case "REPATH": return [`Flow repathed`, `Its link went down, so ${s} gets a new path. ${d}`];
    case "LINK_DOWN": return [`Link ${s} down`, "ONOS reports the port down."];
    case "START": return ["Controller app started", d];
    case "NORMAL": return null;
    default: return [`${e} ${s}`, d];
  }
}
