# Notifications and daily digest: investigation and plan (PROPOSED)

Status: decisions closed; all four slices built 30 Nov 2026 (bell + events, daily digest and scheduler, referral/employer/import/review events, admin/security events, urgent e-mail, preferences). Not built: per-user digest time (fixed 06:00), separate duplicate and data-quality events (counted in the digest only, pending a provider for those queues). Drafted 30 Nov 2026 from a read of the code.

## 1. What exists today
- **No in-app notifications.** The header has no bell (`header.tsx` says so).
- **No outgoing staff e-mail** except sign-up verification, invites and "registration confirmed".
  E-mail backend is configured in `config/settings.py` (Mailtrap sandbox outside production).
- **Work lists that already hold the facts** (a notification only has to point at them):
  review flags (`participants/review_flag.py`: self-registration linked, self-edit, import change,
  officer flag, job-change report), the registrations queue, referrals by stage, follow-ups due,
  employer review queue (`check_employer_reviews`), import batches held for approval, data-quality
  and duplicate queues, opportunities expiring.
- **Scheduler:** the compose `scheduler` service loops `expire_opportunities` every 86400 s. No time
  of day, no second job. Management commands exist for jobs; there is no queue or Celery, and
  none is needed.
- **Signals** already used: `placements.exit_feedback_recorded`, `work_started`,
  `employers.contact_saved`. The module rule applies: modules call each other only through
  `services`, so a new `notifications` module is fed by signals or by one `notify()` call.

## 2. Events that should notify (who, when)
| # | Event | Who gets it | Type |
|---|---|---|---|
| 1 | Youth self-registers (request waiting) | Registration approvers (`participants.invite`), scoped to project | Live + digest |
| 2 | Youth says "I changed jobs" | Officers of that youth's project (`placements.edit`) | Live + digest |
| 3 | Youth edited own details / import changed key fields / officer flagged | Officers of the project (`participants.edit`) | Digest (batched) |
| 4 | Youth gave exit rating or comment | Officers (`placements.view`) | Live |
| 5 | Youth turned availability on/off, or contact unverified | Officers | Digest |
| 6 | Referral created, stage changed by employer, interview set, employer responded | Assignee, else project officers (`referrals.edit`) | Live |
| 7 | Employer portal: new opportunity awaiting publish, new staff invite accepted | Employer managers (`employers.edit`) | Live |
| 8 | Follow-up overdue or due within N days | Assigned officer | Digest |
| 9 | Employer review due (`check_employer_reviews`), low-quality warning | `employers.review` | Digest |
| 10 | Import awaiting approval, import commit finished or held rows | `imports.commit` / uploader | Live |
| 11 | Duplicate candidates, data-quality corrections waiting | `duplicates.review`, `dataquality.review` | Digest |
| 12 | Opportunity expiring in N days or expired | Employer owner / `employers.edit` | Digest |
| 13 | Retention run due or awaiting approval; audit-chain verify failed | Administrators (`retention.manage`, `audit.view`) | Live (security: always) |
| 14 | New staff account, role change, failed-login lock-out | Administrators (`identity.manage_users`) | Live |
| 15 | Rule version submitted for approval / sent back | `intelligence.approve_rules` / author | Live |

Rule: a person is notified only for youth, projects and employers they may already see (the
existing project-scope check). A notification never carries disability, notes, comments or
contact details: it names the youth and says what happened, then links to the record.

## 3. Design
**Backend (new module `notifications`)**
- `Notification(recipient, kind, project, subject_type, subject_id, title, link, created_at,
  read_at, group_key)`. No personal data beyond the youth's name already shown in lists.
- `services.notify(kind, subject, recipients_query)`: resolves recipients by permission + project
  scope, collapses repeats with `group_key` so the same open item shows once.
- Recipients resolved at send time through `identity.services` (permission) and the scope helper,
  never by importing other modules' models.
- API: `GET /notifications` (unread count + latest 20), `POST /notifications/read` (ids or all),
  `GET/PUT /notifications/preferences`.
- Per-user preference: in-app on/off per kind group, digest e-mail on/off, digest time not user
  set (one admin setting).
- Auto-clear: when the underlying work item is resolved (flag reviewed, registration decided),
  the notification is marked read, so the bell never shows already-handled work.

**Frontend**
- Bell in the header with a count badge ("3"), a dropdown of the latest items grouped by kind,
  "Mark all read", and a full `/notifications` page. Polling every 60 s (no websockets) to start.
- Each item links to the exact work list (e.g. registrations queue, review list filtered by
  reason).

**Daily digest (6:00 Africa/Nairobi)**
- New command `send_daily_digest`: for each staff user with a digest-eligible role, count their
  open items from the existing work lists, and send one e-mail only when at least one count is
  above zero: "6 youth need review, 2 registrations waiting, 4 follow-ups due".
- Counts only, no names in the e-mail body; one link into the app. Same counts show as one
  in-app "Daily summary" notification.
- Scheduling: replace the 86400 s loop in compose with a small script that runs jobs at set
  times (06:00 digest; expiry and employer-review checks at 05:30). Idempotent: a `DigestRun`
  row per user per day prevents double sends after a restart.
- Time zone: set `TIME_ZONE` handling explicitly for the scheduler, since containers default to UTC
  (06:00 EAT = 03:00 UTC).

## 4. Delivery in slices
1. **Slice 1: bell + events 1, 2, 3, 4** (the ones you named). Model, API, header bell, read/clear,
   tests incl. scope isolation (officer of Project A never sees Project B).
2. **Slice 2: daily digest** (command, `DigestRun`, scheduler script, e-mail template, admin
   setting for on/off and send time).
3. **Slice 3: referrals, employer portal, imports, follow-ups, employer reviews (6 to 12).**
4. **Slice 4: admin/security events and preferences page (13 to 15).**
Each slice updates the help centre guide and the handoff log.

## 5. Decisions (answered by the product owner, 30 Nov 2026)
1. **Placement officer** = anyone who can edit placements (`placements.edit`) in the youth's project.
   Administrators receive everything.
2. The digest goes to the staff login e-mail.
3. The digest runs **Monday to Friday only**, 06:00 Africa/Nairobi.
4. Notifications are kept **30 days**, then deleted.
5. The digest shows **counts only**, no names.
6. Urgent items (for example an audit-chain failure) **also get an e-mail**.
7. SMS stays out of scope until D-083.

## 6. Risks
- Notification noise: mitigated by grouping, digest for low-urgency items, and auto-clear.
- Scope leaks: every recipient list passes through the project-scope check, with a test per event.
- Double sends after restart: `DigestRun` uniqueness.
- New personal-data store: held to titles and links only; covered by the DPIA addendum (new row).
