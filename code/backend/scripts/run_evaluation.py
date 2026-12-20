"""Reproducible offline evaluation of BloodLine's forecasting, shortage flags and donor matching.

    cd code/backend && python scripts/run_evaluation.py        (or `make evaluate` from the repo root)

All data is SYNTHETIC. Two datasets are evaluated with the same functions the Evaluation page uses
(app.services.evaluation):

1. Demo database: a throwaway SQLite database is created and filled by the local demo seed
   (app.seed: 180 days of synthetic demand per blood group, 15 synthetic donors). The forecast
   comparison uses the primary demo bank with the app's 14-day holdout, exactly like the live page.
   Donor matching is checked on the seeded donors.
2. Robustness set: five independently seeded synthetic banks, 365 days each, with a longer 56-day
   holdout, so the model ranking does not hinge on two weeks of one series.

Writes docs/evaluation-results.json and docs/evaluation-results.md at the repository root.
"""
import datetime as dt
import json
import os
import secrets
import sys
import tempfile
import time
import warnings
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parents[1]
sys.path.insert(0, str(BACKEND))

# Throwaway database only: never touch a developer or production database. Worker processes (which
# re-import this file) inherit BLOODLINE_EVAL_DB and reuse the same file instead of creating another.
if "BLOODLINE_EVAL_DB" not in os.environ:
    _tmp = tempfile.NamedTemporaryFile(suffix="-bloodline-eval.db", delete=False)
    _tmp.close()
    os.environ["BLOODLINE_EVAL_DB"] = _tmp.name
_DB_PATH = os.environ["BLOODLINE_EVAL_DB"]
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_PATH}"
os.environ["BLOODLINE_ALLOW_DESTRUCTIVE_SEED"] = "1"
os.environ.setdefault("BLOODLINE_LOCAL_DEMO_PASSWORD", secrets.token_urlsafe(24))
os.environ["BLOODLINE_XGBOOST_BACKGROUND"] = "0"
os.environ.pop("BLOODLINE_ENV", None)
warnings.filterwarnings("ignore")  # statsmodels convergence chatter, here and in the worker processes

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app import models, seed  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.services import evaluation as ev  # noqa: E402
from app.services import xgb_forecast  # noqa: E402
from app.services.synthetic_data import BLOOD_GROUP_BASELINE, generate_demand_series  # noqa: E402

ROBUST_BANKS = 5
ROBUST_DAYS = 365
ROBUST_HOLDOUT = 56
ROBUST_START = "2025-01-01"  # fixed so the robustness numbers are reproducible
# Shortage scoring re-runs the app's full model selection at every origin (~1 s each), so series are
# spread over worker processes. BLOODLINE_EVAL_WORKERS=1 runs everything in this process.
WORKERS = max(1, int(os.getenv("BLOODLINE_EVAL_WORKERS", str(min(os.cpu_count() or 1, 6)))))
NAMES = {"naive_baseline": "Naive baseline (14-day mean)", "exp_smoothing": "Exponential smoothing",
         "sarima": "SARIMA (1,0,1)(1,0,1,7)", "xgboost": "XGBoost (lags + calendar)"}


def seeded_demo():
    with open(os.devnull, "w") as quiet:  # the seed prints demo account hints; not needed here
        stdout, sys.stdout = sys.stdout, quiet
        try:
            seed.run()
        finally:
            sys.stdout = stdout
    db = SessionLocal()
    try:
        bank = db.query(models.BloodBank).order_by(models.BloodBank.name).filter(~models.BloodBank.name.like("%Ludhiana%"),
                                                                                ~models.BloodBank.name.like("%Chandigarh%")).first()
        rows = (db.query(models.DemandHistory).filter(models.DemandHistory.blood_bank_id == bank.id)
                .order_by(models.DemandHistory.date).all())
        by, dates = defaultdict(list), defaultdict(list)
        for r in rows:
            g = getattr(r.blood_group, "value", r.blood_group)
            by[g].append(r.units_demanded)
            dates[g].append(r.date)
        series = {g: pd.Series(v, index=pd.to_datetime(dates[g]), dtype=float) for g, v in by.items()}
        donors = [
            {"donor_id": d.id, "full_name": d.user.full_name, "blood_group": d.blood_group.value,
             "last_donation_date": d.last_donation_date, "is_available": d.is_available,
             "notification_consent": d.notification_consent}
            for d in db.query(models.Donor).all()
        ]
        return bank.name, series, donors
    finally:
        db.close()


