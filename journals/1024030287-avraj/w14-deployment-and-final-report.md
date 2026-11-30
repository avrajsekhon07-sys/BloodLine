# Week 14: Public Deployment and Final Report

> **Week 14 · Deployment & report** · Status: completed

## Objective

To deploy BloodLine publicly so it can be demonstrated without a local setup, fix the problems found while using the live version, and complete the end-semester report.

## Work Done

### Deployment

- Deployed the application on Render's free tier: the frontend as a static site and the API as a Docker web service, with a Neon PostgreSQL database. Pushes to `master` redeploy both services automatically.
  - Frontend: <https://bloodline-avrajsekhon-ui.onrender.com>
  - API documentation: <https://bloodline-avrajsekhon-api.onrender.com/docs>
- Enabled demo mode so the one-click demo logins for every role are always available on the live site.
- Found that the dashboard stayed blank for more than 90 seconds on the live server because fitting SARIMA was too slow for the free CPU. SARIMA was fitted twice per series (once for the backtest and once for the forecast); it now fits once and continues the forecast from the same model, which made it about 20 times faster (18.7 s to 0.9 s for O+ locally) with the same backtest errors. SARIMA is also fitted for every bank and blood group in the background after start-up, so the Forecast, Shortage risk, Regional and Evaluation pages all show SARIMA and load in a few seconds.

### Interface improvements

- Added a "Waking up the server" message, shown while the free server starts after inactivity, instead of a blank page.
- Replaced the bank diagram on the Regional page with an interactive OpenStreetMap map (Leaflet) showing each blood bank and a shortage heatmap that can be filtered by blood group.
- Simplified alerts in the interface to in-app notifications, added a Delete link to donor alerts and fixed alert times that were shown 5.5 hours early (server times are UTC).
- Updated the README to describe the live deployment.

### End-semester report

- Compiled the end-semester report in the UCS503 format: project selection, analysis (use cases, activity and swimlane diagrams, DFD levels 0–2, SRS, user stories and story cards), design (class, sequence, collaboration and state diagrams), implementation (component and deployment diagrams, screenshots) and testing (test plan, test cases and peer test reports).
- Redrew the diagrams with straight, non-crossing lines, kept the report to about 28 pages and also prepared a LaTeX version.

## Testing

Checked the live site in Chrome for each role after every change.

## Tools and AI assistance

An AI assistant (Claude) was used to deploy the application, write changes, draw diagrams and format the report. I created and configured the Render services and their settings, chose which features to add or remove (map heatmap, demo logins, in-app notifications only), tested the live site for each role, decided the report's structure and content, and reviewed every chapter.

## Outcome

BloodLine is publicly accessible with one-click demo accounts, a faster dashboard and a map-based regional view, and the end-semester report is complete.
