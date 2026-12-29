# Plan: UC-06 Issue Offer and UC-07 Respond to Offer

Planner Agent. Sources: `uc06.tex`, `uc07.tex`, their diagrams and screens, `docs/design.md`, and the code at `f9a0dd5`.

## 1. Scope

One new package, `app/offers`, with both services, as `docs/design.md` already decided. It covers recording the interview result, issuing and revising an offer with a PDF letter, and accepting or declining it.

Out of scope: UC-08 to UC-10, withdrawal by the student, the salary breakdown and the "20 LPA" DREAM limit drawn in the screen prototypes (the use cases do not ask for them).

## 2. Gaps and decisions

| # | Gap | Decision and reason |
|---|---|---|
| G1 | UC-06 needs status SELECTED, but no use case sets it | The recruiter records SELECTED or NOT_SELECTED in `app/offers`. The UC-06 description gives this job to the recruiter. The student is told the outcome (FR-17) |
| G2 | "Interviews have concluded" is not defined | Checked per candidate: status is INTERVIEW_SCHEDULED, there is at least one slot, and every slot has ended |
| G3 | Rescheduling a round (UC-05, A1) sets every candidate in it back to INTERVIEW_SCHEDULED. This would erase SELECTED, OFFERED or ACCEPTED | A round is locked once any of its candidates has a result. WITHDRAWN candidates are dropped from the new slots |
| G4 | No use case says what happens to an application whose offer expired | The offer becomes EXPIRED and the application stays OFFERED. A1 allows changes "prior to student acceptance", so the recruiter may revise an expired offer with a new deadline, which makes it ISSUED again |
| G5 | Nothing runs at midnight to expire offers | Pages work out expiry from the date and show EXPIRED. The stored status changes when a response is submitted, as E1 says. A GET never writes |
| G6 | Is the deadline day included? | Yes, as for drive deadlines. The offer expires when today is after `expires_on` |
| G7 | A1 lets terms change while the student is reading them | `Offer.version` goes up at each revision and the forms carry it. An old version is refused, as with profile approval. This also stops a double click from issuing and then "revising" |
| G8 | "Other pending regular applications" is not defined | REGULAR drives, status APPLIED, SHORTLISTED, INTERVIEW_SCHEDULED, SELECTED or OFFERED. An open offer on them becomes WITHDRAWN too, because E2 would block it anyway. DREAM applications and earlier ACCEPTED ones are not touched |
| G9 | A withdrawn candidate would still hold interview slots and block the room | Their future slots are deleted |
| G10 | UC-06 E1 and UC-07 E2 say "placed in a regular drive"; the profile stores only PLACED | PLACED blocks every non-DREAM offer, the same rule as `eligibility.py`. PLACED students may accept a DREAM offer, as the UC-07 note allows |
| G11 | CTC is a "positive decimal", but the project stores whole rupees | Keep whole rupees. No annual package needs paise |
| G12 | The letter is a file, but a file and a database row cannot be saved in one transaction | The PDF bytes are stored in the offer row. It is a few KB, and letter and terms can never disagree |
| G13 | Python has no PDF writer | Add `fpdf2`. Writing PDF by hand is riskier. Its built-in fonts raise an error for characters outside Latin-1, so those are replaced by `?`. The roll number is always printed. Amounts use "INR" |
| G14 | "Verifiable digital reference number" | The letter prints `Offer.code`. The TPO can open the stored original for any reference and compare. No public verification page |
| G15 | The database has no migrations; `create_all` adds tables but not columns | Only new tables. No new column on an existing table |
| G16 | "Dispatches notices to the TPO" but there can be several | Every ACTIVE TPO is notified |

Not enforced, because no use case asks for it: number of offers against number of openings, and changing a recorded result.

## 3. Status changes

| Application | Offer | Trigger |
|---|---|---|
| INTERVIEW_SCHEDULED to SELECTED or NOT_SELECTED | none | `record_result` |
| SELECTED to OFFERED | new, ISSUED | `save_offer` |
| OFFERED | ISSUED or EXPIRED to ISSUED, version + 1 | `save_offer` (A1) |
| OFFERED to ACCEPTED | ISSUED to ACCEPTED | `respond`, accept |
| OFFERED to DECLINED | ISSUED to DECLINED | `respond`, decline |
| OFFERED | ISSUED to EXPIRED | `respond` after the deadline |
| pending (G8) to WITHDRAWN | ISSUED or EXPIRED to WITHDRAWN | another offer is accepted |

