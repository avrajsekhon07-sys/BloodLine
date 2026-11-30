# Week 13: Evaluation and Scenarios Pages

> **Week 13 · Evaluation & interface** · Status: completed

## Objective

To show the system's measured performance against the proposal's metrics and to let managers explore what-if situations, inside the interface.

## Work Done

- Added an Evaluation page that computes, from stored data, forecast MAE and RMSE per blood group for each model, shortage-detection precision, recall and F1 on a chronological protocol, an independent check of the donor-matching rules against the SRS, and response times measured from the browser against the SRS targets.
- Added a Scenarios page with a what-if demand slider that re-runs the risk rule without saving anything, and a demo-only option to simulate a shortage and restock; simulated changes are recorded as simulated.
- Redesigned the Screening, Admin and Regional pages of the interface and added a Ctrl/Cmd+K command palette for quick navigation.
- Collected screenshots and evaluation results for the end-semester report.

## Results shown on the Evaluation page

| Measure | Result |
|---|---|
| Best forecasting model | SARIMA for all eight blood groups |
| Shortage-flag F1 | 0.887 |
| Matching-rule violations | 0 |

## Testing

Checked the Evaluation and Scenarios pages for each relevant role in Chrome and compared the numbers with the backtest results.

## Tools and AI assistance

An AI assistant (Claude) was used to write code and help diagnose errors. I chose the metrics to show, designed both pages, tested them in Chrome and checked the results.

## Evidence

| Item | Link |
|---|---|
| Evaluation and Scenarios pages | [ml-pages.js](../../code/frontend/ml-pages.js) |
| Evaluation service | [evaluation.py](../../code/backend/app/services/evaluation.py) |

## Outcome

The project's forecasting, shortage-detection and matching quality can be seen and explained directly in the application.
