"""Draft rule versions for the product owner to review (T-048, doc 07 §3 to §5).

These give each module its structure: which factors exist, which operator each one uses and
which snapshot field it reads. They hold **no threshold, weight or minimum count**. Every
number is a parameter with ``value: null`` and ``approved: false``, tagged with the decision
that will set it (doc 12), so nothing can be approved or activated until CAP-YEI decides.

Field names such as ``participant.last_transition_on`` are the names the snapshot builders
will use (T-060, T-063, T-067). They are proposals too."""

from . import services
from .models import RuleSet


def _undecided(label, decision, unit="", note=""):
    p = {"label": label, "value": None, "approved": False, "decision": decision}
    if unit:
        p["unit"] = unit
    if note:
        p["note"] = note
    return p


def _factor(code, label, kind, operator, field, value, note="", **more):
    f = {
        "code": code,
        "label": label,
        "type": kind,
        "operator": operator,
        "field": field,
        "value": value,
        "unknown_policy": "flag",
        **more,
    }
    if note:
        f["note"] = note
    return f


def _param(name):
    return {"param": name}


def _field(name):
    return {"field": name}


# ---- Module A: placement support priority (doc 07 §3.1) ---------------------------------------

SUPPORT_PRIORITY = {
    "factors": [
        _factor(
            "A-GAPS", "Outstanding readiness gaps", "readiness", "count_gte",
            "participant.open_readiness_gaps", _param("theta_gaps"),
            "Open readiness items, such as a missing required document or skill.",
        ),
        _factor(
            "A-REFERRALS", "Repeated unsuccessful referrals", "referral", "count_gte",
            "participant.unsuccessful_referrals_in_window", _param("theta_unsuccessful"),
            "Referrals closed as rejected or with no response within the counting period.",
        ),
        _factor(
            "A-DOCS", "Unresolved documentation barrier", "documentation", "days_since_gte",
            "participant.oldest_open_document_barrier_on", _param("theta_doc"),
            "The oldest documentation barrier that is still open.",
        ),
        _factor(
            "A-TIME", "Time without transition", "time", "days_since_gte",
            "participant.last_transition_on", _param("theta_time"),
            "Days since training ended, or since the last employment episode ended, with no "
            "episode open.",
        ),
    ],
    "parameters": {
        "theta_gaps": _undecided("Open readiness gaps that raise a flag", "D-026", "items"),
        "theta_unsuccessful": _undecided(
            "Unsuccessful referrals that raise a flag", "D-026", "referrals"
        ),
        "theta_window": _undecided(
            "Period in which unsuccessful referrals are counted", "D-026", "days",
            "Used when the referrals are counted, before the check runs.",
        ),
        "theta_doc": _undecided(
            "Days a documentation barrier may stay open", "D-026", "days"
        ),
        "theta_time": _undecided("Days without a transition", "D-026", "days"),
    },
    "notes": (
        "A check that passes means the indicator applies and the participant is put in the "
        "staff review queue. A flag never limits which opportunities a participant can be "
        "matched or referred to. There are no priority bands and no risk score."
    ),
}  # fmt: skip


# ---- Module B: opportunity compatibility (doc 07 §4.3) ----------------------------------------

_FROM_OPPORTUNITY = "Each opportunity says whether this is mandatory or preferred."

