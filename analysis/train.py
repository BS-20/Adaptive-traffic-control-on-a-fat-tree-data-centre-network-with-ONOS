#!/usr/bin/env python3
"""Train and evaluate the DDoS detector (TC10). Host Python with xgboost and scikit-learn:

    ./run.sh train results/datasets/<tag> [more dataset folders]
    ./run.sh train results/datasets/<tag> --out models

Rows: one per host per round, from features.csv of each run (collect.py).
Label 1 while the host floods: from start + rate_window (the window has filled)
to the flood's end. Rows within one window of a flood starting or stopping are
dropped, since their rate mixes both states. Every other row is label 0.

Honest evaluation:
  - split by run, never by row (rows of one run are near-copies). With few runs a
    single test split is luck, so every run is held out once (leave-one-run-out)
    and the held-out predictions are pooled
  - attacks weighted with scale_pos_weight, no synthetic rows
  - XGBoost settings tuned with grouped 5-fold cross-validation on the training runs
  - four detectors on the same test runs: fixed rule, entropy, Random Forest, XGBoost
  - idle rows (under 10 pkt/s) dropped; reported on active rows and on the rows
    the app actually scores (TVC >= 3)
The deployed model is then fit on every run.
Writes <out>/xgb.json (loaded by app.py), <out>/report.md, <out>/metrics.json.
"""
import argparse, csv, glob, json, math, os, random, sys
import numpy as np
import detect

RULE_PPS, RULE_BYTES = 2000, 200
IDLE_PPS = 10            # rows below this are idle hosts, dropped from training and evaluation


def load(dirs, window):
    X, y, groups, extra = [], [], [], []
    for n, meta_path in enumerate(sorted(p for d in dirs for p in glob.glob(os.path.join(d, "run*", "meta.json")))):
        d = os.path.dirname(meta_path)
        meta = json.load(open(meta_path))
        attack = {h: tuple(w) for h, w in meta["attack"].items()}
        fpath = os.path.join(d, "features.csv")
        if not os.path.exists(fpath):
            print("no features.csv in", d, file=sys.stderr)
            continue
        for r in csv.DictReader(open(fpath)):
            if float(r["pps"]) < IDLE_PPS:          # ARP and LLDP only: not a decision anyone makes
                continue
            t = float(r["time"]) - meta["t0"]
            if t < 0 or t > meta["duration"] + window:
                continue
            label = 0
            if r["host"] in attack:
                a, b = attack[r["host"]]
                if a + window <= t <= b:
                    label = 1
                elif a <= t < a + window or b < t <= b + window:
                    continue
            X.append([float(r[f]) for f in detect.FEATURES])
            y.append(label)
            groups.append(f"{os.path.basename(os.path.dirname(d))}/{os.path.basename(d)}")
            extra.append((float(r["dst_entropy"]), int(r["main_is_top"]), int(r["tvc"])))
    return np.array(X), np.array(y), np.array(groups), np.array(extra)


