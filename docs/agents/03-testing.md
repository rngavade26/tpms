# Testing: UC-06 Issue Offer and UC-07 Respond to Offer

Test Agent. Input: `docs/agents/01-plan.md`, `uc06.tex`, `uc07.tex` and the code at `dadbb74`. Tests: `tests/test_offers.py`.

## 1. Acceptance criteria and tests

Test names start with the number of the criterion they prove.

| Criterion | What the tests check | Result |
|---|---|---|
| AC-1 | Both outcomes saved, student told without the remarks, possible from the minute the slot ends | Pass |
| AC-2 | Refused one minute before the end, before the last of two rounds, without a slot, for other outcomes and a second time | Pass |
| AC-3 | One ISSUED offer, version 1, application OFFERED, notice with the reference | Pass |
| AC-4 | Text read back from the PDF: reference, name, roll number, designation, CTC, both dates; under 5 seconds | Pass |
| AC-5 | Preview shows the terms and saves no offer, notice or audit entry | Pass |
| AC-6 | New terms in the offer and in the letter, version 2, same reference, "Revised offer" notice | Pass |
| AC-7 | Expired offer (stored or only shown as expired) revised and then accepted; three final statuses refused | Pass |
| AC-8 | PLACED student: REGULAR refused with the policy message, DREAM allowed | Pass |
| AC-9 | 14 invalid values name the field and save nothing; 5 limits that are allowed | Pass |
| AC-10 | Six other statuses refused; form sent twice, and sent at the same moment, gives one offer and one notice | Pass |
| AC-11 | Devanagari, emoji, 120-character and markup-like names | Pass |
| AC-12 | Terms on the page; two dialogs with a required checkbox | Pass |
| AC-13 | Statuses, PLACED, response time, notices to the recruiter and each ACTIVE TPO only, receipt | Pass |
| AC-14 | Five pending statuses and open or expired offers withdrawn, future slot deleted, room free again; DREAM, finished and other students' applications unchanged | Pass |
| AC-15 | Decline tells only the recruiter and leaves the other offer open | Pass |
| AC-16 | 23:59 on the deadline day works; 00:00 the next day is refused and stored as EXPIRED; opening the pages stores nothing | Pass |
| AC-17 | PLACED student: REGULAR refused, DREAM accepted, first acceptance kept | Pass |
| AC-18 | No confirmation, unknown decision, wrong version, second answer; revision and acceptance at the same moment | Pass |
| AC-19 | Failure after all changes were sent to the database, before the commit: nothing changed | Pass |
| AC-20 | Two acceptances at the same moment: one ACCEPTED, one WITHDRAWN | Pass |
| AC-21 | Eight route and method pairs for a visitor and five kinds of user; TPO page has no forms | Pass |
| AC-22 | The download equals the stored letter for the three allowed users | Pass |
| AC-23 | Round with a result is locked; round with a WITHDRAWN candidate moves without that candidate | Pass |
| AC-24 | Six finished statuses get no slot in a new round | Pass |
| AC-25 | After acceptance REGULAR refused, DREAM allowed; applying while accepting leaves no open REGULAR application | Pass |
| AC-26 | Database without the new tables gets them and keeps its data; all Lab 1 tests | Pass |

One more test, outside the criteria: the response and result forms are refused without a CSRF token.

## 2. Results

Full suite, `python -m pytest -q -p no:xdist`: 190 passed, 0 failed, in 29 seconds. 81 tests are new and 109 are the existing ones.

Checks made by hand, not in the suite:

- The write lock was switched off for a moment through a test plug-in, with no change to the application. All four tests with simultaneous requests failed in three out of three runs. With the lock they passed in three out of three runs. So these tests do detect a missing lock.
- A database was created with the real Lab 1 code (`65bd11b`) and opened with the new code. `offer` and `round_result` were added, the user was kept, and the columns of every table match the models.

Not checked: the pages and dialogs in a real browser (only their HTML), the look of the printed letter (only its text), and the 3-second response limit under load.

## 3. Defects

None found.

Observation, not a defect against the plan: when several terms are invalid at once, the form names only the first one. UC-06 E2 speaks of "invalid fields".

VERDICT: PASS
