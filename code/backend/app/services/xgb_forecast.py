"""XGBoost demand forecaster with built-in TreeSHAP explanations.

A gradient-boosted tree regressor predicts tomorrow's demand from lagged demand, rolling statistics
and calendar features. It is compared with the baseline, exponential smoothing and SARIMA on the
same chronological holdout, and used only when it has the lowest error.

No leakage: the features for day t are built from demand on days before t (lags, rolling windows)
plus the calendar of day t itself, which is known in advance. In the holdout evaluation the model is
trained only on days before the holdout window; each holdout day is then predicted one step ahead
from the actual earlier demand, the same protocol the other candidates use.

Tuning, also without leakage: the training objective (squared or absolute error), tree depth and
learning rate are chosen on a validation slice at the END OF THE TRAINING DATA (the 6 weeks before the
holdout, or a third of the rows for short series), with the number of trees set by early stopping
there. The holdout window is never seen while tuning; it only scores the chosen model. The forecasting
model reuses the chosen settings.

Multi-day forecasts are recursive: each predicted day is appended to the history and feeds the lags
and rolling windows of the next day.

Explanations use XGBoost's own TreeSHAP (`predict(..., pred_contribs=True)`), not the heavy `shap`
package. For every forecast day the contributions plus the base value add up exactly to the
prediction, so summing them over the horizon explains the forecast total.

Kept small for a 512 MB server: at most 200 trees of depth <= 4, one thread, a 12-setting search, trained lazily and cached
in memory per (bank, blood group) with a TTL. BLOODLINE_XGBOOST=0 switches it off; if xgboost is
missing, fails, or a series is shorter than XGB_MIN_OBS days, callers fall back to the other models.
"""
import datetime as dt
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import numpy as np
import pandas as pd

from .holidays import is_holiday

NAME = "xgboost"
XGB_MIN_OBS = 60
LAGS = (1, 2, 3, 7, 14)
WINDOWS = (7, 14)
MAX_LAG = 14
FEATURES = (
    [f"lag_{k}" for k in LAGS]
    + [f"roll_{s}_{w}" for w in WINDOWS for s in ("mean", "std")]
    + ["day_of_week", "is_weekend", "month", "day_of_month", "is_holiday"]
)
LABELS = {
    "lag_1": "Demand yesterday", "lag_2": "Demand 2 days ago", "lag_3": "Demand 3 days ago",
    "lag_7": "Demand 7 days ago", "lag_14": "Demand 14 days ago",
    "roll_mean_7": "Average demand, last 7 days", "roll_std_7": "Day-to-day variability, last 7 days",
    "roll_mean_14": "Average demand, last 14 days", "roll_std_14": "Day-to-day variability, last 14 days",
    "day_of_week": "Day of the week", "is_weekend": "Weekend", "month": "Month of the year",
    "day_of_month": "Day of the month", "is_holiday": "Holiday or festival",
}
N_ESTIMATORS = 150  # default when a series is too short to tune; MAX_ROUNDS caps tuned models
MAX_ROUNDS = 200
EARLY_STOP = 25
VALIDATION_DAYS = 42
MIN_TUNE_ROWS = 30  # fit rows left before the validation slice
GRID = [
    {"objective": o, "max_depth": d, "eta": e}
    for o in ("reg:squarederror", "reg:absoluteerror") for d in (2, 3, 4) for e in (0.05, 0.1)
]
PARAMS = {
    "objective": "reg:squarederror", "max_depth": 3, "eta": 0.05, "min_child_weight": 3,
    "subsample": 1.0, "lambda": 1.0, "nthread": 1, "seed": 0, "verbosity": 0,
}
MAX_HORIZON = 60
TOP_K = 5

_lock = threading.Lock()
_cache: dict = {}            # series key -> {"fp", "at", "eval", "booster", "importance"}
_MAX_CACHE = 256
_pending: set = set()
_executor: Optional[ThreadPoolExecutor] = None
_import_ok: Optional[bool] = None


def enabled() -> bool:
    return os.getenv("BLOODLINE_XGBOOST", "1") != "0"


def available() -> bool:
    """Enabled by the env flag and importable (the native library can fail to load, e.g. no OpenMP)."""
    global _import_ok
    if not enabled():
        return False
    if _import_ok is None:
        try:
            import xgboost  # noqa: F401
            _import_ok = True
        except Exception:
            _import_ok = False
    return _import_ok


def _ttl() -> float:
    try:
        return float(os.getenv("BLOODLINE_XGBOOST_TTL", "21600"))  # 6 hours
    except ValueError:
        return 21600.0


# ---------------------------------------------------------------------------------- features
def _dates_for(series: pd.Series, dates=None) -> pd.DatetimeIndex:
    """Dates for each observation. Uses `dates`, else a DatetimeIndex on the series, else assumes the
    series is daily and ends today (only the calendar features depend on this)."""
    if dates is not None:
        return pd.DatetimeIndex(pd.to_datetime(list(dates)))
    if isinstance(series.index, pd.DatetimeIndex):
        return series.index
    end = pd.Timestamp(dt.date.today())
    return pd.date_range(end=end, periods=len(series), freq="D")