def scores(y, p):
    tp = int(((p == 1) & (y == 1)).sum()); fp = int(((p == 1) & (y == 0)).sum())
    fn = int(((p == 0) & (y == 1)).sum()); tn = int(((p == 0) & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"accuracy": round((tp + tn) / max(1, len(y)), 4), "precision": round(prec, 4),
            "recall": round(rec, 4), "f1": round(2 * prec * rec / (prec + rec), 4) if prec + rec else 0.0,
            "fpr": round(fp / (fp + tn), 5) if fp + tn else 0.0, "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def rule(X):
    return ((X[:, 0] >= RULE_PPS) & (X[:, 2] > 0) & (X[:, 2] <= RULE_BYTES)).astype(int)


def entropy_pred(extra, thr):
    """Mousavi-style: low destination entropy flags the hosts sending to the top destination."""
    return ((extra[:, 0] < thr) & (extra[:, 1] == 1)).astype(int)


def xgb_model(params, spw, seed):
    import xgboost as xgb
    return xgb.XGBClassifier(**params, objective="binary:logistic", eval_metric="logloss",
                             scale_pos_weight=spw, reg_lambda=1.0, gamma=0.0, n_jobs=2, random_state=seed)


def pos_weight(y):
    return float((y == 0).sum()) / max(1, (y == 1).sum())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--out", default="models")
    ap.add_argument("--window", type=float, default=6.0, help="rate window, s (config rate_window)")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import StratifiedGroupKFold

    X, y, groups, extra = load(a.dirs, a.window)
    runs = sorted(set(groups))
    if len(set(y)) < 2 or len(runs) < 3:
        raise SystemExit(f"{len(y)} rows, {len(runs)} runs, labels {sorted(set(y))}: need 3+ runs and both classes")
    print(f"{len(y)} rows from {len(runs)} runs, {int(y.sum())} attack")

    # Grouped 5-fold CV over a small grid, starting from 200 trees, depth 4, rate 0.1.
    n_folds = min(5, len(runs))
    grid = [dict(n_estimators=n, max_depth=d, learning_rate=0.1) for n in (100, 200) for d in (3, 4, 6)]
    cv = []
    for params in grid:
        f1s = []
        for itr, iva in StratifiedGroupKFold(n_splits=n_folds, shuffle=True, random_state=a.seed).split(X, y, groups):
            if len(set(y[itr])) < 2 or len(set(y[iva])) < 2:
                continue
            m = xgb_model(params, pos_weight(y[itr]), a.seed).fit(X[itr], y[itr])
            f1s.append(scores(y[iva], (m.predict_proba(X[iva])[:, 1] >= 0.5).astype(int))["f1"])
        cv.append((float(np.mean(f1s)) if f1s else 0.0, float(np.std(f1s)) if f1s else 0.0, params))
        print(f"cv {params}: F1 {cv[-1][0]:.4f} ± {cv[-1][1]:.4f} over {len(f1s)} folds")
    # Ties go to the smaller model: fewer trees, shallower.
    best = max(cv, key=lambda c: (round(c[0], 3), -c[2]["max_depth"], -c[2]["n_estimators"]))[2]

    # Leave-one-run-out: each run is scored by detectors that never saw it.
    thr_grid = np.round(np.arange(0.05, 1.0, 0.05), 2)
    names = ("fixed rule", "entropy", "random forest", "xgboost")
    pred = {n: np.zeros(len(y), dtype=int) for n in names}
    ent_thrs, per_run = [], []
    for run in runs:
        te = groups == run
        tr = ~te
        pred["fixed rule"][te] = rule(X[te])
        t = max(thr_grid, key=lambda t: scores(y[tr], entropy_pred(extra[tr], t))["f1"])
        ent_thrs.append(float(t))
        pred["entropy"][te] = entropy_pred(extra[te], t)
        if len(set(y[tr])) < 2:
            continue
        rf = RandomForestClassifier(n_estimators=300, min_samples_leaf=2, class_weight="balanced",
                                    n_jobs=2, random_state=a.seed).fit(X[tr], y[tr])
        pred["random forest"][te] = rf.predict(X[te])
        m = xgb_model(best, pos_weight(y[tr]), a.seed).fit(X[tr], y[tr])
        pred["xgboost"][te] = (m.predict_proba(X[te])[:, 1] >= 0.5).astype(int)
        meta = json.load(open(os.path.join(os.path.dirname(a.dirs[0]), run, "meta.json")))
        fl = [f for f in meta["flows"] if f["role"] == "flood"]
        kind = (f"{len(fl)} x {fl[0]['rate'] * 1e6 / 8 / fl[0]['pkt']:.0f} pkt/s, {fl[0]['pkt']} B"
                if fl else "no attack")
        per_run.append((run, kind, {n: scores(y[te], pred[n][te]) for n in names}))
        print(f"held out {run}: {kind}")
    flagged = extra[:, 2] >= 3
    results = {n: {"active rows": scores(y, pred[n]), "flagged rows (tvc>=3)": scores(y[flagged], pred[n][flagged])}
               for n in names}

    # Deployed model: every run.
    model = xgb_model(best, pos_weight(y), a.seed).fit(X, y)
    booster = model.get_booster()
    booster.feature_names = list(detect.FEATURES)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "xgb.json")
    booster.save_model(path)
    # The app scores with detect.XGBModel (no xgboost in the Mininet image): it must agree.
    mine = detect.XGBModel(path)
    gap = float(np.abs(np.array([mine.predict(list(x)) for x in X]) - model.predict_proba(X)[:, 1]).max())
    if gap > 1e-4:
        raise SystemExit(f"detect.XGBModel disagrees with xgboost by {gap}")
    gain = booster.get_score(importance_type="gain")
    imp = sorted(((f, round(gain.get(f, 0.0), 2)) for f in detect.FEATURES), key=lambda x: -x[1])

    out = {"rows": int(len(y)), "runs": len(runs), "attack_rows": int(y.sum()),
           "cv": [dict(f1=round(m, 4), std=round(s, 4), **p) for m, s, p in cv], "chosen": best,
           "entropy_thresholds": ent_thrs, "scorer_gap": gap, "detectors": results,
           "per_run": [dict(run=r, kind=k, **{n: v[n] for n in names}) for r, k, v in per_run],
           "importance_gain": imp}
    json.dump(out, open(os.path.join(a.out, "metrics.json"), "w"), indent=2)
    lines = ["# TC10: detector comparison", "",
             f"Data: {', '.join(a.dirs)}. {len(y)} host-rounds from {len(runs)} runs, {int(y.sum())} attack "
             f"(rows under {IDLE_PPS} pkt/s dropped as idle).", "",
             f"Evaluation: leave-one-run-out. Each run is scored by detectors trained on the other "
             f"{len(runs) - 1} runs, and the held-out predictions are pooled. The entropy threshold is tuned on "
             f"the training runs each time (chosen: {sorted(set(ent_thrs))}). XGBoost settings come from grouped "
             f"{n_folds}-fold CV on all runs: {best}, so the XGBoost numbers are slightly optimistic.", "",
             f"Deployed model: fit on all {len(runs)} runs, `{path}`. The plain-Python scorer in detect.py "
             f"matches xgboost to {gap:.1e}.", ""]
    for subset in ("active rows", "flagged rows (tvc>=3)"):
        lines += [f"## {subset}", "", "| Detector | Accuracy | Precision | Recall | F1 | FPR | TP | FP | FN | TN |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for name, r in results.items():
            s = r[subset]
            lines.append(f"| {name} | {s['accuracy']} | {s['precision']} | {s['recall']} | {s['f1']} | "
                         f"{s['fpr']} | {s['tp']} | {s['fp']} | {s['fn']} | {s['tn']} |")
        lines.append("")
    lines += ["## Per held-out run (TP / FN / FP)", "",
              "| Run | Attack | " + " | ".join(names) + " |", "|---|---|" + "---|" * len(names)]
    for r, k, v in per_run:
        lines.append(f"| {r} | {k} | " + " | ".join(f"{v[n]['tp']} / {v[n]['fn']} / {v[n]['fp']}" for n in names) + " |")
    lines += ["", "## XGBoost feature importance (gain, deployed model)", "", "| Feature | Gain |", "|---|---|"]
    lines += [f"| {f} | {g} |" for f, g in imp] + [""]
    lines += ["## Cross-validation (grouped by run)", "", "| Trees | Depth | F1 mean | F1 std |", "|---|---|---|---|"]
    lines += [f"| {p['n_estimators']} | {p['max_depth']} | {m:.4f} | {s:.4f} |" for m, s, p in cv] + [""]
    open(os.path.join(a.out, "report.md"), "w").write("\n".join(lines))
    print("\n".join(lines))
    print(f"model: {path}")


if __name__ == "__main__":
    main()
