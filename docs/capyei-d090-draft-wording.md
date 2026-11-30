# D-090 draft: lawful basis and notice wording (PROPOSED, for the DPO)

Status: **proposed by the developers, not approved.** The DPO decides. This is not legal advice. The
bases below follow the Kenya Data Protection Act 2019 as we understand it; the DPO should confirm
the section references. Retention is **10 years** for every row, as stated by the product owner on
30 Nov 2026. Until the DPO signs, the features stay off in production.

## 1. Proposed basis per data type

| # | Data | Proposed lawful basis | Why | Questions for the DPO |
|---|---|---|---|---|
| N1 | Competency assessment | Legitimate interest of CAP-YEI in running the programme, plus the youth's enrolment | Needed to support and place the youth | Is explicit consent also wanted, as it affects job matching? |
| N2 | Youth rating of an employer | Consent (voluntary, can be skipped) | Optional feedback | Is a rater identifiable to staff? Today yes. |
| N3 | Exit comments | Consent (voluntary, can be skipped) | Optional free text, may hold sensitive detail | Should free text be redacted on request? |
| N4 | Disability | **Explicit consent** (sensitive health data) | Higher protection class; "Prefer not to say" always offered | Who may see it, and is aggregate reporting covered by the same consent? |
| N5 | Salary band | Legitimate interest (outcome reporting to the funder) | Band, not exact pay | Does the funder need it per person or only in totals? |
| N7 | Self-registration request, including rejected | Consent at sign-up; legitimate interest to keep a rejected request as a record of the decision | Avoids repeat sign-ups and supports appeals | Why keep a rejected request 10 years? A shorter period may be easier to justify. |

Not covered by the product owner's retention answer: N6 availability history and N8 review flags.
Proposed: keep for the life of the youth's record, so they follow the same 10 years. The DPO to confirm.

## 2. Draft notice wording (plain language, for the sign-up form and the youth portal)

**What we collect.** When you join or use CAP-YEI services we may record your contact details, the
project you belong to, how a trainer rated your skills and conduct, whether you are open for
opportunities, feedback you give about a job or employer, and, if you choose to tell us, a
disability and a pay band.

**Why.** To support you, suggest jobs that fit, follow how placements go, and report totals to the
people who fund CAP-YEI. Employers never see your trainer ratings or your feedback about them. Reports
show totals only and hide small groups.

**What is optional.** Feedback about an employer, exit comments and disability are your choice. You can
answer "Prefer not to say" or skip them. Skipping never counts against you in job suggestions.

**Who sees it.** Only CAP-YEI staff who need it for your project. Disability is shown to a smaller set
of staff.

**How long.** We keep it for 10 years after it is recorded, then it is deleted or anonymised.

**Your rights.** You may ask to see, correct or delete your data, or withdraw consent, by contacting the
CAP-YEI data protection officer: [DPO contact to be added].

## 3. Open points before the DPO signs
1. Confirm each basis, and whether explicit consent should also cover N1.
2. Confirm 10 years for rejected sign-ups and for exit comments.
3. Add the DPO contact and the funder named in the notice.
4. Decide whether the 10-year limit is enforced by automatic deletion (not built; product owner said not now).
