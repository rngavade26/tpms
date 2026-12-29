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

Stack: Flask, SQLAlchemy, Jinja, SQLite, fpdf2, pytest.

## Structure
Each package has `service.py` (rules and database work, no HTTP) and `routes.py` (forms, role checks, templates). A broken rule raises `ServiceError`, which the route shows to the user.

## Decisions not covered by the use cases
- UC-02 needs an approved company and UC-03 a verified student, but no use case sets either, so `app/approvals` lets the TPO do both.
- Email is written to the `notification` table. In development mode a local outbox page shows it. No real email is sent.
- A drive counts as closed when the TPO closes it or its deadline has passed.
- Editing academic details after verification sends the profile back for verification.
- Money is stored as whole rupees per year.
- UC-06 needs candidates with status SELECTED, but no use case sets it, so the recruiter records the interview result in `app/offers` after a candidate's last slot has ended. A round with a recorded result can no longer be rescheduled.
- An offer can be accepted up to the end of its deadline day. An expired offer leaves the application OFFERED, and the recruiter may revise it with a new deadline. Pages work out expiry from the date; the status is stored when a late response is submitted.
- Accepting an offer withdraws the student's other REGULAR applications that are still APPLIED, SHORTLISTED, INTERVIEW_SCHEDULED, SELECTED or OFFERED, with their open offers and future interview slots. DREAM applications and earlier accepted offers stay.
- The offer letter PDF is stored in the offer row, so the letter and the terms are always saved together. It is built with `fpdf2`, whose built-in fonts know only Latin-1. In a designation, long dashes and curly quotes become plain ones, and any other character the letter cannot print is refused, so the letter always matches the preview. In names such characters are printed as `?`.
- Each version of an offer replaces the earlier one. The audit log keeps the CTC, joining date and deadline of every version, the version the student answered, and each automatic withdrawal.