COMPATIBILITY = {
    "factors": [
        _factor(
            "B-QUAL", "Qualification", "qualification", "gte",
            "participant.education_level", _field("opportunity.required_education_level"),
            _FROM_OPPORTUNITY + " Verified and self-reported values are shown separately.",
            mandatory_from_requirement=True, weight=_param("w_qualification"),
        ),
        _factor(
            "B-SKILL", "Skill or competency", "skill", "has_skill_level",
            "participant.skills", _field("opportunity.required_skill"),
            _FROM_OPPORTUNITY + " A skill below the level asked for earns partial credit.",
            mandatory_from_requirement=True, weight=_param("w_skill"),
        ),
        _factor(
            "B-EXP", "Experience", "experience", "gte",
            "participant.experience_months", _field("opportunity.required_experience_months"),
            _FROM_OPPORTUNITY,
            mandatory_from_requirement=True, weight=_param("w_experience"),
        ),
        _factor(
            "B-LOC", "Location", "location", "within_km",
            "participant.location", _field("opportunity.location_within"),
            _FROM_OPPORTUNITY + " Uses the distance set under \"Distance that counts as near "
            "the workplace\". Needs locations with map coordinates. Willingness to relocate "
            "is not yet captured.",
            mandatory_from_requirement=True, weight=_param("w_location"),
        ),
        _factor(
            "B-AVAIL", "Availability", "availability", "lte",
            "participant.available_from", _field("opportunity.start_date"),
            _FROM_OPPORTUNITY + " The participant is available on or before the start date.",
            mandatory_from_requirement=True, weight=_param("w_availability"),
        ),
        _factor(
            "B-INT", "Interests", "interests", "in",
            "opportunity.sector", _field("participant.interest_sectors"),
            "The opportunity's sector is one the participant chose.",
            weight=_param("w_interests"),
        ),
        _factor(
            "B-COND", "Work conditions", "work_conditions", "in",
            "opportunity.work_pattern", _field("participant.acceptable_work_patterns"),
            "Only if work conditions are captured on the profile.",
            weight=_param("w_conditions"),
        ),
        # Shown with the factors but never checked: they only carry a number (informational).
        _factor(
            "B-NEAR", "Near the workplace (distance)", "distance", "within_km",
            "participant.location", {"param": "theta_distance_km"},
            "Information only: the distance the Location check counts as near. It is not a "
            "check of its own.",
            informational=True,
        ),
        _factor(
            "B-COMP", "Trainer competency assessment", "competency", "gte",
            "participant.competency_average", {"param": "w_competency"},
            "Information only: not a check and never a filter. A submitted assessment adds extra "
            "ranking points, scaled by the average score out of 5.",
            informational=True,
        ),
    ],
    "parameters": {
        "w_qualification": _undecided("Weight: qualification", "D-009", "weight"),
        "w_skill": _undecided("Weight: skill or competency", "D-009", "weight"),
        "w_experience": _undecided("Weight: experience", "D-009", "weight"),
        "w_location": _undecided("Weight: location", "D-009", "weight"),
        "w_availability": _undecided("Weight: availability", "D-009", "weight"),
        "w_interests": _undecided("Weight: interests", "D-009", "weight"),
        "w_conditions": _undecided("Weight: work conditions", "D-009", "weight"),
        # Decided (D-076, B18): not a factor and not a filter. Extra ranking points for a youth
        # with a submitted trainer competency assessment: average out of 5, scaled to this.
        "w_competency": {
            "label": "Trainer competency assessment: extra ranking points",
            "value": 10, "approved": True, "decision": "D-076", "unit": "points of 100",
            "note": "A youth with a submitted assessment gets up to this many extra points in "
            "the ranking (their average out of 5, scaled). No assessment adds nothing and "
            "takes nothing away. It never changes the eligibility group. 0 = shown beside "
            "the match only.",
        },
        "theta_distance_km": _undecided(
            "Distance that counts as near the workplace", "D-008", "km",
            "Used when the opportunity's location is prepared, before the check runs.",
        ),
    },
    "notes": (
        "Mandatory checks give the group: eligible, eligible with unknowns, or not eligible. "
        "A missing value is unknown, never a fail. Preferred factors give a score and a "
        "coverage figure. The officer accepts or overrides every suggestion with a reason. "
        "The trainer competency assessment is not a factor: it only adds ranking points."
    ),
}  # fmt: skip


# ---- Module C: employer reliability (doc 07 §5.1) ---------------------------------------------

_ENOUGH = (
    "Shown only when there are enough records; otherwise shown as 'insufficient evidence'."
)