## 4. Data model (`app/models.py`)

- `RoundResult`: `application_id` (FK, unique), `round_no` (last round held), `outcome`, `remarks` (300, optional), `recorded_at`.
- `Offer`: `application_id` (FK, unique), `designation` (120), `ctc` (integer), `joining_date`, `expires_on`, `status` (default ISSUED), `version` (default 1), `issued_at`, `responded_at` (nullable), `letter` (LargeBinary, deferred so lists do not load it; nullable only because the reference needs the id first). Checks: `ctc > 0`, `expires_on < joining_date`.
  - `code`: `OFR-<year>-<id, 4 digits>`. `shown_status`: EXPIRED when ISSUED and today is after `expires_on`, otherwise `status`.
- `Application.offer` and `Application.result`: one-to-one relationships.

## 5. Services

`app/offers/service.py`. Every writing function starts with `lock_for_write()`, checks everything before changing anything, and commits once.

- `record_result(recruiter, application, outcome, remarks)`: rules G1 and G2, outcome must be one of the two. Saves the result, sets the status, notifies the student without the remarks, writes the audit log.
- `check_terms(application, designation, ctc, joining_date, expires_on, version)`: used by preview and save.
  - Application is SELECTED with no offer, or OFFERED with an offer that is ISSUED or EXPIRED.
  - `version` equals the current one (0 when there is no offer).
  - E1: student PLACED and drive not DREAM is refused with a policy message.
  - E2: designation is not empty and at most 120 characters, `ctc >= 1`, joining date after today, `expires_on` today or later and before the joining date. The message names the field.
- `save_offer(recruiter, application, ...same terms)`: runs `check_terms`, creates or updates the offer, flushes to get the id, builds the letter, sets both statuses, notifies the student ("Offer" or "Revised offer" with reference and deadline), audits.
- `respond(student, offer, decision, version, confirmed)`:
  1. Offer must be ISSUED, version must match, decision must be accept or decline, `confirmed` must be true.
  2. E1: after the deadline, save EXPIRED, commit, then raise the error (same pattern as the login lockout).
  3. E2, accept only: PLACED and drive not DREAM is refused.
  4. Accept: offer and application ACCEPTED, `responded_at`, profile PLACED, withdraw the others (G8, G9), notify the recruiter and every ACTIVE TPO, and notify the recruiter of each withdrawn application.
  5. Decline: offer and application DECLINED, `responded_at`, notify the recruiter only. Placement status and other applications stay as they are.
  6. Audit both.
- `can_read_letter(user, offer)`: the student who holds it, the recruiter who owns the drive, or a TPO.

`app/offers/letter.py`: `build_letter(offer)` returns PDF bytes. Content: company, reference, revision number, date, student name, roll number, department, designation, CTC in INR and LPA, joining date, response deadline, how to respond. Plain text only: no HTML or markdown mode.

## 6. Pages and roles

| Route | Role | Purpose |
|---|---|---|
| GET `/drives/<id>/offers` | RECRUITER (owner), TPO read only | Candidates with interview outcome, offer status, letter link; result form for candidates who are ready |
| POST `/recruiter/applications/<id>/result` | RECRUITER (owner) | Record the result |
| GET, POST `/recruiter/applications/<id>/offer` | RECRUITER (owner) | Terms form, prefilled from the opening or the current offer. `action=preview` shows the checked terms, `action=confirm` saves (steps 4 and 5) |
| GET `/offers` | STUDENT | Own offers |
| GET `/offers/<id>` | STUDENT (owner) | Terms and response; after acceptance the printable receipt |
| POST `/offers/<id>/respond` | STUDENT (owner) | Accept or decline |
| GET `/offers/<id>/letter` | any role, `can_read_letter` | PDF download |

- A record of another user gives 404, a wrong role 403, as elsewhere.
- Accept and decline each open a `<dialog>` with a required checkbox `confirm=yes`. The server checks it too.
- An expired or blocked offer shows the reason and no accept button.
- Templates: `offers_drive.html`, `offer_form.html`, `offers.html`, `offer.html`. Reuse `_macros.html` and `style.css`.

## 7. Changes to existing code

