# Week 13: Security, Notifications and CI

## Objective

To harden login security, make notifications reliable and publish the project with automated checks.

## Work Done

- Added login rate limiting: five failed sign-ins per account within 15 minutes returns a "try again later" response.
- Set up Web Push notifications on the server, added logging and a summary of how many pushes were sent, failed or had no subscription.
- Restructured the repository to the course template's layout under `code/` and set up the GitHub repository and branches.
- Added a GitHub Actions CI workflow (lint, tests, Docker build) and pushed the work on a branch with commits grouped by area.
- Fixed the first CI failures: the lint rules were too strict and were reduced to a conservative set, and one API test read stock from the wrong blood bank after the seed data grew to three banks.
- All 4 CI checks passed and pull request #1 was merged into master.

## Evidence

| Item | Link |
|---|---|
| Login rate limiter | [ratelimit.py](../../code/backend/app/services/ratelimit.py) |
| Push notifications | [push.py](../../code/backend/app/services/push.py) |
| CI workflow | [bloodline-ci.yml](../../.github/workflows/bloodline-ci.yml) |

## Key Learning

[To be written by Kyna.]

## Outcome

Login is protected against repeated guessing, and every change to the repository is checked automatically.