EMPLOYER_RELIABILITY = {
    "factors": [
        _factor(
            "C-RESPONSE", "Response rate", "indicator", "count_gte",
            "employer.referrals_sent_in_window", _param("theta_min"),
            "Referrals with an employer response divided by referrals sent in the window. "
            + _ENOUGH,
        ),
        _factor(
            "C-RESPONSE-TIME", "Median time to response", "indicator", "count_gte",
            "employer.referrals_answered_in_window", _param("theta_min"),
            "Median days from referral to the first response. " + _ENOUGH,
        ),
        _factor(
            "C-INTERVIEW", "Interview conversion", "indicator", "count_gte",
            "employer.referrals_sent_in_window", _param("theta_min"),
            "Referrals that reached interview divided by referrals sent. " + _ENOUGH,
        ),
        _factor(
            "C-PLACEMENT", "Placement conversion", "indicator", "count_gte",
            "employer.referrals_sent_in_window", _param("theta_min"),
            "Referrals placed divided by referrals sent. " + _ENOUGH,
        ),
        _factor(
            "C-RETENTION", "Early retention", "indicator", "count_gte",
            "employer.placements_due_for_early_follow_up", _param("theta_min"),
            "Placements found still in place at the early retention point (the latest early step "
            "of the follow-up schedule, 90 days by default) divided by placements checked. Only "
            "completed check-ins with a stated source count; ones due but not yet checked are "
            "shown apart, never counted as lost. " + _ENOUGH,
        ),
        _factor(
            "C-FEEDBACK", "Feedback", "indicator", "count_gte",
            "employer.feedback_in_window", _param("theta_min"),
            "Summary of participant and employer feedback. " + _ENOUGH,
        ),
    ],
    "parameters": {
        "theta_min": _undecided(
            "Fewest records needed to show an indicator", "D-013", "records"
        ),
        "theta_window": _undecided(
            "Period the indicators look back over", "D-013", "days",
            "Used when the records are counted, before the check runs.",
        ),
        "theta_follow_up": _undecided(
            "Early follow-up point after a placement starts", "D-028", "days",
            "Read from the follow-up schedule (Administration > Follow-up schedule), "
            "not set here.",
        ),
    },
    "notes": (
        "Each factor checks that there is enough evidence to show its indicator. Every "
        "indicator shows the count, the period, the source and the date worked out. Terms "
        "and conditions (pay band, contract type, hours) are shown as recorded and are not "
        "scored. There is no overall score. The indicators "
        "reflect only referrals recorded in PI 360."
    ),
}  # fmt: skip


INITIAL = [
    {
        "module": "A",
        "code": "support-priority",
        "name": "Placement support priority",
        "purpose": "Finds participants who may need follow-up or extra support. A prompt "
        "for staff; it never limits access to opportunities.",
        "definition": SUPPORT_PRIORITY,
    },
    {
        "module": "B",
        "code": "compatibility-default",
        "name": "Opportunity compatibility",
        "purpose": "Compares a participant with an opportunity's requirements, mandatory "
        "first and then preferred, and explains each factor.",
        "definition": COMPATIBILITY,
    },
    {
        "module": "C",
        "code": "employer-reliability",
        "name": "Employer reliability profile",
        "purpose": "Shows how an employer has responded to referrals and placements, with "
        "the amount of evidence behind each figure.",
        "definition": EMPLOYER_RELIABILITY,
    },
]

CHANGE_NOTES = (
    "First draft for review. Every threshold and weight still needs a value."
)


def load(actor=None) -> list[str]:
    """Create each initial rule set with version 1 as a draft. A rule set that already
    exists is left alone, so this is safe to run again. Returns the codes it created."""
    created = []
    for spec in INITIAL:
        if RuleSet.objects.filter(code=spec["code"]).exists():
            continue
        services.create_rule_set(actor=actor, change_notes=CHANGE_NOTES, **spec)
        created.append(spec["code"])
    return created