def feature_row(history, day) -> list:
    """Features for predicting demand on `day`, given demand on the days strictly before it.
    `history` must hold at least MAX_LAG values; only its tail is used."""
    h = np.asarray(history, dtype=float)
    if len(h) < MAX_LAG:
        raise ValueError(f"need at least {MAX_LAG} days of history")
    row = [h[-k] for k in LAGS]
    for w in WINDOWS:
        tail = h[-w:]
        row += [float(tail.mean()), float(tail.std())]
    day = pd.Timestamp(day)
    row += [day.dayofweek, int(day.dayofweek >= 5), day.month, day.day, int(is_holiday(day))]
    return row


def build_features(values, dates) -> tuple:
    """Supervised rows for every day t >= MAX_LAG: X[i] uses only values[:t], y[i] = values[t].
    Returns (X, y, target_index)."""
    v = np.asarray(values, dtype=float)
    dates = pd.DatetimeIndex(dates)
    idx = list(range(MAX_LAG, len(v)))
    X = np.array([feature_row(v[:t], dates[t]) for t in idx], dtype=float).reshape(len(idx), len(FEATURES))
    return X, v[MAX_LAG:].copy(), np.array(idx)


def _train(X, y, params=None, rounds=N_ESTIMATORS):
    import xgboost as xgb

    return xgb.train({**PARAMS, **(params or {})}, xgb.DMatrix(X, label=y, feature_names=FEATURES), num_boost_round=rounds)


