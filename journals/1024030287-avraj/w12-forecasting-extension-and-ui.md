# Week 12: Extending the Forecasting and Redesigning the Interface

> **Week 12 · Forecasting & UI** · Status: completed

## Objective

To strengthen the forecasting evaluation and replace the basic interface with a polished role-based one.

## Work Done

- Extended the forecasting pipeline: added RMSE next to MAE and a SARIMA(1,0,1)(1,0,1,7) model as a third candidate. All three models are compared on the same chronological, leakage-free backtest and the lowest-MAE model is selected automatically.
- Kept the forecasting API unchanged, so the dashboard and risk pages picked up SARIMA without any other change.
- Replaced the interface with a role-based dashboard: dark and light themes, liquid blood-group tiles, gauges, donut and interactive charts, a donor picker for demo logins and a notification bell.
- Showed the forecast of each model side by side on the Forecast page, with the selected model and its MAE and RMSE labelled.
- Ran the application locally and tested the main flows for each role in Chrome, reporting the problems found to the team.

## Model comparison

| Model | What it captures |
|---|---|
| 14-day baseline | Recent average level |
| SES (α = 0.3) | Recent level, weighting newer days more |
| SARIMA(1,0,1)(1,0,1,7) | Level plus the weekly weekday/weekend pattern |

## Tools and AI assistance

An AI assistant (Claude) was used to generate and refactor code and to help troubleshoot. I decided how the models would be compared, designed the layout of each role's dashboard, tested each role in Chrome and integrated the changes into the project.

## Evidence

| Item | Link |
|---|---|
| Forecasting (SARIMA, RMSE) | [forecasting.py](../../code/backend/app/services/forecasting.py) |
| Role-based UI | [index.html](../../code/frontend/index.html) |

## Outcome

Forecasts are now compared across three models with two error metrics, and every role has a clear, modern dashboard.
