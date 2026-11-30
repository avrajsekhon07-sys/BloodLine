# Avraj Singh Sekhon — BloodLine Development Journal

> **BloodLine** — Predictive Blood Shortage & Smart Donor Matching Platform
> Live: <https://bloodline-avrajsekhon-ui.onrender.com> · API docs: <https://bloodline-avrajsekhon-api.onrender.com/docs> · Repository: [avrajsekhon07-sys/BloodLine](https://github.com/avrajsekhon07-sys/BloodLine)

## Student Details

| | |
|---|---|
| **Name** | Avraj Singh Sekhon |
| **Roll Number** | 1024030287 |
| **Project** | BloodLine — Predictive Blood Shortage & Smart Donor Matching Platform |
| **Course** | UCS503 — Software Engineering |
| **Batch** | 3C22 |

## My Contribution

My primary contribution to the BloodLine project focused on the **predictive demand and shortage-analysis pipeline**, followed by backend completion, the user interface and delivery.

| Area | Work |
|---|---|
| **Data** | Synthetic blood-demand data generation (180 days, 8 blood groups) |
| **Forecasting** | 14-day baseline, Simple Exponential Smoothing (SES) and SARIMA; rolling-origin backtesting; MAE and RMSE; lowest-MAE model selection |
| **Shortage risk** | Shortfall calculation; LOW / MODERATE / HIGH classification with explanations |
| **Integration** | Forecasting and risk results connected to the dashboard and donor matching |
| **Backend** | Donation recording, account management, activity log, notifications; unit expiry tracking; multi-bank regional view |
| **Interface** | Role-based dashboard, Evaluation page and what-if scenarios |
| **Security & delivery** | Login rate limiting; CI workflow and repository setup; public deployment on Render and final improvements (map heatmap, demo logins, notifications) |

## Key Results

- SARIMA has the lowest backtest MAE for all eight blood groups on the live data (for example O+: MAE 2.57 against 3.17 for the baseline).
- Making SARIMA fit once instead of twice made it about 20× faster (18.7 s → 0.9 s for O+ locally) with the same backtest errors.
- Shortage-flag F1 of 0.887 and 0 matching-rule violations on the Evaluation page.
- 61 automated tests passing locally and in GitHub Actions.

## Technology

Python 3.12 · FastAPI · SQLAlchemy · Alembic · pandas · NumPy · statsmodels · PostgreSQL (Neon) · HTML/CSS/JavaScript · Leaflet + OpenStreetMap · pytest · ruff · GitHub Actions · Docker · Render

## Weekly Journal

| Week | Topic | Main outcome |
|---|---|---|
| 1 | [Project Analysis](w1-project-analysis.md) | Requirements and workflow of the predictive component understood |
| 2 | [System Design](w2-system-design.md) | Architecture, data flow and relevant tables identified |
| 3 | [Synthetic Demand Data](w3-synthetic-demand-data.md) | Reproducible 180-day dataset for 8 blood groups |
| 4 | [Demand Forecasting](w4-demand-forecasting.md) | 14-day baseline and SES (α = 0.3) forecasts |
| 5 | [Forecast Evaluation](w5-forecast-evaluation.md) | Rolling-origin backtest with MAE and model selection |
| 6 | [Shortage Risk Detection](w6-shortage-risk-detection.md) | Explainable LOW / MODERATE / HIGH rule |
| 7 | [Integration & Testing](w7-integration-testing.md) | Forecast → risk → dashboard → donor matching |
| 8 | [Forecasting Model Research](w8-forecasting-model-research.md) | Plan to add SARIMA as a third candidate |
| 9 | [Requirements (SRS)](w9-requirements-srs.md) | SRS v1.0 forecasting and risk sections |
| 10 | [Evaluation and Matching Design](w10-evaluation-and-matching-design.md) | Evaluation plan for forecasts, shortages and matching |
| 11 | [Integration and Delivery Planning](w11-integration-and-delivery-planning.md) | Prioritised completion, testing and CI plan |
| 12 | [Backend Completion and UI](w12-backend-completion-and-ui.md) | Mandatory SRS requirements, SARIMA + RMSE, new UI |
| 13 | [Evaluation, Security and Git/CI](w13-evaluation-security-and-git.md) | Evaluation page, rate limiting, CI passing, PR merged |
| 14 | [Public Deployment and Final Improvements](w14-deployment-and-final-improvements.md) | Live on Render; SARIMA on every page; map heatmap |
