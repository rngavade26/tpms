# Review: UC-06 Issue Offer and UC-07 Respond to Offer

Reviewer Agent. Input: `uc06.tex`, `uc07.tex`, `docs/agents/01` to `04` and `git diff f9a0dd5 HEAD` at `1a865bc`. No application code or test was changed.

## 1. Findings

Fix now:

| # | Severity | Where | Finding | Suggested fix |
|---|---|---|---|---|
| R1 (extends S3) | Medium | `app/offers/letter.py:7`; `app/offers/service.py:62` | The letter can show another designation than the preview the recruiter confirmed, without a warning. This happens with ordinary text: `Engineer – R&D` with a long dash, as pasted from Word, is right in the preview and printed as `Engineer ? R&D`. `{nb}` is printed as `1` | Replace long dashes and curly quotes by their plain forms. Refuse a designation that still has non-printable characters or characters outside Latin-1. Call `pdf.alias_nb_pages(None)`. AC-11 then needs a plain designation; names keep the `?` rule of G13 |
| R2 (S2) | Low | `app/offers/service.py:92, 126` | A revision overwrites the terms and the letter, and the audit log does not hold the old ones | Write CTC, joining date and deadline into the issue and revise entries, and the version into the response entry |
| R3 (S1) | Low | `app/offers/service.py:132` | Automatic withdrawals are not in the audit log | One `audit` call for each withdrawn application |
| R4 | Low | `tests/test_offers.py` | All four `audit` calls can be removed and every test still passes | Assert the entries for result, issue, revision, response, expiry and withdrawal, together with R2 and R3 |

Can wait:

| # | Severity | Where | Finding | Suggested fix |
|---|---|---|---|---|
| R5 | Low | `app/drives/service.py:92` | No test fails without the `Interview.slots.any()` rule. The AC-14 room test covers new interviews, not new drives | Publish a drive in the room after the only candidate withdrew |
| R6 | Low | `app/offers/service.py:27, 62, 113` | No test fails without the write lock in `record_result`, the clean-up of spaces in the designation, or the rule that a placed student may still decline a REGULAR offer | One test for each |
| R7 | Low | `app/offers/routes.py:36`; `offers_drive.html:15` | Students who withdrew before any interview are listed, although the empty-page text speaks of candidates called for an interview | Leave out WITHDRAWN applications that have no slot, result or offer |
| R8 | Low | `app/interviews/service.py:58` | Rescheduling a round whose candidates have all withdrawn says "Complete the shortlisting first", which is wrong there | Use a separate message when `interview` is given |
| R9 | Info | `app/offers/routes.py:61` | UC-06 E2 speaks of "invalid fields", but only the first one is named | Accept; the other forms work the same way |
| S4 | Info | `uv.lock` | Pillow advisory; the affected code is not used | Update Pillow when a corrected version is released |

## 2. What was checked

- **Specifications:** the normal course, A1, E1 and E2 of both use cases, the postconditions and the special requirements are met, apart from R1 and R9. The decisions G1 to G16 are reasonable and the main ones are in `docs/design.md`.
- **Tests:** the full suite passes (190). In a copy, 52 single changes were made, each removing or changing one rule, and `tests/test_offers.py` was run each time: 38 were noticed and 14 were not. The status, ownership, placement, version, confirmation, deadline and withdrawal rules are all protected. R4, R5 and R6 are the gaps. Other changes that no test noticed are minor or covered twice: the 300-character cut of remarks, the company name and revision number on the letter, the unique `application_id` of `Offer`, the second CTC check, and the offer status check in `offer_problem`, which the application status also covers.
- **Code and documents:** no harmful duplication or needless code. README, `docs/design.md` and the agent files match the code.
- **Not checked:** the pages, dialogs and the look of the PDF in a real browser or viewer, and response times under load.

VERDICT: CHANGES REQUESTED
