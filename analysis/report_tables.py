#!/usr/bin/env python3
"""Builds the final result tables from the raw run folders, so no number is typed by hand.

    ./run.sh report_tables            -> RESULTS.md and slides/task2_tables.tex

Reads results/runs/{final,final_old,k6} (mean ± sample std over the repeats, via measure.aggregate),
models/metrics.json (TC10) and models/cic2019_check_*.md (outside check on CICDDoS2019).
A missing run folder gives a "not run" line instead of a table.
"""
import glob, json, os

import measure

TESTS = [  # (test, scenario, what it shows, metrics)
    ("TC1", "te", "Congestion: rerouting", ["goodput_total", "loss_mean", "jain", "ping_ms"]),
    ("TC2", "police", "Bandwidth: one greedy host", ["jain", "loss_mean", "worst_goodput", "metered"]),
    ("TC3", "te+police", "Congestion + bandwidth", ["goodput_total", "loss_mean", "jain", "ping_loss"]),
    ("TC4", "ddos", "Distributed flood", ["loss_mean", "worst_goodput", "flood_goodput", "detect_s", "blocked", "false_pos"]),
    ("TC5", "ddos+te", "Flood + congestion", ["goodput_total", "loss_mean", "flood_goodput", "detect_s", "false_pos"]),
    ("TC6", "ddos+police", "Flood + greedy host", ["goodput_total", "jain", "flood_goodput", "detect_s", "false_pos", "metered"]),
    ("TC7", "ddos+te+police", "Everything at once", ["goodput_total", "loss_mean", "jain", "flood_goodput", "detect_s", "false_pos"]),
    ("TC8", "linkfail", "Link e1-a2 fails at 20 s", ["goodput_total", "loss_mean", "outage_s", "repath_s"]),
    ("TC9", "burst", "Heavy user on a quiet link, bursty user", ["heavy_goodput", "metered"]),
    ("TC11", "hard", "Low-rate flood, 4-host flood, VoIP host", ["flood_goodput", "detect_s", "blocked", "false_pos", "voip_goodput"]),
]
# The same tests with real TCP (--transport tcp, results/runs/final_tcp). Names end in T.
TESTS_TCP = [
    ("TC1T", "te", "6 bulk TCP transfers across the core", ["goodput_total", "jain", "retx", "tcp_rtt_ms", "core_links"]),
    ("TC2T", "police", "Greedy host with 8 TCP connections vs 2 paced TCP users",
     ["jain", "worst_goodput", "retx", "tcp_rtt_ms", "metered"]),
    ("TC4T", "ddos", "Spoofed SYN flood at a TCP server",
     ["goodput_total", "worst_goodput", "retx", "flood_goodput", "detect_s", "blocked", "false_pos"]),
    ("TC7T", "ddos+te+police", "Everything at once, TCP",
     ["goodput_total", "jain", "retx", "flood_goodput", "detect_s", "false_pos"]),
    ("TC8T", "linkfail", "Link e1-a2 fails at 20 s, bulk TCP", ["goodput_total", "retx", "outage_s", "repath_s"]),
]
SHORT = {"goodput_total": "Goodput (Mbit/s)", "loss_mean": "Loss (%)", "jain": "Jain index",
         "ping_ms": "Ping RTT (ms)", "ping_loss": "Ping loss (%)", "worst_goodput": "Worst flow (Mbit/s)",
         "metered": "Hosts metered", "flood_goodput": "Flood reaching victim (Mbit/s)",
         "detect_s": "Detection (s)", "blocked": "Flooders stopped", "false_pos": "False positives",
         "voip_goodput": "VoIP goodput (Mbit/s)", "heavy_goodput": "Heavy user (Mbit/s)",
         "outage_s": "Outage (s)", "repath_s": "Repath (s)", "loop_ms": "Loop round (ms)",
         "rules": "Rules installed", "actions": "App actions",
         "retx": "TCP retransmits (%)", "tcp_rtt_ms": "TCP RTT (ms)", "util_max": "Busiest link (%)",
         "core_links": "Core links in use", "quarantined": "Hosts quarantined", "hold_max": "Longest hold (s)"}


WORDS = dict(zip("0123456789", ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]))