def robustness_series():
    out = {}
    for b in range(ROBUST_BANKS):
        for g in BLOOD_GROUP_BASELINE:
            df = generate_demand_series(g, ROBUST_START, days=ROBUST_DAYS, seed=zlib.crc32(f"eval-bank-{b}-{g}".encode()))
            out[(b, g)] = pd.Series(df["units_demanded"].to_numpy(float), index=pd.to_datetime(df["date"]))
    return out


class _Inline:
    """Stand-in for a process pool when BLOODLINE_EVAL_WORKERS=1."""
    map = staticmethod(map)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def tuning_summary(tuning: list) -> dict:
    if not tuning:
        return {"series": 0}
    tuned = [t for t in tuning if t["tuned"]]
    return {
        "series": len(tuning), "tuned": len(tuned),
        "objective": dict(Counter(t["objective"].replace("reg:", "") for t in tuned).most_common()),
        "max_depth": dict(sorted(Counter(t["max_depth"] for t in tuned).items())),
        "eta": dict(sorted(Counter(t["eta"] for t in tuned).items())),
        "median_trees": int(np.median([t["trees"] for t in tuned])) if tuned else None,
    }


def counts(d) -> str:
    """{'absoluteerror': 40, 'squarederror': 8} -> 'absolute error (40), squared error (8)'."""
    if not d:
        return "—"
    return ", ".join(f"{str(k).replace('error', ' error')} ({v})" for k, v in d.items())


def pct(a, b):
    return round(100 * (a - b) / a, 1) if a else None


def headline(per_model: dict) -> dict:
    best = min(per_model, key=lambda n: per_model[n]["mean_mae"])
    base = per_model["naive_baseline"]["mean_mae"]
    return {"best_model": best, "best_mean_mae": per_model[best]["mean_mae"], "baseline_mean_mae": base,
            "mae_reduction_vs_baseline_pct": pct(base, per_model[best]["mean_mae"])}