- `app/__init__.py`: register the blueprint. `pyproject.toml`, `uv.lock`: `uv add fpdf2`.
- `app/interviews/service.py`, `preview`: when rescheduling, refuse if any candidate of the round has a result, and use only candidates who are still INTERVIEW_SCHEDULED (G3).
- `app/applications/service.py`, `apply`: call `lock_for_write()` first. Placement status can now change, so applying and accepting at the same moment must not leave a placed student with a new REGULAR application.
- Templates: "My offers" in the student menu, offer link in `applications.html`, "Results and offers" link in `recruiter_drives.html` and `tpo_drives.html`, dashboard text for the recruiter.
- `README.md` service table and `docs/design.md` decisions (G1, G4, G8, G12).

Input parsing uses `whole_number` (CTC 1 to 1,000,000,000) and `near_date` from `app/forms.py`.

## 8. Acceptance criteria

UC-06
- AC-1: After all slots of a candidate have ended, the owner can record SELECTED or NOT_SELECTED. The status changes and the student is notified without the remarks.
- AC-2: A result is refused before the last slot has ended, without any slot, for another outcome value, and a second time.
- AC-3: Issuing for a SELECTED candidate creates one ISSUED offer with version 1, sets the application to OFFERED and notifies the student with the reference.
- AC-4: The stored letter starts with `%PDF-`, is built in under 5 seconds, and contains the reference, name, roll number, designation, CTC and both dates.
- AC-5: Preview shows the terms and saves nothing.
- AC-6 (A1): Revising an ISSUED offer changes the terms and the letter, raises the version and sends a "Revised offer" notice. There is still one offer.
- AC-7 (A1): An expired offer can be revised with a new deadline and is ISSUED again. ACCEPTED, DECLINED and WITHDRAWN offers cannot be revised.
- AC-8 (E1): A PLACED student cannot get an offer from a REGULAR drive and can from a DREAM drive.
- AC-9 (E2): Refused with a message that names the field, and nothing is saved: CTC 0, negative, text or too large; empty or 121-character designation; joining date today or earlier; deadline yesterday; deadline on or after the joining date. Allowed: deadline today, and joining date one day after the deadline.
- AC-10: Issuing for a candidate who is not SELECTED is refused. Sending the same issue form twice gives one offer, version 1 and one notice.
- AC-11: Names with characters outside Latin-1 do not break the letter.

UC-07
- AC-12: The student sees designation, CTC, joining date and deadline of the own offer.
- AC-13: Accepting sets offer and application to ACCEPTED and the profile to PLACED, saves the response time, notifies the recruiter and every ACTIVE TPO, and shows a receipt with the reference.
- AC-14: Accepting withdraws the REGULAR applications in all five pending statuses and their open offers, deletes their future slots and notifies their recruiters. DREAM, NOT_SHORTLISTED, NOT_SELECTED, DECLINED and ACCEPTED applications are unchanged.
- AC-15 (A1): Declining sets both to DECLINED, notifies the recruiter and not the TPO, and leaves placement status and other applications unchanged.
- AC-16 (E1): A response on the deadline day works. One day later it is refused and the offer is stored as EXPIRED. Opening the page shows EXPIRED but stores nothing.
- AC-17 (E2): A PLACED student cannot accept a REGULAR offer, but can accept a DREAM offer, and the earlier accepted offer stays ACCEPTED.
- AC-18: A response without confirmation, with an unknown decision, with an old version, or to an offer that is already answered is refused and changes nothing.
- AC-19: If saving fails during acceptance, no status, slot or notification has changed.
- AC-20: Two acceptances of REGULAR offers by one student at the same moment give exactly one ACCEPTED offer.

Access and existing services
- AC-21: Every new route sends a visitor to the login page and gives 403 to a wrong role and 404 to a user who does not own the record. The TPO can read the drive's offer page and letters but cannot post.
- AC-22: A letter opens for its student, the drive's recruiter and the TPO only.
- AC-23: A round with a recorded result cannot be rescheduled and no status changes. A round with a WITHDRAWN candidate can be, without that candidate.
- AC-24: A NOT_SELECTED, SELECTED or WITHDRAWN candidate gets no slot in a new round.
- AC-25: After acceptance the student cannot apply to a REGULAR drive and can apply to a DREAM drive.
- AC-26: Starting the app on a Lab 1 database adds the new tables and keeps the data. All Lab 1 tests pass.
