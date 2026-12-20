"""XGBoost forecaster: leakage-free features, fair holdout, explanations and graceful fallback."""
import numpy as np
import pandas as pd
import pytest

from app.services import xgb_forecast as xf
from app.services.forecasting import forecast_demand
from app.services.holidays import is_holiday


def _frame(n=120, seed=0):
    rng = np.random.default_rng(seed)
    d = pd.date_range("2026-01-01", periods=n)
    v = 10 + 3 * (d.dayofweek < 5) + rng.normal(0, 1, n)
    return pd.DataFrame({"date": d, "units_demanded": v})


# ---------------------------------------------------------------- features (no xgboost needed)
def test_feature_row_uses_only_past_values_and_target_calendar():
    hist = np.arange(1, 21, dtype=float)  # 1..20, "today" is the day after 20
    day = pd.Timestamp("2026-01-26")      # Republic Day, a Monday
    row = dict(zip(xf.FEATURES, xf.feature_row(hist, day)))
    assert (row["lag_1"], row["lag_2"], row["lag_3"], row["lag_7"], row["lag_14"]) == (20, 19, 18, 14, 7)
    assert row["roll_mean_7"] == pytest.approx(np.mean(hist[-7:])) and row["roll_std_14"] == pytest.approx(np.std(hist[-14:]))
    assert (row["day_of_week"], row["is_weekend"], row["month"], row["day_of_month"], row["is_holiday"]) == (0, 0, 1, 26, 1)


def test_build_features_has_no_leakage():
    df = _frame(80)
    X, y, idx = xf.build_features(df["units_demanded"], df["date"])
    assert len(X) == len(y) == 80 - xf.MAX_LAG and idx[0] == xf.MAX_LAG and X.shape[1] == len(xf.FEATURES)
    # A shock on day t must not change the features of any row predicting day <= t.
    t = 50
    shocked = df["units_demanded"].to_numpy().copy()
    shocked[t:] += 1000
    X2, y2, _ = xf.build_features(shocked, df["date"])
    upto = idx <= t
    assert np.array_equal(X[upto], X2[upto])
    assert not np.array_equal(X[~upto], X2[~upto])  # later rows do see it, through the lags


def test_holiday_calendar():
    assert is_holiday(pd.Timestamp("2026-08-15")) and is_holiday(pd.Timestamp("2026-11-09"))  # Independence Day, day after Diwali
    assert not is_holiday(pd.Timestamp("2026-07-07"))


# ---------------------------------------------------------------- fallback
def test_disabled_by_env_falls_back_to_existing_models(monkeypatch):
    monkeypatch.setenv("BLOODLINE_XGBOOST", "0")
    monkeypatch.setenv("BLOODLINE_SARIMA", "0")
    f = forecast_demand(_frame(), 7, use_xgboost=True)
    assert [c["name"] for c in f["candidates"]] == ["naive_baseline", "exp_smoothing"]
    assert f["xgboost_status"] == "disabled" and f["explanation"] is None and f["feature_importance"] is None


def test_import_failure_falls_back(monkeypatch):
    monkeypatch.setattr(xf, "_import_ok", False)
    monkeypatch.setenv("BLOODLINE_SARIMA", "0")
    f = forecast_demand(_frame(), 7, use_xgboost=True)
    assert f["xgboost_status"] == "unavailable" and "xgboost" not in [c["name"] for c in f["candidates"]]


def test_short_history_falls_back():
    f = forecast_demand(_frame(xf.XGB_MIN_OBS - 1), 7, use_sarima=False, use_xgboost=True)
    assert f["xgboost_status"] == "insufficient_history" and len(f["candidates"]) == 2


def test_not_requested_keeps_previous_contract():
    f = forecast_demand(_frame(), 7, use_sarima=False)
    assert f["xgboost_status"] == "not_requested" and len(f["candidates"]) == 2


def test_cached_only_never_blocks_on_training():
    xf.clear_cache()
    r = xf.evaluate(_frame()["units_demanded"], 7, dates=_frame()["date"], key=("bank", "A+"), cached_only=True)
    assert r["status"] in ("training", "disabled", "unavailable")  # background training is off in tests


# ---------------------------------------------------------------- model (needs xgboost)
@pytest.fixture
def xgb():
    if not xf.available():  # also covers a present package whose native library cannot load (no OpenMP)
        pytest.skip("xgboost is not importable here")
    xf.clear_cache()
    yield
    xf.clear_cache()


