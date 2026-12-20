import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas, auth
from ..database import get_db
from ..services.forecasting import forecast_demand
from ..services import demo_scope

router = APIRouter(prefix="/forecast", tags=["forecast"])


@router.get("/{blood_bank_id}/{blood_group}", response_model=schemas.ForecastOut)
def get_forecast(
    blood_bank_id: str,
    blood_group: str,
    horizon_days: int = 7,
    db: Session = Depends(get_db),
    user: models.UserAccount = Depends(auth.require_roles("blood_bank_manager", "system_admin")),
):
    demo_scope.bank(db, user, blood_bank_id)
    rows = (
        demo_scope.demand(db, user)
        .filter(
            models.DemandHistory.blood_bank_id == blood_bank_id,
            models.DemandHistory.blood_group == blood_group,
        )
        .order_by(models.DemandHistory.date)
        .all()
    )
    if len(rows) < 20:
        raise HTTPException(400, "Not enough demand history to forecast (need at least 20 days). Run the safe `python -m app.bootstrap` command to add synthetic demand history.")

    df = pd.DataFrame([{"date": r.date, "units_demanded": r.units_demanded} for r in rows])
    # One group: always compare SARIMA, and train XGBoost now if it is not cached yet.
    result = forecast_demand(df, horizon_days=horizon_days, force_sarima=True, use_xgboost=True,
                             series_key=(blood_bank_id, blood_group))

    # persist the prediction so it's auditable
    pred = models.Prediction(
        blood_bank_id=blood_bank_id,
        blood_group=blood_group,
        model_name=result["model_name"],
        horizon_days=horizon_days,
        predicted_units=result["predicted_units"],
        baseline_units=result["baseline_units"],
        mae_vs_baseline=result.get("selected_mae"),
    )
    db.add(pred)
    db.commit()

    return schemas.ForecastOut(
        blood_group=blood_group,
        model_name=result["model_name"],
        horizon_days=horizon_days,
        predicted_units=result["predicted_units"],
        baseline_units=result["baseline_units"],
        baseline_model_name=result["baseline_model_name"],
        improvement_over_baseline_pct=result["improvement_over_baseline_pct"],
        mae_baseline=result.get("mae_baseline"),
        mae_candidate=result.get("mae_candidate"),
        rmse_baseline=result.get("rmse_baseline"),
        rmse_candidate=result.get("rmse_candidate"),
        backtest_days=result.get("backtest_days"),
        candidates=result.get("candidates"),
        xgboost_status=result.get("xgboost_status"),
        explanation=result.get("explanation"),
        feature_importance=result.get("feature_importance"),
    )