def texname(s):
    """LaTeX command names take letters only: TC11 -> TCOneOne."""
    return "".join(WORDS.get(c, c) for c in s if c.isalnum())


SOURCES = {}     # tag -> folder the numbers came from, listed at the top of RESULTS.md


def run_dir(tag):
    """results/runs/<tag>, or the folder REPORT_<TAG> names (REPORT_FINAL=_archive/runs_2026-11-25/final)."""
    tag2 = os.environ.get("REPORT_" + os.path.basename(tag).upper(), tag) if os.sep not in tag else tag
    return tag2 if os.sep in tag2 else os.path.join("results", "runs", tag2)


def era(tag):
    """'25nov' for a run made with Mininet's default queue (before 30 Nov), else '30nov'."""
    try:
        with open(os.path.join(run_dir(tag), "config.json")) as f:
            return "25nov" if json.load(f).get("queue_pkts") is None else "30nov"
    except OSError:
        return None


def stats_of(tag):
    d = run_dir(tag)
    if not os.path.isdir(d):
        return None, 0
    SOURCES[tag] = d
    _, stats = measure.aggregate(d)
    t = {(s["scenario"], s["phase"], s["metric"]): s for s in stats}
    return t, max((s["n"] for s in stats), default=0)


def cell(t, sc, ph, m, tex=False):
    s = t.get((sc, ph, m)) if t else None
    if not s or s["mean"] is None:
        return "-"
    pm = r"$\pm$" if tex else "±"
    nd = (3 if m == "jain" else 1 if m in ("loop_ms", "ping_ms", "tcp_rtt_ms", "util_max", "core_links")
          else 0 if m in ("rules", "blocked", "false_pos", "metered", "quarantined", "hold_max") else 2)
    mu = f"{s['mean']:.{nd}f}"
    return mu if not s["std"] else f"{mu} {pm} {s['std']:.{nd}f}"


def md_table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in rows])


def tex_table(head, rows, spec=None):
    esc = lambda x: x.replace("%", r"\%").replace("_", r"\_").replace("&", r"\&")
    spec = spec or "l" + "r" * (len(head) - 1)
    body = [" & ".join(esc(c) if "$" not in c else c for c in r) + r" \\" for r in rows]
    return "\n".join([r"\begin{tabular}{" + spec + "}", r"\toprule", " & ".join(esc(h) for h in head) + r" \\",
                      r"\midrule"] + body + [r"\bottomrule", r"\end{tabular}"])


def mean(t, sc, ph, m):
    s = t.get((sc, ph, m)) if t else None
    return None if not s or s["mean"] is None else s["mean"]


def quarantine_scores(tag):
    """P(attack) of every QUARANTINE in a run, from its events.csv files."""
    out = []
    for f in glob.glob(os.path.join(run_dir(tag), "rep*", "pulse_after", "events.csv")):
        for e in measure.read_events(f):
            if e["event"] == "QUARANTINE" and (e.get("detail") or "").startswith("P="):
                out.append(float(e["detail"][2:6]))
    return out