def main():
    t0 = time.time()
    if not xgb_forecast.available():
        msg = ("xgboost is not importable here (BLOODLINE_XGBOOST=0, package missing, or on macOS no OpenMP: "
               "`brew install libomp`), so the results would leave out the XGBoost model.")
        if os.getenv("BLOODLINE_EVAL_ALLOW_NO_XGBOOST") != "1":
            sys.exit("ERROR: " + msg + " Set BLOODLINE_EVAL_ALLOW_NO_XGBOOST=1 to write results without it.")
        print("WARNING: " + msg, file=sys.stderr)
    bank_name, series, donors = seeded_demo()

    demo_fc = ev.forecast_table(series, include_sarima=True, include_xgboost=True, holdout=14, key_prefix="demo")
    matching = ev.verify_matching(donors)

    robust = robustness_series()
    robust_rows = []
    for b in range(ROBUST_BANKS):
        t = ev.forecast_table({g: robust[(b, g)] for g in BLOOD_GROUP_BASELINE}, include_sarima=True, include_xgboost=True,
                              holdout=ROBUST_HOLDOUT, key_prefix=f"robust-{b}")
        for r in t["rows"]:
            robust_rows.append({**r, "bank": f"synthetic-bank-{b + 1}"})
    robust_summary = ev.model_summary(robust_rows)
    tuning = [e["tuning"] for e in xgb_forecast._cache.values() if e.get("tuning")]

    robust_by_name = {f"{k[0]}-{k[1]}": s for k, s in robust.items()}
    with ProcessPoolExecutor(max_workers=WORKERS) if WORKERS > 1 else _Inline() as pool:
        shortage = ev.shortage_detection(series, model="selected", map_fn=pool.map)
        robust_shortage = ev.shortage_detection(robust_by_name, model="selected", map_fn=pool.map)
    shortage_fast = ev.shortage_detection(series)
    robust_shortage_fast = ev.shortage_detection(robust_by_name)

    results = {
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "data_note": "ALL DATA IS SYNTHETIC (simulated demand, fictional banks and donors). These numbers measure the "
                     "pipeline on simulated data, not clinical or real-world accuracy.",
        "runtime_seconds": None,
        "models": {k: NAMES[k] for k in NAMES},
        "demo_bank": {
            "bank": bank_name, "days_per_group": int(len(next(iter(series.values())))), "holdout_days": 14,
            "forecast": demo_fc, "headline": headline(demo_fc["summary"]["per_model"]),
        },
        "robustness": {
            "banks": ROBUST_BANKS, "days_per_group": ROBUST_DAYS, "holdout_days": ROBUST_HOLDOUT, "start": ROBUST_START,
            "rows": robust_rows, "per_model": robust_summary, "headline": headline(robust_summary),
            "shortage_detection": robust_shortage,
            "shortage_detection_exp_smoothing": robust_shortage_fast,
        },
        "shortage_detection": shortage,
        "shortage_detection_exp_smoothing": shortage_fast,
        "matching": matching,
        "xgboost": {"available": xgb_forecast.available(), "max_trees": xgb_forecast.MAX_ROUNDS,
                    "grid": xgb_forecast.GRID, "validation_days": xgb_forecast.VALIDATION_DAYS,
                    "default_trees": xgb_forecast.N_ESTIMATORS, "features": xgb_forecast.FEATURES,
                    "explanations": "TreeSHAP via booster.predict(pred_contribs=True)",
                    "chosen_settings": tuning_summary(tuning)},
    }
    results["runtime_seconds"] = round(time.time() - t0, 1)

    docs = REPO / "docs"
    (docs / "evaluation-results.json").write_text(json.dumps(results, indent=2, default=float) + "\n", encoding="utf-8")
    (docs / "evaluation-results.md").write_text(render_md(results), encoding="utf-8")
    print(render_summary(results))
    print(f"Wrote docs/evaluation-results.md and docs/evaluation-results.json in {results['runtime_seconds']} s.")
    try:
        os.unlink(_DB_PATH)
    except OSError:
        pass


# ---------------------------------------------------------------------------------- report
def f2(x):
    return "—" if x is None else f"{x:.2f}"


def render_summary(r) -> str:
    rob, demo, sd = r["robustness"]["headline"], r["demo_bank"]["headline"], r["shortage_detection"]
    lines = [
        f"1. Best forecaster: {NAMES[rob['best_model']]} with mean MAE {rob['best_mean_mae']:.2f} units/day over "
        f"{r['robustness']['banks'] * 8} synthetic series ({r['robustness']['holdout_days']}-day holdout), "
        f"{rob['mae_reduction_vs_baseline_pct']}% lower than the naive baseline ({rob['baseline_mean_mae']:.2f}).",
        f"2. On the demo bank's 14-day holdout (the live Evaluation page's protocol) the best is {NAMES[demo['best_model']]} "
        f"(MAE {demo['best_mean_mae']:.2f} vs baseline {demo['baseline_mean_mae']:.2f}, "
        f"{demo['mae_reduction_vs_baseline_pct']}% lower).",
        f"3. Shortage flags, forecast with the app's own model selection, reach F1 {sd['f1']} (precision {sd['precision']}, "
        f"recall {sd['recall']}) on {sd['cases']} simulated demo-bank cases; donor matching {'passes' if r['matching']['passed'] else 'FAILS'} every SRS rule check.",
    ]
    return "\n".join(lines)