def test_xgboost_compared_on_same_holdout_with_explanation(xgb, monkeypatch):
    monkeypatch.setenv("BLOODLINE_SARIMA", "0")
    f = forecast_demand(_frame(), 7, use_xgboost=True, series_key=("b1", "O+"))
    assert f["xgboost_status"] == "ok"
    names = [c["name"] for c in f["candidates"]]
    assert names == ["naive_baseline", "exp_smoothing", "xgboost"] and sum(c["selected"] for c in f["candidates"]) == 1
    x = next(c for c in f["candidates"] if c["name"] == "xgboost")
    assert x["rmse"] >= x["mae"] > 0 and x["predicted_units"] >= 0
    e = f["explanation"]
    assert len(e["top_contributions"]) == xf.TOP_K and len(e["daily_forecast"]) == 7
    assert {"feature", "label", "contribution", "value_day1"} <= set(e["top_contributions"][0])
    total = e["base_value"] + sum(c["contribution"] for c in e["top_contributions"]) + e["other_features_contribution"]
    assert total == pytest.approx(e["predicted_units"], abs=0.1)  # TreeSHAP is additive
    assert x["predicted_units"] == pytest.approx(e["predicted_units"], abs=0.1)
    imp = f["feature_importance"]
    assert [i["feature"] for i in imp] and sorted(i["feature"] for i in imp) == sorted(xf.FEATURES)
    assert imp == sorted(imp, key=lambda i: -i["importance"])


def test_weekly_pattern_is_learned(xgb):
    r = xf.evaluate(_frame(150)["units_demanded"], 7, dates=_frame(150)["date"])
    assert r["status"] == "ok"
    top = [i["feature"] for i in r["feature_importance"][:3]]
    assert "day_of_week" in top or "is_weekend" in top


def test_holdout_error_ignores_data_after_the_window(xgb):
    # Holdout predictions use a model trained before the window and actual earlier values only,
    # so appending future days changes nothing about how earlier days were evaluated.
    df = _frame(120)
    a = xf.fit(df["units_demanded"].to_numpy()[:100], df["date"][:100], holdout=14)
    xf.clear_cache()
    shocked = df["units_demanded"].to_numpy()[:100].copy()
    shocked[-1] += 500  # the last holdout day: only its own error can change
    b = xf.fit(shocked, df["date"][:100], holdout=14)
    assert a["eval"]["days"] == b["eval"]["days"] == 14
    assert a["holdout_pred"] == pytest.approx(b["holdout_pred"])  # same predictions; only the scored actual moved
    assert b["eval"]["mae"] > a["eval"]["mae"]


def test_tuning_never_sees_the_holdout(xgb):
    # Settings are chosen on a validation slice of the training data, so rewriting every holdout day
    # must leave the chosen objective, depth, learning rate and tree count unchanged.
    df = _frame(200)
    v = df["units_demanded"].to_numpy()
    a = xf.fit(v, df["date"], holdout=14)
    shocked = v.copy()
    shocked[-14:] = shocked[-14:] * 3 + 40
    b = xf.fit(shocked, df["date"], holdout=14)
    assert a["tuning"]["tuned"] and a["tuning"] == b["tuning"]
    assert a["tuning"]["objective"] in ("reg:squarederror", "reg:absoluteerror")
    assert a["tuning"]["trees"] <= xf.MAX_ROUNDS and a["tuning"]["max_depth"] <= 4


def test_short_series_uses_default_settings(xgb):
    df = _frame(xf.XGB_MIN_OBS)
    r = xf.fit(df["units_demanded"].to_numpy(), df["date"], holdout=14)
    assert r is not None and r["tuning"]["tuned"] is False and r["tuning"]["trees"] == xf.N_ESTIMATORS


def test_model_cache_is_reused_per_series(xgb):
    df = _frame()
    xf.evaluate(df["units_demanded"], 7, dates=df["date"], key=("b", "A-"))
    hit = xf.evaluate(df["units_demanded"], 7, dates=df["date"], key=("b", "A-"), cached_only=True)
    assert hit["status"] == "ok"


def test_evaluation_table_includes_xgboost_and_per_model_summary(xgb):
    from app.services import evaluation as ev

    series = {g: pd.Series(_frame(120, seed=k)["units_demanded"].to_numpy(), index=_frame(120)["date"]) for k, g in enumerate(["A+", "O-"])}
    t = ev.forecast_table(series, include_xgboost=True)
    assert all([m["name"] for m in r["models"]] == ["naive_baseline", "exp_smoothing", "xgboost"] for r in t["rows"])
    pm = t["summary"]["per_model"]
    assert set(pm) == {"naive_baseline", "exp_smoothing", "xgboost"} and sum(m["wins"] for m in pm.values()) == 2