def numbers(final, tcp, tc13, tc14, old, new25, n13, n14):
    """The numbers the slides quote in their text, as LaTeX macros, so the text follows the tables."""
    def f(v, nd=1, scale=1.0):
        return "?" if v is None else f"{v * scale:.{nd}f}"
    q = quarantine_scores("tc14_pulse")
    vals = {
        "TEtcpOff": f(mean(tcp, "te", "before", "goodput_total"), 0, 100 / 40),   # % of the 40 Mbit/s into pod 4
        "TEtcpOn": f(mean(tcp, "te", "after", "goodput_total"), 0, 100 / 40),
        "LossFourOff": f(mean(final, "ddos", "before", "loss_mean"), 0),
        "LossFourOn": f(mean(final, "ddos", "after", "loss_mean"), 1),
        "DetectFour": f(mean(final, "ddos", "after", "detect_s")),
        "DetectFourT": f(mean(tcp, "ddos", "after", "detect_s")),
        "JainSevenOff": f(mean(final, "ddos+te+police", "before", "jain"), 2),
        "JainSevenOn": f(mean(final, "ddos+te+police", "after", "jain"), 2),
        "JainSevenTOff": f(mean(tcp, "ddos+te+police", "before", "jain"), 2),
        "JainSevenTOn": f(mean(tcp, "ddos+te+police", "after", "jain"), 2),
        "JainTwoOff": f(mean(final, "police", "before", "jain"), 2),
        "JainTwoOn": f(mean(final, "police", "after", "jain"), 2),
        "JainTwoTOff": f(mean(tcp, "police", "before", "jain"), 2),
        "JainTwoTOn": f(mean(tcp, "police", "after", "jain"), 2),
        "WorstTwoOff": f(mean(final, "police", "before", "worst_goodput")),
        "WorstTwoOn": f(mean(final, "police", "after", "worst_goodput")),
        "WorstTwoTOff": f(mean(tcp, "police", "before", "worst_goodput")),
        "WorstTwoTOn": f(mean(tcp, "police", "after", "worst_goodput")),
        "Repath": f(mean(final, "linkfail", "after", "repath_s"), 2),
        "RepathT": f(mean(tcp, "linkfail", "after", "repath_s"), 2),
        "DetectThirteen": f(mean(tc13, "hping", "after", "detect_s")),
        "HeavyOld": f(mean(old, "burst", "after", "heavy_goodput")),
        "HeavyNew": f(mean(new25, "burst", "after", "heavy_goodput")),
        "QuarP": f(sum(q) / len(q), 2) if q else "?",
        "RunsThirteen": str(n13), "RunsFourteen": str(n14),
        "UDPruns": ("25 Nov runs (Mininet's 1000-packet queues)" if era("final") == "25nov" else "30 Nov runs"),
    }
    return "\n".join(f"\\newcommand{{\\num{k}}}{{{v}}}" for k, v in vals.items())