def tune(X, y) -> dict:
    """Pick objective, depth and learning rate on the last VALIDATION_DAYS rows of the TRAINING data
    (early stopping sets the tree count). Callers pass training rows only, so the holdout is unseen.
    Falls back to the defaults when the series is too short to hold out a validation slice."""
    import xgboost as xgb

    n = len(y)
    val = min(VALIDATION_DAYS, n // 3)
    default = {"params": {}, "rounds": N_ESTIMATORS, "tuned": False}
    if n - val < MIN_TUNE_ROWS or val < 7:
        return default
    fit_dm = xgb.DMatrix(X[:-val], label=y[:-val], feature_names=FEATURES)
    val_dm = xgb.DMatrix(X[-val:], label=y[-val:], feature_names=FEATURES)
    best = None
    for g in GRID:
        m = xgb.train({**PARAMS, **g}, fit_dm, num_boost_round=MAX_ROUNDS, evals=[(val_dm, "val")],
                      early_stopping_rounds=EARLY_STOP, verbose_eval=False)
        rounds = m.best_iteration + 1
        mae = float(np.mean(np.abs(m.predict(val_dm, iteration_range=(0, rounds)) - y[-val:])))
        if np.isfinite(mae) and (best is None or mae < best["validation_mae"] - 1e-9):
            best = {"params": g, "rounds": rounds, "validation_mae": mae}
    if best is None:
        return default
    return {**best, "validation_days": int(val), "tuned": True}


def _dm(X):
    import xgboost as xgb

    return xgb.DMatrix(np.asarray(X, dtype=float).reshape(-1, len(FEATURES)), feature_names=FEATURES)


# ---------------------------------------------------------------------------------- fit + evaluate
def fit(values, dates, holdout: int = 14) -> Optional[dict]:
    """Holdout evaluation (model trained before the window) plus a model trained on all data for
    forecasting. Returns None if the series is too short or training fails."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n < XGB_MIN_OBS or not available():
        return None
    try:
        X, y, idx = build_features(v, dates)
        start = max(15, n - holdout)
        train = idx < start
        if train.sum() < 20 or (~train).sum() == 0:
            return None
        choice = tune(X[train], y[train])
        eval_model = _train(X[train], y[train], choice["params"], choice["rounds"])
        pred = eval_model.predict(_dm(X[~train]))
        err = pred - y[~train]
        if not np.all(np.isfinite(err)):
            return None
        booster = _train(X, y, choice["params"], choice["rounds"])
        contribs = booster.predict(_dm(X), pred_contribs=True)[:, :-1]
        mean_abs = np.abs(contribs).mean(axis=0)
        importance = sorted(
            ({"feature": f, "label": LABELS[f], "importance": round(float(m), 3)} for f, m in zip(FEATURES, mean_abs)),
            key=lambda r: -r["importance"],
        )
        return {
            "eval": {"mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err ** 2))), "days": int(len(err))},
            "booster": booster, "importance": importance, "holdout_pred": [float(p) for p in pred],
            "tuning": _tuning_summary(choice),
        }
    except Exception:
        return None


def _tuning_summary(choice: dict) -> dict:
    p = {**PARAMS, **choice["params"]}
    out = {"tuned": choice["tuned"], "objective": p["objective"], "max_depth": p["max_depth"], "eta": p["eta"],
           "trees": int(choice["rounds"])}
    if choice["tuned"]:
        out.update(validation_days=choice["validation_days"], validation_mae=round(choice["validation_mae"], 3))
    return out


def forecast(booster, values, dates, horizon: int) -> dict:
    """Recursive multi-step forecast with per-day TreeSHAP contributions."""
    hist = list(np.asarray(values, dtype=float))
    last = pd.Timestamp(pd.DatetimeIndex(dates)[-1])
    preds, contribs, rows = [], [], []
    for k in range(1, horizon + 1):
        row = feature_row(hist, last + pd.Timedelta(days=k))
        c = booster.predict(_dm([row]), pred_contribs=True)[0]
        p = max(float(c.sum()), 0.0)  # contributions + bias = prediction; demand cannot be negative
        preds.append(p)
        contribs.append(c)
        rows.append(row)
        hist.append(p)
    return {"daily": np.array(preds), "contribs": np.array(contribs), "rows": np.array(rows)}


def explain(fc: dict, horizon: int, top_k: int = TOP_K, tuning: Optional[dict] = None) -> dict:
    """Top feature contributions to the forecast total (summed over the horizon), in units."""
    c = fc["contribs"]
    per_feature = c[:, :-1].sum(axis=0)
    base = float(c[:, -1].sum())
    order = np.argsort(-np.abs(per_feature))
    top = [
        {"feature": FEATURES[i], "label": LABELS[FEATURES[i]], "contribution": round(float(per_feature[i]), 2),
         "value_day1": round(float(fc["rows"][0][i]), 2)}
        for i in order[:top_k]
    ]
    rest = float(per_feature[order[top_k:]].sum())
    return {
        "method": "TreeSHAP contributions from XGBoost (pred_contribs), summed over the forecast horizon",
        "horizon_days": horizon,
        "base_value": round(base, 2),
        "predicted_units": round(float(fc["daily"].sum()), 1),
        "top_contributions": top,
        "other_features_contribution": round(rest, 2),
        "daily_forecast": [round(float(x), 2) for x in fc["daily"]],
        "note": "Positive values push the forecast up, negative values push it down (units over the horizon).",
        "tuning": tuning,
    }


# ---------------------------------------------------------------------------------- cache
def _fingerprint(v: np.ndarray, dates) -> tuple:
    return (len(v), round(float(v.sum()), 3), round(float(v[-1]), 3), str(pd.DatetimeIndex(dates)[-1].date()))


def _get_or_fit(key, v, dates, holdout, cached_only):
    fp = _fingerprint(v, dates)
    key = (key if key is not None else fp, holdout)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and hit["fp"] == fp and now - hit["at"] < _ttl():
            return hit
    if cached_only:
        _schedule(key, v, dates, holdout)
        return None
    fitted = fit(v, dates, holdout)
    if fitted is None:
        return None
    entry = {"fp": fp, "at": now, **fitted}
    with _lock:
        if len(_cache) >= _MAX_CACHE:
            _cache.pop(min(_cache, key=lambda k: _cache[k]["at"]))
        _cache[key] = entry
    return entry


def _background_allowed() -> bool:
    return os.getenv("BLOODLINE_XGBOOST_BACKGROUND", "1") != "0"


def _schedule(key, v, dates, holdout):
    """Train in a single background worker so pages covering many series stay fast."""
    global _executor
    if not _background_allowed() or not available() or len(v) < XGB_MIN_OBS:
        return
    with _lock:
        if key in _pending:
            return
        _pending.add(key)
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="xgb-train")

    def job():
        try:
            _get_or_fit(key, v.copy(), dates, holdout, cached_only=False)
        finally:
            with _lock:
                _pending.discard(key)

    _executor.submit(job)


def clear_cache():
    with _lock:
        _cache.clear()


# ---------------------------------------------------------------------------------- public entry
def evaluate(series: pd.Series, horizon: int = 7, dates=None, key=None, holdout: int = 14,
             cached_only: bool = False) -> dict:
    """Candidate result for forecast_demand / the evaluation report.

    Returns {"status": "ok", "mae", "rmse", "days", "forecast", "explanation", "feature_importance"}
    or {"status": <reason>} when XGBoost cannot be used, so callers can fall back."""
    if not enabled():
        return {"status": "disabled"}
    v = np.asarray(series, dtype=float)
    if len(v) < XGB_MIN_OBS:
        return {"status": "insufficient_history", "min_days": XGB_MIN_OBS}
    if not available():
        return {"status": "unavailable"}
    if horizon > MAX_HORIZON:
        return {"status": "horizon_too_long"}
    d = _dates_for(pd.Series(v, index=series.index) if isinstance(series, pd.Series) else pd.Series(v), dates)
    entry = _get_or_fit(key, v, d, holdout, cached_only)
    if entry is None:
        return {"status": "training" if cached_only else "failed"}
    try:
        fc = forecast(entry["booster"], v, d, horizon)
    except Exception:
        return {"status": "failed"}
    return {
        "status": "ok", **entry["eval"], "forecast": fc["daily"],
        "explanation": explain(fc, horizon, tuning=entry.get("tuning")), "feature_importance": entry["importance"],
    }
