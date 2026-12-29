# Development: UC-06 Issue Offer and UC-07 Respond to Offer

Developer Agent. Input: `docs/agents/01-plan.md`.

## 1. Files changed

| File | Change |
|---|---|
| `app/offers/service.py` | New. Record a result, check terms, issue and revise, respond, withdraw other applications, letter access |
| `app/offers/letter.py` | New. Builds the PDF letter with `fpdf2` |
| `app/offers/routes.py`, `app/offers/__init__.py` | New. The seven routes of the plan |
| `app/templates/offers_drive.html`, `offer_form.html`, `offers.html`, `offer.html` | New pages |
| `app/models.py` | New tables `RoundResult` and `Offer`; relationships `Application.result` and `Application.offer` |
| `app/interviews/service.py` | A round with a recorded result is locked; only INTERVIEW_SCHEDULED candidates are moved |
| `app/applications/service.py` | `apply` takes the write lock first |
| `app/applications/eligibility.py` | The placement rule is now `blocked_by_placement`, shared with offers |
| `app/drives/service.py` | A round without slots no longer blocks its room |
| `app/__init__.py`, `pyproject.toml`, `uv.lock` | Blueprint registered, `fpdf2` added |
| `base.html`, `applications.html`, `recruiter_drives.html`, `tpo_drives.html`, `dashboard.html`, `style.css` | Links, dashboard text, dialog style |
| `README.md`, `docs/design.md` | Service table and decisions |

## 2. How each acceptance criterion is met

| Criteria | Where |
|---|---|
| AC-1, AC-2 | `result_problem` and `record_result`. The unique `application_id` also prevents a second result |
| AC-3, AC-6, AC-7, AC-10 | `offer_problem`, `check_terms` (version) and `save_offer` |
| AC-4, AC-11 | `build_letter`; `printable` replaces characters outside Latin-1 by `?` |
| AC-5 | `action=preview` calls only `check_terms`, which writes nothing |
| AC-8 | `blocked_by_placement` in `offer_problem` |
| AC-9 | `whole_number` and `near_date` in the route, the business rules in `check_terms` |
| AC-12 | `offer.html` |
| AC-13, AC-15, AC-18 | `respond`; the receipt is `offer.html` for an ACCEPTED offer |
| AC-14 | `withdraw_others` |
| AC-16 | `Offer.shown_status` for pages; `respond` stores EXPIRED |
| AC-17 | `blocked_by_placement` in `respond`. Accepted applications are not in `PENDING`, so they are kept |
| AC-19 | One commit at the end of `respond` |
| AC-20 | `lock_for_write` at the start of `respond` |
| AC-21, AC-22 | `role_required`, `own_application`, `own_offer`, `can_read_letter` |
| AC-23, AC-24 | `preview` in `app/interviews/service.py`; `candidates` already filters by status |
| AC-25 | Existing rule in `eligibility.py`, now checked under the write lock |
| AC-26 | Only new tables, which `create_all` adds |

## 3. Different from the plan

1. `room_taken` in `app/drives/service.py` ignores a round without slots. Without this, a round whose candidates have all withdrawn would keep blocking its room for new drives, which G9 wants to avoid.
2. The placement rule moved into `blocked_by_placement`, so the three places that need it cannot drift apart.
3. After a preview, the confirm button sits in its own form that carries the checked terms. The recruiter sends exactly what was shown.

Effect of the plan worth knowing: `near_date` limits the joining date to 366 days from today.

## 4. Test result

- Existing suite: 109 passed.
- Temporary developer checks, not added to the repository: the full flow over HTTP from interview result to acceptance, expiry and re-issue, and two acceptances at the same moment (one accepted, one refused). All passed.
- A database created with the Lab 1 code was opened with the new code: the two tables were added and the data was kept.
- Not checked: the pages in a real browser, including the confirmation dialogs. AC-19 (failure while saving) was not exercised. Acceptance tests are left to the Test Agent.

## 5. Fix round 1

Input: `docs/agents/05-review.md`.

| Finding | Fix |
|---|---|
| R1 (S3) | `check_terms` turns long dashes and curly quotes into plain ones, before the preview, and refuses a designation that still has non-printable characters or characters outside Latin-1. `build_letter` turns off the `{nb}` placeholder. Names keep the `?` rule of G13 |
| R2 (S2) | The issue and revise entries hold the CTC, joining date and deadline. The response entry holds the version |
| R3 (S1) | `withdraw_others` writes one audit entry for each withdrawn application, with its offer if there is one |
| R7 | The page "Results and offers" leaves out WITHDRAWN applications without a slot, result or offer |
| R8 | Rescheduling a round whose candidates have all withdrawn has its own message |

R4, R5 and R6 are test gaps for the Test Agent. R9 is accepted.

For the Test Agent: `test_ac11_any_name_gives_a_letter` uses the name as the designation too, which R1 now refuses for characters outside Latin-1. It needs a plain designation. The test was not changed.

Test result: 188 passed, 2 failed. The failures are the Devanagari and emoji cases of that test. A temporary script, not added to the repository, also confirmed R1, R7 and R8. It ran the code of R2 and R3 but did not check the audit text, which R4 covers.