def main():
    md, tex = ["# Task 2 results", "",
               "Generated by `./run.sh report_tables` from the raw logs. Mean ± sample standard deviation over "
               "the repeats. App off = ONOS reactive forwarding only. App on = our controller app.", ""], []
    final, n = stats_of("final")
    old, n_old = stats_of("final_old")
    k6, n_k6 = stats_of("k6")

    md += [f"## TC1 to TC9, TC11: app off vs app on ({n} repeats, `results/runs/final`)", ""]
    if not final:
        md += ["Not run yet.", ""]
    for tc, sc, what, metrics in TESTS:
        if not final:
            break
        rows = [[SHORT[m], cell(final, sc, "before", m), cell(final, sc, "after", m)] for m in metrics]
        md += [f"### {tc} `{sc}`: {what}", "", md_table(["Metric", "App off", "App on"], rows), ""]
        rows_t = [[SHORT[m], cell(final, sc, "before", m, True), cell(final, sc, "after", m, True)] for m in metrics]
        tex.append(f"\\newcommand{{\\tab{texname(tc)}}}{{%\n{tex_table(['Metric', 'App off', 'App on'], rows_t)}}}")

    tcp, n_tcp = stats_of("final_tcp")
    md += [f"## TC1T to TC8T: the same tests with real TCP, app off vs app on ({n_tcp} repeat{'s' if n_tcp != 1 else ''}, `results/runs/final_tcp`)", "",
           "`--transport tcp`: bulk TCP transfers with no rate cap, a greedy host with 8 parallel TCP connections, "
           "app-paced TCP clients, and a SYN flood with random spoofed sources aimed at the TCP server. "
           "TCP has no loss count: retransmitted segments are its loss, from the iperf client (`-e`).", ""]
    if not tcp:
        md += ["Not run yet.", ""]
    for tc, sc, what, metrics in TESTS_TCP if tcp else []:
        rows = [[SHORT[m], cell(tcp, sc, "before", m), cell(tcp, sc, "after", m)] for m in metrics]
        md += [f"### {tc} `{sc}`: {what}", "", md_table(["Metric", "App off", "App on"], rows), ""]
        rows_t = [[SHORT[m], cell(tcp, sc, "before", m, True), cell(tcp, sc, "after", m, True)] for m in metrics]
        tex.append(f"\\newcommand{{\\tab{texname(tc)}}}{{%\n{tex_table(['Metric', 'App off', 'App on'], rows_t)}}}")

    tc14, n14 = stats_of("tc14_pulse")
    md += [f"## TC14 `pulse`: graded response live ({n14} repeat{'s' if n14 != 1 else ''}, `results/runs/tc14_pulse`, 75 s phases)", "",
           "h19 floods h25 in two 12 s pulses, 20 s apart. h11 and h12 send near full-size UDP packets "
           "(1000 B, 4 Mbit/s each) at h26, which looks like an upload burst as much as a flood: the model is "
           "unsure about them. Each victim also has 2 normal clients.", ""]
    if tc14:
        metrics = ["loss_mean", "flood_goodput", "detect_s", "blocked", "quarantined", "hold_max", "false_pos"]
        rows = [[SHORT[m], cell(tc14, "pulse", "before", m), cell(tc14, "pulse", "after", m)] for m in metrics]
        md += [md_table(["Metric", "App off", "App on"], rows), ""]
        rows_t = [[SHORT[m], cell(tc14, "pulse", "before", m, True), cell(tc14, "pulse", "after", m, True)]
                  for m in metrics]
        tex.append(f"\\newcommand{{\\tabTCOneFour}}{{%\n{tex_table(['Metric', 'App off', 'App on'], rows_t)}}}")
    else:
        md += ["Not run yet.", ""]

    md += [f"## TC9 and TC11: 16 Nov algorithms vs proposal algorithms, app on ({n_old} repeats, `results/runs/final_old`)", "",
           "Old = fixed 5 Mbit/s cap on every client and the fixed 2000 pkt/s rule. New = adaptive threshold, TVC, "
           "max-min fair share with AIMD meters, and the XGBoost detector. Both columns are the 25 Nov runs "
           "(Mininet's 1000-packet queues, app before the 30 Nov changes), so they compare like with like. "
           "They were not rerun on 30 Nov.", ""]
    # "New" must come from a run with the same queues and code date as final_old (25 Nov, queue_pkts null)
    new25, _ = stats_of("final" if era("final") == era("final_old") else os.path.join("_archive", "runs_2026-11-25", "final"))
    if old and new25:
        for tc, sc, metrics in [("TC9", "burst", ["heavy_goodput", "metered"]),
                                ("TC11", "hard", ["flood_goodput", "detect_s", "blocked", "false_pos", "voip_goodput"])]:
            rows = [[SHORT[m], cell(old, sc, "after", m), cell(new25, sc, "after", m)] for m in metrics]
            md += [f"### {tc} `{sc}`", "", md_table(["Metric", "Old algorithms", "New algorithms"], rows), ""]
            rows_t = [[SHORT[m], cell(old, sc, "after", m, True), cell(new25, sc, "after", m, True)] for m in metrics]
            tex.append(f"\\newcommand{{\\tabOld{texname(tc)}}}{{%\n{tex_table(['Metric', 'Old', 'New'], rows_t)}}}")
    else:
        md += ["Not run yet.", ""]

    md += [f"## TC12: k=4 (20 switches, 32 hosts) vs k=6 (45 switches, 54 hosts), app on ({n_k6} repeats at k=6)", ""]
    if k6 and final:
        rows, rows_t = [], []
        for sc, label in [("te", "TC1 te"), ("ddos", "TC4 ddos"), ("ddos+te+police", "TC7 all")]:
            for m in ["loop_ms", "rules", "detect_s", "goodput_total"]:
                a, b = cell(final, sc, "after", m), cell(k6, sc, "after", m)
                if a == "-" and b == "-":
                    continue
                rows.append([label, SHORT[m], a, b])
                rows_t.append([label, SHORT[m], cell(final, sc, "after", m, True), cell(k6, sc, "after", m, True)])
        md += [md_table(["Test", "Metric", "k=4", "k=6"], rows), ""]
        tex.append(f"\\newcommand{{\\tabTCtwelve}}{{%\n{tex_table(['Test', 'Metric', 'k=4', 'k=6'], rows_t, 'llrr')}}}")
    else:
        md += ["Not run yet.", ""]

    tc13, n13 = stats_of("tc13_hping")
    md += [f"## TC13 `hping`: hping3 UDP flood, the Alamri et al. test scaled down 50x ({n13} "
           f"run{'s' if n13 != 1 else ''}, `results/runs/tc13_hping`)", "",
           "h4 floods h9 with hping3 at 10 Mbit/s (64 B payload) from 5 s. h1 and h2 are normal users of h9, "
           "h3 pings h9." + (" One run, so no spread." if n13 == 1 else ""), ""]
    if tc13:
        metrics = ["flood_goodput", "detect_s", "blocked", "false_pos", "loss_mean", "ping_ms", "ping_loss"]
        rows = [[SHORT[m], cell(tc13, "hping", "before", m), cell(tc13, "hping", "after", m)] for m in metrics]
        md += [md_table(["Metric", "App off", "App on"], rows), ""]
        rows_t = [[SHORT[m], cell(tc13, "hping", "before", m, True), cell(tc13, "hping", "after", m, True)] for m in metrics]
        tex.append(f"\\newcommand{{\\tabTCOneThree}}{{%\n{tex_table(['Metric', 'App off', 'App on'], rows_t)}}}")
    else:
        md += ["Not run yet.", ""]

    mpath = "models/metrics.json"
    if os.path.exists(mpath):
        m = json.load(open(mpath))
        md += [f"## TC10: detector comparison, offline ({m['runs']} runs, {m['rows']} active host-rounds, "
               f"{m['attack_rows']} attack)", "",
               "Leave-one-run-out: each run is scored by detectors trained on the other runs. Full report: `models/report.md`.", ""]
        head = ["Detector", "Precision", "Recall", "F1", "FPR"]
        rows = [[k, f"{v['active rows']['precision']:.3f}", f"{v['active rows']['recall']:.3f}",
                 f"{v['active rows']['f1']:.3f}", f"{100 * v['active rows']['fpr']:.2f} %"] for k, v in m["detectors"].items()]
        md += [md_table(head, rows), "", "XGBoost feature importance (gain): " +
               ", ".join(f"{f} {g:.0f}" for f, g in m["importance_gain"]), ""]
        tex.append(f"\\newcommand{{\\tabTCten}}{{%\n{tex_table(head, rows)}}}")
        imp = [[f.replace('_', ' '), f"{g:.0f}"] for f, g in m["importance_gain"][:6]]
        tex.append(f"\\newcommand{{\\tabImportance}}{{%\n{tex_table(['Feature', 'Gain'], imp)}}}")

    for f in sorted(glob.glob("models/cic2019_check_*.md")):
        day = f.rsplit("_", 1)[-1][:-3]
        lines = [ln for ln in open(f).read().splitlines() if ln.startswith("|")]
        md += [f"## Outside check: CICDDoS2019 day {day}, scored by the model trained only on our Mininet data", "",
               "Rates are on a different scale (CIC runs at hundreds of Mbit/s, our links are 10 Mbit/s). "
               "Per-file rows: `" + f + "`.", ""] + lines + [""]
        tot = next((ln for ln in lines if "**all**" in ln), None)
        if tot:
            c = [x.strip() for x in tot.strip("|").split("|")]
            rule, model, fp = c[3].split(" / "), c[4].split(" / "), c[5]
            tex.append(f"\\newcommand{{\\cic{texname(day)}}}{{rule F1 {rule[2]}, model F1 {model[2]} "
                       f"(P {model[0]}, R {model[1]}), FPR {float(fp) * 100:.1f}\\,\\%}}")

    tex.append(numbers(final, tcp, tc13, tc14, old, new25, n13, n14))
    md[4:4] = ["Folders used: " + ", ".join(f"{k} = `{v}`" for k, v in sorted(SOURCES.items())) + ".", ""]
    with open("results/RESULTS.md", "w") as fh:
        fh.write("\n".join(md) + "\n")
    os.makedirs("slides", exist_ok=True)
    with open("slides/task2_tables.tex", "w") as fh:
        fh.write("% Generated by task2/report_tables.py. Do not edit by hand.\n" + "\n\n".join(tex) + "\n")
    print(f"RESULTS.md, slides/task2_tables.tex: final n={n}, final_tcp n={n_tcp}, final_old n={n_old}, "
          f"k6 n={n_k6}, tc13 n={n13}, tc14 n={n14}")


if __name__ == "__main__":
    main()
