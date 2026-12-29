# Security review: UC-06 Issue Offer and UC-07 Respond to Offer

Security Agent. Input: `git diff f9a0dd5 HEAD` and the code it touches. Findings were confirmed with throwaway scripts outside the repository. No application code was changed.

## 1. Findings

No High or Medium finding.

| # | Severity | Where | Finding |
|---|---|---|---|
| S1 | Low | `app/offers/service.py:135`, `withdraw_others` | Automatic withdrawals leave no audit record |
| S2 | Low | `app/offers/service.py:84, 92, 126`, `save_offer` and `respond` | The audit log cannot show which terms were replaced or accepted |
| S3 | Low | `app/offers/letter.py:14`; `app/offers/service.py:62`, `check_terms` | The letter can show another designation than the page |
| S4 | Info | `uv.lock`, Pillow 13.0.0 | Known advisory in a package that `fpdf2` needs; the affected code is not used |

**S1.** Proof: a student with two REGULAR offers accepted the first. The second became WITHDRAWN, but the log holds only `Offer OFR-2027-0001 ACCEPTED`. The other recruiter does get a notification. Fix: call `audit(student.user_id, ...)` with the application code, and the offer code if there is one, for each withdrawal.

**S2.** Proof: an offer of INR 1,200,000 was revised to INR 300,000. The row and the PDF were overwritten, and the log says only `Revised offer OFR-2027-0001 version 2`. The acceptance entry has no version. If the parties disagree later, the earlier terms cannot be shown. Fix: write CTC, joining date and deadline into the issue and revise entries, and the version into the response entry.

**S3.** Proof: these designations were accepted and printed differently in the PDF.

| Entered | Page shows | Letter prints |
|---|---|---|
| `{nb}` | `{nb}` | `1` (page count placeholder of `fpdf2`) |
| one zero-width space | nothing | `?` |
| text with NUL or ESC | the same characters | control characters inside the PDF text |

The replacement of other characters by `?` is planned (G13). The effect is limited to a confusing letter; the CTC and the dates cannot be changed this way. Fix: call `pdf.alias_nb_pages(None)`, and refuse a designation that contains non-printable characters (`str.isprintable()`).

**S4.** `pip-audit` on the locked runtime packages reports GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940): a crash in Pillow's `ImageMath` with a crafted image. No fixed version is listed yet. The application passes no image to `fpdf2` and never calls `ImageMath`, and importing the letter module does not load it. Fix: update Pillow when a corrected version is released. No other runtime package has a known advisory.

## 2. What was checked

| Area | Result |
|---|---|
| Role and ownership | Clean. Every route and method was called as a visitor, both students, both recruiters and the TPO. Visitors go to login, a wrong role gets 403, another user's record gives 404 |
| Letter download | Clean. Only the student, the drive's recruiter and the TPO. Sent as an attachment with a file name made by the server |
| State change by GET | Clean. `respond` and `result` accept only POST. Opening an expired offer stores nothing (existing test AC-16) |
| CSRF | Clean. All three POST routes answer 400 without a token |
| HTML injection | Clean. Script and image tags in the name, company, title, designation and remarks were escaped on eight pages |
| PDF injection | Clean. Brackets, a backslash and `/JS` stay plain text; markdown is off. The `/OpenAction` in each file is the zoom setting of `fpdf2`. See S3 for wrong characters |
| SQL injection | Clean. Only ORM queries with parameters |
| Files | Clean. The PDF is in the database, so no path comes from user input |
| Simultaneous requests | Clean. Result against rescheduling, and revising against accepting, ran together six times: one of each pair won and the data stayed consistent. Double acceptance is covered by AC-20 |
| Input limits | Clean. 5,000-digit CTC, 500,000-character designation, broken dates and versions were refused without a server error. Remarks are cut at 300 characters |
| Information leaks | Clean. Remarks are shown only to the recruiter and the TPO. Other recruiters learn that a student accepted another offer, but not where (planned) |
| Changed Lab 1 code | Clean. `apply` checks the placement status under the write lock, and a round with results cannot be moved |
| Audit records | Result, issue, revision, response and expiry are recorded. Gaps: S1 and S2 |
| New dependencies | S4 |

Not checked: a real browser and a running server. The full test suite still passes (190 tests).

VERDICT: PASS
