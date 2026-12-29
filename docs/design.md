# TPMS design

Training & Placement Management System, built from the use case analysis report (UC-01 to UC-10).

## Goal
Lab 1 delivers authentication, authorization and the four highest priority services. Lab 2 adds the fifth and sixth service through a multi-agent workflow.

| Lab | Service | Use case | Package |
|---|---|---|---|
| 1 | Authentication and authorization | UC-01 and login | `app/auth` |
| 1 | Drive posting and publishing | UC-02 | `app/drives` |
| 1 | Drive application | UC-03 | `app/applications` |
| 1 | Shortlisting | UC-04 | `app/shortlisting` |
| 1 | Interview scheduling | UC-05 | `app/interviews` |
| 2 | Offer issue | UC-06 | `app/offers` |
| 2 | Offer response | UC-07 | `app/offers` |

UC-08, UC-09 and UC-10 are out of scope.

## Approaches considered
1. **One Flask app with one package per service (chosen).** Shortlisting and offer acceptance must change several tables in one transaction, which a single database makes simple.
2. **Separate microservices.** Independent deployment, but needs distributed transactions and more infrastructure than the use cases ask for.

Stack: Flask, SQLAlchemy, Jinja, SQLite, pytest.

## Structure
Each package has `service.py` (rules and database work, no HTTP) and `routes.py` (forms, role checks, templates). A broken rule raises `ServiceError`, which the route shows to the user.

## Decisions not covered by the use cases
- UC-02 needs an approved company and UC-03 a verified student, but no use case sets either, so `app/approvals` lets the TPO do both.
- Email is written to the `notification` table. In development mode a local outbox page shows it. No real email is sent.
- A drive counts as closed when the TPO closes it or its deadline has passed.
- Editing academic details after verification sends the profile back for verification.
- Money is stored as whole rupees per year.
