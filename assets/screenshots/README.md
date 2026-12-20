# BloodLine screenshots

Genuine captures from a local run of the application (FastAPI API + static frontend) using the synthetic demo
fixture (`python -m app.bootstrap_demo`, the same data as the live demo). Taken with headless Chrome at a
1600 × 1100 viewport in the light theme unless noted, after charts and forecasts finished rendering.

- `landing.png`, `landing-dark.png`, `landing-mobile.png` — public landing page (light, dark, 390 px phone)
- `login.png` — sign-in page with the one-click demo roles
- `dashboard.png` — manager Overview: KPI row, inventory droplets, shortage exposure
- `inventory.png` — Inventory page
- `forecasting.png` — Forecast page: model comparison (incl. XGBoost), "Why this forecast?" TreeSHAP panel and global feature importance
- `shortage-risk.png` — Shortage risk page
- `donor-matching.png` — donor recommendations opened from a critical shortage
- `regional-analytics.png` — Regional page with the stock heatmap and shortage map
- `evaluation.png` — Evaluation page (MAE/RMSE per model and group, shortage F1, matching checks)

All demand data shown is synthetic. Keep the synthetic/demo data labels visible if replacing these captures.