def model_table(per_model: dict) -> str:
    out = ["| Model | Mean MAE | Mean RMSE | Groups won | MAE vs baseline |", "|---|---:|---:|---:|---:|"]
    base = per_model["naive_baseline"]["mean_mae"]
    for n, m in sorted(per_model.items(), key=lambda kv: kv[1]["mean_mae"]):
        rel = pct(base, m["mean_mae"])
        out.append(f"| {NAMES.get(n, n)} | {m['mean_mae']:.3f} | {m['mean_rmse']:.3f} | {m['wins']} / {m['groups']} | "
                   f"{'—' if n == 'naive_baseline' else f'{-rel:+.1f}%'} |")
    return "\n".join(out)


def group_table(rows: list, names: list) -> str:
    head = "| Group | " + " | ".join(f"{NAMES[n].split(' (')[0]} MAE / RMSE" for n in names) + " | Selected |"
    out = [head, "|---|" + "---:|" * len(names) + "---|"]
    for r in rows:
        cells = []
        for n in names:
            m = next((x for x in r["models"] if x["name"] == n), None)
            cell = f"{m['mae']:.2f} / {m['rmse']:.2f}" if m else "—"
            cells.append(f"**{cell}**" if n == r["selected"] else cell)
        out.append(f"| {r['blood_group']} | " + " | ".join(cells) + f" | {NAMES[r['selected']].split(' (')[0]} |")
    return "\n".join(out)


