# Week 12: Backend Completion

## Objective

To complete the mandatory SRS requirements that were still missing from the backend.

## Work Done

- Implemented donation recording (FR-INV-5): a donation is accepted only after medical staff screen the donor as eligible and the cooldown has passed; it updates the last donation date and increases stock.
- Added administrator account management (create, deactivate, change role) and an activity log of logins, stock changes and admin actions (FR-ADM-1, FR-ADM-2).
- Added in-app donor notifications sent only to donors who pass the matching rules (FR-NOTE-1).
- Added unit-level expiry tracking (FR-INV-6) and a multi-bank regional stock and risk API with redistribution suggestions that always need human approval (FR-REG-1).
- Added Docker Compose for running the full system locally.
- Fixed three defects found during review: an alert was stored on every dashboard load, a screening result overwrote the donor's last donation date, and first-time donors were shown as "999 days since last donation".

## Testing

Backend tests were written for donations, account management, notifications and the regional API, using a separate test database.

## Evidence

| Item | Link |
|---|---|
| Donations | [donations.py](../../code/backend/app/routers/donations.py) |
| Account management | [admin_users.py](../../code/backend/app/routers/admin_users.py) |
| Notifications | [notifications.py](../../code/backend/app/routers/notifications.py) |
| Unit expiry | [units.py](../../code/backend/app/routers/units.py) |
| Regional API | [regional.py](../../code/backend/app/routers/regional.py) |

## Key Learning

[To be written by Kyna.]

## Outcome

The backend covers the mandatory SRS requirements for donations, administration, notifications, unit expiry and the regional view.
