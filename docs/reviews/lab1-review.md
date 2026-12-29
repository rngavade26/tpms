# Lab 1 code review

A separate AI reviewer agent read `app/`, `tests/` and the UC-01 to UC-05 specifications at commit `6e525c4`. It reproduced every finding with throwaway scripts and changed nothing. The findings below are summarised from its report. Regression tests for them are in `tests/test_review_fixes.py`: 19 of the 20 test cases failed before the fixes (`docs/evidence/04-review-tests-before-fix.txt`) and all pass after them. The twentieth covers a gap in the tests, not a defect.

| # | Severity | Finding | Fix |
|---|---|---|---|
| 1 | High | A student could apply, edit the CGPA without verification, and the recruiter shortlisted on the new value | CGPA, backlogs and department are copied to the application when the student applies |
| 2 | High | A very long email made the validation pattern take seconds to minutes | Emails over 200 characters are refused before the pattern runs |
| 3 | Medium | The TPO could verify values that changed after the page was opened | The form carries a profile version, and an old version is refused |
| 4 | Medium | Two requests at the same moment could book one venue twice | The write lock is taken before the conflict check |
| 5 | Medium | Huge numbers, time zones and far dates caused HTTP 500 | `app/forms.py` limits every number and date; oversized ids give 404 |
| 6 | Medium | Activation links used whatever Host header was sent | Only hosts listed in `TRUSTED_HOSTS` are accepted |
| 7 | Medium | Drives and interviews ignored each other's rooms, and online drives clashed | Both tables are checked, and online drives use no room |
| 8 | Medium | A recruiter could not finish a drive where nobody qualified | An explicit "Nobody qualifies" option |
| 9 | Low | Placed students were notified of REGULAR drives they cannot join | They are notified only of DREAM drives |
| 10 | Low | The atomic shortlisting test would also pass with several commits | The test checks all applicants at the first commit |

Smaller points: a last slot ending exactly at midnight is now allowed, and approval and close actions now have wrong-role tests.

Accepted as is: the lockout message shows that an account exists. Registration already has to say when an account exists (UC-01, E1), so hiding it at login would not protect anything.
