"""The numbers behind the support-priority flags (Module A) and the employer evidence (Module C).

CAP-YEI has not fixed these yet (D-008, D-013, D-028), so each has a starting value here that an
administrator can change on the Rules settings page. Adding a number later is one entry below;
nothing else needs to change."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Setting:
    key: str
    group: str  # "A", "C", "E" or "R"
    label: str
    unit: str
    default: int
    minimum: int
    help: str


REGISTRY = [
    Setting(
        "verification.email_required", "A", "Require a verified e-mail (0 = no, 1 = yes)", "switch",
        0, 0,
        "0 during the pilot. When set to 1, a youth whose e-mail is not verified is left out of "
        "suggestions and can be put on the review list. Phone is added when SMS exists.",
    ),
    Setting(
        "matching.competency_weight", "A", "Weight of the competency assessment in matching",
        "points of 100", 10, 0,
        "D-076/B18: a youth with a submitted assessment gets up to this many extra points in the "
        "ranking (their average out of 5, scaled). No assessment adds nothing and takes nothing "
        "away. It never changes the eligibility group. 0 = shown beside the match only.",
    ),
    Setting(
        "availability.stale_days", "A", "Days before an availability choice is called old", "days",
        180, 30,
        "An Open for opportunities choice not changed for this long is listed as old. It never "
        "expires by itself and is never switched off.",
    ),
    Setting(
        "support.unsuccessful", "A", "Unsuccessful referrals before a flag", "referrals", 2, 1,
        "A youth with this many unsuccessful referrals in the window below is flagged.",
    ),
    Setting(
        "support.window_days", "A", "Window for counting unsuccessful referrals", "days", 90, 7,
        "How far back unsuccessful referrals are counted.",
    ),
    Setting(
        "support.stalled_days", "A", "Days with no movement before a flag", "days", 60, 7,
        "A youth whose open referral has not changed stage for this long is flagged.",
    ),
    Setting(
        "support.unreferred_days", "A", "Days available but never referred", "days", 30, 7,
        "An enrolled youth who is ready for work but has no referral after this long is flagged.",
    ),
    Setting(
        "support.review_days", "A", "Days a reviewed flag stays quiet", "days", 14, 1,
        "After an officer reviews a flagged youth, the flag is hidden from the queue this long.",
    ),
    Setting(
        "employer.min_referrals", "C", "Referrals needed before a result", "referrals", 5, 1,
        "Below this many referrals in the window an employer shows 'insufficient evidence'.",
    ),
    Setting(
        "employer.min_retention_checks", "C", "Check-ins needed before retention shows",
        "check-ins", 5, 1,
        "Below this many completed retention check-ins, retention shows counts but no percentage.",
    ),
    Setting(
        "employer.min_feedback", "C", "Feedback entries needed before a result", "entries", 5, 1,
        "Below this many logged feedback entries in the period, feedback shows counts but no "
        "percentage.",
    ),
    Setting(
        "employer.positive_rating", "C", "Lowest rating that counts as positive", "out of 5", 4, 1,
        "Feedback rated this or higher (out of 5) is counted as positive.",
    ),
    Setting(
        "employer.warn_min_ratings", "C", "Ratings needed for a quality warning", "ratings", 3, 1,
        "Beside suggestions, a warning shows when an employer has at least this many ratings in "
        "the period and their average is below the next setting. Working value from the "
        "alert rule (B22); a single rating of 1 also triggers it.",
    ),
    Setting(
        "employer.warn_below_average", "C", "Average rating that triggers the warning",
        "out of 5", 3, 2,
        "An average below this (with enough ratings) shows the quality warning. It never "
        "removes or re-orders a youth.",
    ),
    Setting(
        "employer.review_alerts", "C", "Open employer reviews from low ratings",
        "1 = yes, 0 = no", 0, 0,
        "While this is 0 no employer review is opened automatically. When set to 1 the nightly "
        "check opens one for an employer whose recent ratings cross the two warning settings "
        "above. Off until CAP-YEI confirms the alert rule (D-077). A review only asks "
        "an administrator to Monitor or Ignore; it never suspends an employer.",
    ),
    Setting(
        "exit.confidential_default", "C", "Exit feedback comments confidential by default",
        "1 = yes, 0 = no", 1, 0,
        "Whether a new exit-feedback comment is marked confidential when it is recorded. "
        "Changing it affects feedback recorded afterwards only. Proposed (NEW-076); not an "
        "approved CAP-YEI requirement.",
    ),
    Setting(
        "employer.window_days", "C", "Period the evidence covers", "days", 180, 30,
        "Referrals sent in this many days are counted.",
    ),
    Setting(
        "rules.review_days", "R", "Days between reviews of a rule", "days", 90, 7,
        "A rule in force longer than this is marked 'Review due' on the Rules page. Working value "
        "until the sponsor sets the cadence (D-009).",
    ),
    Setting(
        "exports.small_cell", "E", "Smallest group an export may show", "youth", 5, 2,
        "Counts below this are hidden and youth in smaller groups are left out. Awaiting D-045.",
    ),
    Setting(
        "exports.expiry_days", "E", "Days an export file is kept", "days", 7, 1,
        "After this the file is deleted. The log of who exported what is kept.",
    ),
]  # fmt: skip
BY_KEY = {s.key: s for s in REGISTRY}
