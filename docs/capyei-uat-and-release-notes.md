# CAP-YEI release: UAT script and release notes (NEW-068)

Draft, 27 Nov 2026 (updated 30 Nov). All data in the checks below is synthetic. Nothing here is approval
to use real data: D-084 and D-088 stay open, and D-090 has no lawful basis recorded yet. D-089 (metric
definitions) was approved as written on 30 Nov 2026, so no metric is labelled *working definition* now.

## 1. Release notes

**Youth portal**
- *My placement* lists the youth's own placements, current and past (NEW-052).
- After a job ends the youth can give exit feedback once, from the portal. It is marked as given by
  the youth and copies the confidentiality default at the time (NEW-053, NEW-076).
- A youth can tell us their job has changed. This only flags the record for officer review; it
  changes no placement (NEW-053).
- Mobile and accessibility pass for those screens, checked at 375px with an accessibility scan
  (NEW-055).

**Dashboard (NEW-063)**
- A project selector filters the youth, referral, placement and follow-up tiles. Projects the user
  cannot see are never offered, and an unknown project is ignored. Employers and opportunities are
  shared across projects, so they are not filtered.
- New tile: *Follow-ups due* (open check-ins that are overdue or due within the next few days),
  shown only to people who may view placements.
- Every tile shows its definition, with "Working definition" while it is not approved.
- New tile: *Open for opportunities* counts youth who are open for new opportunities (D-073). The
  existing *Open opportunities* tile counts employer vacancies, which is a different thing.

**Reports (NEW-064)**: already built before this release (project scorecard, retention at the
configured check-in points with changed-employer and self-employed splits, referral conversion,
employer pipeline). Each report lists its definitions and hides small groups. The 30/90 day and
6/12/24 month points are set in the check-in steps, not in code.

**Competency weight (B18)**: the competency assessment adds up to 10 of 100 ranking points in matching
(setting *Weight of the competency assessment in matching*, changeable by the Administrator). It never
changes a youth's group or fit score.

**Back-fill of exit ratings**: `python manage.py backfill_exit_ratings` (dry run, counts only) and
`--apply` add youth ratings of employers for exit forms recorded before ratings fed the indicators. It
copies the rating only, never the comment, and is safe to run twice.

**Disability access log (NEW-073)**: verified, not changed. Every read and change writes an audit
event with the youth and the actor but never the answer. The answer is absent from the detail, list,
export and CV. The bulk import writes one summary event with counts only.

## 2. The 10 scenarios: coverage and sign-off

| # | Scenario | Automated check | Status |
|---|---|---|---|
| 1 | Officer A cannot reach Project B youth | `tests/test_project_isolation.py` (404 on youth endpoints, list excludes); `tests/test_dashboard_project.py` (dashboard filter cannot widen scope) | API covered; browser test `frontend/e2e/uat-scenarios.e2e.ts` |
| 2 | Shared youth visible to both officers | `test_each_officer_sees_their_project_and_the_shared_youth`; browser test in `uat-scenarios.e2e.ts` | API and browser covered |
| 3 | Mandatory mismatch not made eligible by a rating | `tests/test_assessments.py::test_competency_is_shown_beside_the_match_but_never_changes_it` | API covered |
| 4 | Not "open for opportunities" is excluded from suggestions | `tests/test_availability.py::test_closed_youth_are_left_out_of_suggestions` | API covered |
| 5 | Changing employer makes a new episode | `test_a_second_placement_is_a_new_row`, `placements.episode_of` | API covered |
| 6 | Too little feedback: no unsupported rating | `test_under_the_minimum_says_insufficient_evidence` | API covered |
| 7 | A youth cannot see another youth's assessment or notes | portal 404 tests in `test_youth_portal.py`, `test_youth_placements.py` | API and browser covered (`uat-scenarios.e2e.ts`) |
| 8 | Bulk verification records officer, date and changes | `tests/test_profile_verification.py` | To be re-checked against the scenario wording |
| 9 | Self-registration does not duplicate people | `test_link_never_creates_a_person`, `test_two_sign_ups_cannot_link_to_one_record` | API covered |
| 10 | Project exports hold only authorised records | `test_exports_hold_only_the_officers_projects`; browser test in `uat-scenarios.e2e.ts` | API and browser covered |

Scenarios 1, 2, 7 and 10 now also have Playwright tests on the seed (NEW-067). Scenarios 3 and 4 are
covered at API level by the matching and availability tests.

## 3. UAT steps for CAP-YEI (synthetic seed)

1. Sign in as the Project officer for Project One. The directory shows only that project's youth
   and the shared youth. Open a Project Two youth by link: "not found".
2. On the dashboard, choose a project. The numbers change and a number's list agrees with its tile.
   Each tile shows its definition and the working-definition label.
3. Open *Follow-ups due*. The count matches the Follow-ups page (overdue plus due soon).
4. Sign in as the seeded Portal Youth. *My placement* shows the history. Send exit feedback on the
   ended job; the form is then gone. Report a job change; an officer sees the record flagged for
   review and no placement has changed.
5. As an administrator, switch on the disability feature, record an answer as a permitted user, and
   open the audit log: the events name the youth and actor and hold no answer.

Sign-off: ____________  Date: ________