def render_md(r) -> str:
    demo, rob, sd, mt = r["demo_bank"], r["robustness"], r["shortage_detection"], r["matching"]
    names = [n for n in NAMES if n in demo["forecast"]["summary"]["per_model"]]
    cm, rcm = sd["confusion"], rob["shortage_detection"]["confusion"]
    sdf, rsdf = r["shortage_detection_exp_smoothing"], rob["shortage_detection_exp_smoothing"]
    used = lambda d: ", ".join(f"{NAMES[k].split(' (')[0]} {v}" for k, v in d["models_used"].items())
    xg = r["xgboost"]
    cs = xg["chosen_settings"]
    by_group = defaultdict(lambda: defaultdict(list))
    for row in rob["rows"]:
        for m in row["models"]:
            by_group[row["blood_group"]][m["name"]].append(m["mae"])
    rob_group = ["| Group | " + " | ".join(NAMES[n].split(" (")[0] for n in names) + " |", "|---|" + "---:|" * len(names)]
    for g in BLOOD_GROUP_BASELINE:
        vals = {n: float(np.mean(by_group[g][n])) for n in names if by_group[g][n]}
        best = min(vals, key=vals.get)
        rob_group.append(f"| {g} | " + " | ".join((f"**{vals[n]:.2f}**" if n == best else f"{vals[n]:.2f}") if n in vals else "—"
                                                  for n in names) + " |")
    return f"""# Evaluation results

> **Synthetic data.** Every number on this page is measured on SIMULATED demand, fictional blood banks and
> fictional donors. It shows how the pipeline behaves, not real-world or clinical accuracy.

Generated by `make evaluate` (`code/backend/scripts/run_evaluation.py`) on {r['generated_at']} in {r['runtime_seconds']} s.
Raw numbers: [`evaluation-results.json`](evaluation-results.json).

## Summary

{render_summary(r)}

## 1. Forecast error

All models are scored on the same chronological holdout. Every prediction is one step ahead and sees only
earlier days; SARIMA and XGBoost are trained on the days before the holdout window, so there is no leakage.
Errors are in units per day; lower is better. The app selects, per blood group, the model with the lowest MAE.

### Robustness set: {rob['banks']} synthetic banks × 8 blood groups, {rob['days_per_group']} days, last {rob['holdout_days']} days held out

{model_table(rob['per_model'])}

Mean MAE by blood group (bold = lowest):

{chr(10).join(rob_group)}

### Demo bank ({demo['bank']}): {demo['days_per_group']} days, last {demo['holdout_days']} days held out

Same synthetic generator and 14-day protocol as the Evaluation page of the live demo (the live demo bank's history differs slightly).

{model_table(demo['forecast']['summary']['per_model'])}

{group_table(demo['forecast']['rows'], names)}

Two weeks per group is a small sample, so ranks on the demo bank can differ from the robustness set.

## 2. Shortage-risk detection

For each of the last {sd['origins']} forecast origins per series, the 7-day demand is forecast from earlier data only
**with the same model selection the app uses for risk**: baseline, exponential smoothing, SARIMA and tuned XGBoost
are compared on a 14-day backtest ending at the origin, and the lowest-MAE model forecasts. The LOW / MODERATE / HIGH
rule is then applied with stock simulated at 0.7× to 1.3× of the demand that actually followed (historical stock is
not recorded). A case is flagged when the rule says MODERATE or HIGH.

| Dataset | Cases | Precision | Recall | F1 | Accuracy | TP / FP / FN / TN |
|---|---:|---:|---:|---:|---:|---|
| Demo bank | {sd['cases']} | {sd['precision']} | {sd['recall']} | {sd['f1']} | {sd['accuracy']} | {cm['tp']} / {cm['fp']} / {cm['fn']} / {cm['tn']} |
| Robustness set | {rob['shortage_detection']['cases']} | {rob['shortage_detection']['precision']} | {rob['shortage_detection']['recall']} | {rob['shortage_detection']['f1']} | {rob['shortage_detection']['accuracy']} | {rcm['tp']} / {rcm['fp']} / {rcm['fn']} / {rcm['tn']} |

Models chosen at the forecast origins: demo bank {used(sd)}; robustness set {used(rob['shortage_detection'])}.

For comparison, the fast check the live Evaluation page runs (exponential smoothing at every origin, since re-running
model selection {sd['origins']} times per group is too slow for the free server) gives F1 {sdf['f1']} on the demo bank
(precision {sdf['precision']}, recall {sdf['recall']}) and F1 {rsdf['f1']} on the robustness set
(precision {rsdf['precision']}, recall {rsdf['recall']}).

## 3. Donor matching rule checks

`match_donors` is checked against an independent copy of the SRS compatibility table for all 8 recipient groups
on the {mt['donors']} seeded synthetic donors.

| Check | Result |
|---|---|
| Compatibility table equals the SRS table | {'pass' if mt['compatibility_table_matches_srs'] else 'FAIL'} |
| Donors returned who break a rule (incompatible, unavailable, no consent, in cooldown) | {mt['violations']} |
| Eligible donors left out | {mt['omissions']} |
| Compatible donors correctly excluded (unavailable / no consent / cooldown) | {mt['excluded_compatible_donors']['unavailable']} / {mt['excluded_compatible_donors']['no_consent']} / {mt['excluded_compatible_donors']['cooldown']} |
| Overall | **{'PASS' if mt['passed'] else 'FAIL'}** |

## XGBoost model

One thread, at most {xg['max_trees']} trees of depth 2 to 4. Features: {', '.join('`' + f + '`' for f in xg['features'])}.

**Tuning without leakage.** For every series the training objective (squared or absolute error), tree depth (2, 3, 4)
and learning rate (0.05, 0.1) are chosen on the last {xg['validation_days']} days of the *training* data, with early
stopping setting the tree count. The holdout window that the tables above score is never seen while tuning.
Series too short for a validation slice keep the defaults ({xg['default_trees']} trees, depth 3, squared error).
Settings chosen across the {cs.get('series', 0)} evaluated series: objective {counts(cs.get('objective'))};
depth {counts(cs.get('max_depth'))}; learning rate {counts(cs.get('eta'))}; median {cs.get('median_trees')} trees (number of series in brackets).
Explanations: {r['xgboost']['explanations']} (no `shap` dependency); the Forecast page shows the top five
contributions and the global feature importance.
"""


if __name__ == "__main__":
    main()
