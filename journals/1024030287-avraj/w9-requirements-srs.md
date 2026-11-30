# Week 9: Software Requirements Specification

> **Week 9 · Requirements** · Status: completed

## Objective

To compile the complete requirements of the BloodLine platform into a Software Requirements Specification so that design, implementation and testing can be checked against it.

## Work Done

- Compiled the SRS (version 1.0) for BloodLine in the IEEE format, collecting each member's requirements for their area and editing them into one consistent document. I wrote the sections on demand forecasting (FR-FCST), shortage-risk detection (FR-RISK) and the synthetic demand data myself.
- Described the six user classes (donors, hospital coordinators, inventory staff, blood-bank manager, medical staff, system administrator) and what each role may do.
- Organised the numbered functional requirements by feature: authentication (FR-AUTH), inventory (FR-INV), demand forecasting (FR-FCST), shortage risk (FR-RISK), donor matching (FR-MATCH), requests, screening, notifications, reports and regional view, donor portal and administration.
- Specified the shortage-risk rule: shortfall = forecast demand - current stock; LOW if shortfall <= 0, MODERATE up to 25% of stock, HIGH above 25% or when stock is zero and demand is expected.
- Included the donor-compatibility table and the matching rules (compatible group, availability, consent, cooldown period).
- Documented the data model (users, donors, blood banks, inventory, transactions, demand history, predictions, alerts, requests, screening records).
- Added the non-functional requirements (inventory update within 1 s, dashboard within 3 s and donor search within 2 s for up to 50 users), security requirements and business rules, such as final donor clearance by medical staff only and simulated data never being presented as real.
- Checked the document for consistent numbering, terminology and cross-references.

## Key Learning

An SRS is only useful if every requirement is numbered, testable and written the same way, so that later design, code and tests can point back to it.

## Evidence

| Item | Link |
|---|---|
| SRS v1.0 | [BloodLine_SRS 2.pdf](../../docs/BloodLine_SRS%202.pdf) |

## Outcome

SRS version 1.0 was compiled and added to the repository. It became the checklist for the later implementation and evaluation work.
