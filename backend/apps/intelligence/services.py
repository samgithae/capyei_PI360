"""Public interface of apps.intelligence (CMP-09). Other modules import only this module.

T-047: rule sets and the lifecycle of their versions (doc 07 §2.4)

    draft -> in review -> approved -> active -> retired

A definition can be edited only in draft. Activation retires the version it replaces, and an
emergency deactivation falls back to that version. Every step writes an audit event in the same
transaction as the change."""

import hashlib
import json
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone

import pi360_rules
from apps.api import notify
from apps.audit import services as audit

from .models import RuleSet, RuleVersion

EMPTY = {"factors": [], "parameters": {}}


class RuleViolation(Exception):
    def __init__(self, field, message, code):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def definition_hash(definition) -> str:
    """Fingerprint of a definition. Key order does not change it."""
    text = json.dumps(definition, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def problems(version) -> list[dict]:
    return pi360_rules.validate(version.definition)


def unapproved(version) -> list[str]:
    return pi360_rules.unapproved(version.definition)


def _state(version) -> dict:
    """What an audit event records about a version: never the whole definition, only its
    fingerprint and size."""
    d = version.definition if isinstance(version.definition, dict) else {}
    return {
        "status": version.status,
        "definition_hash": definition_hash(version.definition),
        "factors": len(d.get("factors") or []),
        "parameters": len(d.get("parameters") or {}),
    }


def _changes(old, new) -> dict:
    """Which factors and parameters differ between two definitions, for the audit trail."""
    old = old if isinstance(old, dict) else {}
    new = new if isinstance(new, dict) else {}

    def factors(d):
        fs = d.get("factors")
        return {
            f["code"]: f for f in (fs if isinstance(fs, list) else [])
            if isinstance(f, dict) and isinstance(f.get("code"), str)
        }  # fmt: skip

    def params(d):
        ps = d.get("parameters")
        return ps if isinstance(ps, dict) else {}

    fo, fn, po, pn = factors(old), factors(new), params(old), params(new)
    out = {
        "factors_added": sorted(set(fn) - set(fo)),
        "factors_removed": sorted(set(fo) - set(fn)),
        "factors_changed": sorted(c for c in set(fo) & set(fn) if fo[c] != fn[c]),
        "parameters_added": sorted(set(pn) - set(po)),
        "parameters_removed": sorted(set(po) - set(pn)),
        "parameters_changed": {
            name: {"from": _brief(po[name]), "to": _brief(pn[name])}
            for name in sorted(set(po) & set(pn))
            if po[name] != pn[name]
        },
    }
    return {k: v for k, v in out.items() if v}


def _brief(p):
    return {"value": p.get("value"), "approved": p.get("approved", False)} if (
        isinstance(p, dict)
    ) else p  # fmt: skip


def _record(actor, action, version, before=None, reason="", extra=None):
    audit.record(
        actor=actor,
        action=action,
        object_type="rule_version",
        object_id=version.pk,
        before=before,
        after={**_state(version), **(extra or {})},
        reason=reason,
    )


def _locked(version) -> RuleVersion:
    """Re-read the version inside the transaction, holding its row until commit."""
    return (
        RuleVersion.objects.select_for_update(of=("self",))
        .select_related("rule_set")
        .get(pk=version.pk)
    )


def _need(version, *statuses, doing):
    if version.status not in statuses:
        names = dict(RuleVersion.STATUSES)
        allowed = " or ".join(names[s].lower() for s in statuses)
        raise RuleViolation(
            "status",
            f"Only a version that is {allowed} can be {doing}. "
            f"This one is {names[version.status].lower()}.",
            "wrong_status",
        )


# ---- rule sets -------------------------------------------------------------------------------


@transaction.atomic
def create_rule_set(*, actor, module, code, name, purpose="", definition=None, change_notes=""):
    """A new rule set with version 1 as a draft."""
    if module not in pi360_rules.MODULES:
        raise RuleViolation("module", "Choose module A, B or C.", "unknown_module")
    if RuleSet.objects.filter(code=code).exists():
        raise RuleViolation("code", "A rule set with this code already exists.", "duplicate_code")
    rule_set = RuleSet.objects.create(
        module=module, code=code, name=name.strip(), purpose=purpose.strip(), created_by=actor
    )
    audit.record(
        actor=actor,
        action="rule_set.created",
        object_type="rule_set",
        object_id=rule_set.pk,
        after={"module": module, "code": code, "name": rule_set.name},
    )
    version = RuleVersion.objects.create(
        rule_set=rule_set,
        number=1,
        definition=definition if definition is not None else dict(EMPTY),
        change_notes=change_notes,
        created_by=actor,
    )
    _record(actor, "rule_version.created", version)
    return rule_set


def active_version(code: str) -> RuleVersion | None:
    """The version in force for a rule set, or None when nothing has been activated yet."""
    return (
        RuleVersion.objects.select_related("rule_set")
        .filter(rule_set__code=code, status=RuleVersion.ACTIVE)
        .first()
    )


# ---- drafting --------------------------------------------------------------------------------


@transaction.atomic
def clone(*, actor, version, change_notes="") -> RuleVersion:
    """A new draft that starts as a copy of ``version`` (normally the active one)."""
    source = _locked(version)
    last = (
        RuleVersion.objects.filter(rule_set=source.rule_set).order_by("-number")
        .values_list("number", flat=True).first()
    )  # fmt: skip
    try:
        with transaction.atomic():
            draft = RuleVersion.objects.create(
                rule_set=source.rule_set,
                number=(last or 0) + 1,
                definition=json.loads(json.dumps(source.definition)),  # a deep copy
                change_notes=change_notes,
                cloned_from=source,
                created_by=actor,
            )
    except IntegrityError:
        raise RuleViolation(
            "version", "Another draft was created at the same moment. Try again.", "number_taken"
        ) from None
    _record(actor, "rule_version.created", draft, extra={"cloned_from": source.number})
    return draft


@transaction.atomic
def update_draft(*, actor, version, definition=None, change_notes=None) -> RuleVersion:
    v = _locked(version)
    _need(v, RuleVersion.DRAFT, doing="edited")
    before, old = _state(v), v.definition
    if definition is not None:
        if not isinstance(definition, dict):
            raise RuleViolation("definition", "The definition must be a JSON object.", "invalid")
        v.definition = definition
    if change_notes is not None:
        v.change_notes = change_notes
    v.save()
    changes = _changes(old, v.definition)
    if changes or change_notes is not None:
        _record(actor, "rule_version.edited", v, before, extra={"changes": changes})
    return v


@transaction.atomic
def discard(*, actor, version) -> None:
    v = _locked(version)
    _need(v, RuleVersion.DRAFT, doing="discarded")
    before = _state(v)
    audit.record(
        actor=actor,
        action="rule_version.discarded",
        object_type="rule_version",
        object_id=v.pk,
        before=before,
        after={"rule_set": v.rule_set.code, "number": v.number},
    )
    v.delete()


# ---- review ----------------------------------------------------------------------------------


@transaction.atomic
def submit(*, actor, version) -> RuleVersion:
    """Send a draft for review. The definition must be well formed."""
    v = _locked(version)
    _need(v, RuleVersion.DRAFT, doing="sent for review")
    found = problems(v)
    if found:
        first = found[0]
        more = f" ({len(found) - 1} more)" if len(found) > 1 else ""
        raise RuleViolation(
            "definition",
            f"Fix the definition first: {first['path']}: {first['message']}{more}",
            "invalid_definition",
        )
    before = _state(v)
    v.status, v.submitted_by, v.submitted_at = RuleVersion.IN_REVIEW, actor, timezone.now()
    v.save()
    _record(actor, "rule_version.submitted", v, before)
    notify.notify(
        "rules", title=f"Rule version {v.number} of {v.rule_set.name} waits for approval",
        link=f"/rules/versions/{v.pk}", permission="intelligence.approve_rules",
        group_key=f"rule:{v.pk}",
    )  # fmt: skip
    return v


@transaction.atomic
def send_back(*, actor, version, note) -> RuleVersion:
    """Return a version to draft so it can be edited again. Not possible once it has been
    active."""
    v = _locked(version)
    _need(v, RuleVersion.IN_REVIEW, RuleVersion.APPROVED, doing="returned to draft")
    if not note.strip():
        raise RuleViolation("note", "Say what needs to change.", "note_required")
    before = _state(v)
    v.status = RuleVersion.DRAFT
    v.approved_by = v.approved_at = None
    v.save()
    _record(actor, "rule_version.returned", v, before, reason=note.strip())
    notify.resolve(f"rule:{v.pk}")
    if v.submitted_by_id:
        notify.notify(
            "rules", title=f"Rule version {v.number} of {v.rule_set.name} was sent back",
            link=f"/rules/versions/{v.pk}", user_ids=[v.submitted_by_id],
            group_key=f"rule-back:{v.pk}",
        )  # fmt: skip
    return v


@transaction.atomic
def approve(*, actor, version, note="") -> RuleVersion:
    """Approve a version in review. Every parameter must have an approved value first, so a
    threshold nobody has decided can never reach production."""
    v = _locked(version)
    _need(v, RuleVersion.IN_REVIEW, doing="approved")
    waiting = unapproved(v)
    if waiting:
        raise RuleViolation(
            "parameters",
            "These parameters still wait for a decision: " + ", ".join(waiting) + ".",
            "unapproved_parameters",
        )
    before = _state(v)
    v.status, v.approved_by, v.approved_at = RuleVersion.APPROVED, actor, timezone.now()
    v.save()
    _record(actor, "rule_version.approved", v, before, reason=note.strip())
    notify.resolve(f"rule:{v.pk}")
    return v


# ---- activation ------------------------------------------------------------------------------


@transaction.atomic
def activate(*, actor, version, note="") -> RuleVersion:
    """Put an approved version into force. The version it replaces is retired."""
    v = _locked(version)
    _need(v, RuleVersion.APPROVED, doing="activated")
    now = timezone.now()
    current = (
        RuleVersion.objects.select_for_update()
        .filter(rule_set=v.rule_set, status=RuleVersion.ACTIVE)
        .first()
    )
    if current is not None:
        was = _state(current)
        current.status, current.retired_at = RuleVersion.RETIRED, now
        current.save()
        _record(actor, "rule_version.retired", current, was, extra={"replaced_by": v.number})
    before = _state(v)
    v.status, v.activated_by, v.effective_from, v.replaced = RuleVersion.ACTIVE, actor, now, current
    v.save()
    _record(
        actor, "rule_version.activated", v, before, reason=note.strip(),
        extra={
            "rule_set": v.rule_set.code,
            "number": v.number,
            "replaced": current.number if current else None,
        },
    )  # fmt: skip
    return v


@transaction.atomic
def deactivate(*, actor, version, reason) -> RuleVersion | None:
    """Emergency stop (doc 07 §2.4). Retires the active version and brings back the version it
    replaced. Returns the version now in force, or None when there was nothing to fall back
    to (the module then produces no output for this rule set)."""
    v = _locked(version)
    _need(v, RuleVersion.ACTIVE, doing="deactivated")
    if not reason.strip():
        raise RuleViolation("note", "Say why this version is being deactivated.", "reason_required")
    now = timezone.now()
    before = _state(v)
    v.status, v.retired_at = RuleVersion.RETIRED, now
    v.save()
    fallback = None
    if v.replaced_id:
        fallback = RuleVersion.objects.select_for_update().filter(
            pk=v.replaced_id, status=RuleVersion.RETIRED
        ).first()  # fmt: skip
    _record(
        actor, "rule_version.deactivated", v, before, reason=reason.strip(),
        extra={"fallback": fallback.number if fallback else None},
    )  # fmt: skip
    if fallback is not None:
        was = _state(fallback)
        fallback.status, fallback.retired_at = RuleVersion.ACTIVE, None
        fallback.save()
        _record(
            actor, "rule_version.reactivated", fallback, was, reason=reason.strip(),
            extra={"after_deactivating": v.number},
        )  # fmt: skip
    return fallback


@transaction.atomic
def mark_reviewed(*, actor, version, note="") -> RuleVersion:
    """An approver confirms the version in force still stands, so no new version is needed just to
    record a review. Restarts the review-due count (D-009); the rule itself does not change."""
    v = _locked(version)
    _need(v, RuleVersion.ACTIVE, doing="marked as reviewed")
    before = _state(v)
    v.reviewed_at, v.reviewed_by = timezone.now(), actor
    v.save()
    _record(actor, "rule_version.reviewed", v, before, reason=note.strip())
    return v


# ---- evaluation ------------------------------------------------------------------------------


def mark_used(version) -> None:
    """Remember that a stored result relies on this version (ADR-003: immutable once used)."""
    if version.used_at is None:
        RuleVersion.objects.filter(pk=version.pk, used_at__isnull=True).update(
            used_at=timezone.now()
        )


def evaluate(code: str, snapshot: dict, today: date) -> dict | None:
    """Evaluate the active version of a rule set against a snapshot. None when the rule set
    has no active version. The caller stores the result with ``version_id`` and the snapshot."""
    version = active_version(code)
    if version is None:
        return None
    result = pi360_rules.evaluate(
        version.definition, snapshot, today, module=version.rule_set.module
    )
    return {"version_id": str(version.pk), "version": version.number, **result}


# ---- suggested youth -------------------------------------------------------------------------

COMPATIBILITY = "compatibility-default"


def employer_quality_warning(employer_id, today: date) -> dict:
    """A plain warning beside suggestions when an employer's recent ratings are poor (NEW-075).
    Counts only, never a score, and it changes nothing: eligibility and order are untouched and
    no penalty is applied, because the size of one is still undecided (D-087)."""
    from datetime import timedelta

    from apps.employers import services as employers

    since = today - timedelta(days=setting("employer.window_days"))
    r = employers.feedback_ratings(employer_id, since)
    reasons, codes = [], []
    below = setting("employer.warn_below_average")
    if r["count"] >= setting("employer.warn_min_ratings") and r["total"] < below * r["count"]:
        reasons.append(
            f"{r['count']} ratings in the period, with an average below {below} out of 5"
        )
        codes.append("low_average")
    if r["lowest"] == 1:
        reasons.append("at least one rating of 1 (very poor)")
        codes.append("very_poor")
    return {
        "warning": bool(reasons),
        "reasons": reasons,
        "codes": codes,
        "ratings": r["count"],
        "note": (
            "Recent ratings of this employer are low. Suggestions are not changed by this: "
            "check the employer's page before referring."
            if reasons
            else ""
        ),
    }


def check_employer_reviews(today: date) -> dict:
    """The nightly check (NEW-028): open a review for each active employer whose recent ratings
    cross the same limits as the suggestions warning. Does nothing while the setting
    ``employer.review_alerts`` is 0, so with nothing set up no alert fires. Never suspends or
    changes an employer; an administrator records Monitor or Ignore (D-078)."""
    from apps.employers import services as employers

    if not setting("employer.review_alerts"):
        return {"enabled": False, "checked": 0, "opened": 0}
    checked = opened = 0
    for employer_id in employers.active_employer_ids():
        checked += 1
        q = employer_quality_warning(employer_id, today)
        if not q["warning"]:
            continue
        if employers.open_review(
            employer_id=employer_id, reasons=q["codes"], ratings_count=q["ratings"], today=today
        ):
            opened += 1
    return {"enabled": True, "checked": checked, "opened": opened}


DEFAULT_COMPETENCY_WEIGHT = 10  # B18 (D-076); used by a version made before w_competency existed


def competency_weight(version) -> int:
    """Extra ranking points for the trainer competency assessment, from the version in force
    (parameter w_competency), so changing it goes through review like any other weight."""
    d = version.definition if isinstance(version.definition, dict) else {}
    p = (d.get("parameters") or {}).get("w_competency")
    v = p.get("value") if isinstance(p, dict) else None
    if isinstance(v, bool) or not isinstance(v, int | float):
        return DEFAULT_COMPETENCY_WEIGHT
    return max(0, min(100, round(v)))


def suggest_youth(opportunity_id, visible_ids, today: date, limit: int = 50) -> dict | None:
    """Rank the youth the caller may see against one opportunity. None when the opportunity
    does not exist. Youth with no recorded capability facts are counted, not ranked. Nothing is
    stored or changed: the officer decides the referral."""
    from apps.employers import services as employers
    from apps.participants import services as participants
    from apps.referrals import services as referrals

    from . import compatibility

    opp = employers.compatibility_inputs(opportunity_id)
    if opp is None:
        return None
    version = active_version(COMPATIBILITY)
    base = {"opportunity": {"id": opp["id"], "title": opp["title"], "status": opp["status"]}}
    if not opp["employer"]["active"]:
        # An Inactive or Suspended employer gets no suggestions (NEW-029).
        status = opp["employer"]["status"].capitalize()
        return {
            **base,
            "available": False,
            "reason": f"{opp['employer']['name']} is marked {status}, so no youth are suggested.",
        }
    quality = employer_quality_warning(opp["employer"]["id"], today)
    if opp["employer"]["under_investigation"]:
        quality["warning"] = True
        quality["codes"].append("under_investigation")
        quality["reasons"].insert(0, "the employer is marked as under investigation")
        quality["note"] = (
            "This employer is under investigation, or its recent ratings are low. Suggestions are "
            "not changed by this: check the employer's page before referring."
        )
    base["employer_quality"] = quality
    if version is None:
        return {**base, "available": False, "reason": "No compatibility rule is active yet."}
    from . import assessments, availability, verification

    referred = referrals.referred_participant_ids(opportunity_id)
    visible = [i for i in visible_ids if i not in referred]
    closed = availability.closed_ids(visible)  # not open for opportunities (D-073)
    closed = closed | verification.blocked_ids(visible)  # unverified, once required (item 5)
    ids = [i for i in visible if i not in closed]
    youth = participants.capability_snapshots(ids)
    rows = []
    for pid, y in youth.items():
        a = compatibility.assess(version.definition, opp, y["snapshot"], today)
        rows.append({"participant_id": pid, "name": y["name"], **a})
    # B-COMP (D-076, B18: 10 points, set in the rule version): extra ranking points, never a
    # filter. No assessment is simply "none", never a gap.
    competency = assessments.latest([r["participant_id"] for r in rows])
    weight = competency_weight(version)
    for r in rows:
        r["competency"] = competency.get(str(r["participant_id"]))
        # Extra ranking points only: the fit score and the group are never altered.
        r["competency_points"] = (
            round(weight * r["competency"]["total"] / 5)
            if r["competency"] and r["score"] is not None
            else 0
        )
    rows.sort(
        key=lambda r: (
            compatibility.GROUP_ORDER[r["group"]],
            -((r["score"] + r["competency_points"]) if r["score"] is not None else -1),
            -r["preferred_met"],  # the interim count while weights are undecided (D-009)
            -(r["met"] / r["checked"] if r["checked"] else 0),
            -r["met"],
            r["name"],
        )
    )
    counts = {g: sum(1 for r in rows if r["group"] == g) for g in compatibility.GROUP_ORDER}
    return {
        **base,
        "available": True,
        "rule": {"id": str(version.pk), "version": version.number},
        "weights_pending": any(r["weights_pending"] for r in rows),
        "requirements": len(opp["requirements"]),
        "counts": {
            **counts,
            "no_data": len(ids) - len(youth),
            "visible": len(ids),
            "closed": len(closed),
        },
        "suggestions": rows[:limit],
        "truncated": len(rows) > limit,
    }


def _pair_fit(ref: dict, today: date) -> dict:
    """The Compatibility checks for one youth and one opportunity. ``ref`` holds
    ``participant_id``, ``opportunity_id`` and ``origin``."""
    from apps.employers import services as employers
    from apps.participants import services as participants

    from . import compatibility

    base = {"origin": ref["origin"]}
    opp = employers.compatibility_inputs(ref["opportunity_id"])
    version = active_version(COMPATIBILITY)
    if opp is None or version is None:
        return {**base, "available": False, "reason": "No compatibility rule is active yet."}
    pid = str(ref["participant_id"])  # the snapshots are keyed by the id as text
    youth = participants.capability_snapshots([pid]).get(pid)
    if youth is None:
        return {
            **base,
            "available": False,
            "reason": "No qualifications, skills or experience are recorded for this youth yet.",
        }
    a = compatibility.assess(version.definition, opp, youth["snapshot"], today)
    return {**base, "available": True, "rule": {"version": version.number}, **a}


def referral_fit(user, referral_id, today: date) -> dict | None:
    """Why one referred youth fits the opportunity they were referred to: the same Compatibility
    checks that rank the suggestions, for this one pair. None when the referral does not exist or
    is outside the caller's scope. Nothing is stored. ``origin`` tells staff whether the youth
    applied themselves; the checks are then context, not the reason they were put forward."""
    from apps.referrals import services as referrals

    ref = (
        referrals.visible(user)
        .filter(pk=referral_id)
        .values("participant_id", "opportunity_id", "origin")
        .first()
    )
    if ref is None:
        return None
    return _pair_fit(ref, today)


# What a company is told, in plain words. No scores, weights, rule versions or source notes.
_PLAIN_OUTCOME = {"pass": "met", "fail": "not_met", "unknown": "not_recorded"}
_PLAIN_GROUP = {
    "eligible": "Meets every must-have requirement.",
    "eligible_with_unknowns": "Meets the must-haves we could check; some are not recorded yet.",
    "not_eligible": "Does not meet at least one must-have requirement.",
}


def employer_referral_fit(employer_id, referral_id, today: date) -> dict | None:
    """Why PI360 suggested this youth, for the company that was referred them: each requirement
    of the opportunity and whether the youth meets it. None when the referral is not this
    company's. Never includes a score, a rule version or the system's notes."""
    from apps.referrals import services as referrals

    try:
        pair = referrals.pair_of(employer_id, referral_id)
    except referrals.Missing:
        return None
    fit = _pair_fit({**pair, "origin": ""}, today)
    if not fit["available"]:
        return {"available": False, "summary": "", "checks": []}
    return {
        "available": True,
        "summary": _PLAIN_GROUP.get(fit["group"], ""),
        "checks": [
            {
                "label": c["label"],
                "must_have": bool(c["mandatory"]),
                "outcome": _PLAIN_OUTCOME[c["outcome"]],
            }
            for c in fit["checks"]
            if c["outcome"] in _PLAIN_OUTCOME
        ],
    }


# ---- Settings: the numbers an administrator can change (settings_registry) ----


def setting_values() -> dict:
    """Every setting's current value: the stored one, or the default."""
    from .models import RuleSetting
    from .settings_registry import REGISTRY

    stored = {r.key: int(r.value) for r in RuleSetting.objects.all()}
    return {s.key: stored.get(s.key, s.default) for s in REGISTRY}


def setting(key: str) -> int:
    return setting_values()[key]


def review_status(active, today: date, every_days: int) -> dict | None:
    """When the version in force is next due a look (D-009). Counted from the day it came into
    force or was last marked reviewed, whichever is later; a new version starts the count again.
    None when nothing is in force."""
    from datetime import timedelta

    if active is None or active.effective_from is None:
        return None
    since = max(active.effective_from, active.reviewed_at or active.effective_from)
    due_on = since.date() + timedelta(days=every_days)
    return {"due_on": due_on.isoformat(), "overdue": today >= due_on}


def update_settings(*, actor, values: dict) -> dict:
    """Save changed numbers. An unknown key, a non-whole number or one below the setting's
    minimum is refused and nothing is saved."""
    from .models import RuleSetting
    from .settings_registry import BY_KEY

    clean = {}
    for key, raw in values.items():
        meta = BY_KEY.get(key)
        if meta is None:
            raise RuleViolation(key, "There is no such setting.", "unknown")
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise RuleViolation(key, "Enter a whole number.", "invalid")
        if raw < meta.minimum or raw > 3650:
            raise RuleViolation(key, f"Enter a number from {meta.minimum} to 3650.", "invalid")
        clean[key] = raw
    with transaction.atomic():
        before = setting_values()
        for key, raw in clean.items():
            RuleSetting.objects.update_or_create(
                key=key, defaults={"value": raw, "updated_by": actor}
            )
        after = setting_values()
        changed = {k: v for k, v in after.items() if before[k] != v}
        if changed:
            audit.record(
                actor=actor,
                action="rule_settings.update",
                object_type="rule_settings",
                object_id="rule_settings",
                before={k: before[k] for k in changed},
                after=changed,
            )
    return after


# ---- Module C: employer evidence ----


def employer_evidence(employer_id, today: date) -> dict:
    """What PI 360 knows about an employer's referrals, with its period and source. Every
    indicator shows its counts. Until enough referrals exist (the minimum is a setting) the
    result is "insufficient evidence", never a score, and there is no overall rating (D-027)."""
    from datetime import timedelta

    from apps.employers import services as employers
    from apps.placements import services as placements
    from apps.referrals import services as referrals

    days = setting("employer.window_days")
    minimum = setting("employer.min_referrals")
    since = timezone.now() - timedelta(days=days)
    c = referrals.employer_counts(employer_id, since)
    enough = c["sent"] >= minimum
    source = "PI 360 referrals"

    def ratio(label, n, d, what):
        return {
            "label": label,
            "source": source,
            "count": n,
            "of": d,
            "text": f"{n} of {d} {what}",
            "percent": round(n / d * 100) if enough and d else None,
            "status": "shown" if enough else "insufficient",
        }

    r = placements.followup_retention_counts(employer_id, since.date(), today)
    retention_enough = r["checked"] >= setting("employer.min_retention_checks")
    if r["point_days"] is None or r["due"] == 0:
        retention = {
            "label": "Retention after placement",
            "source": "PI 360 follow-ups",
            "count": 0,
            "of": 0,
            "text": "No follow-ups due yet",
            "percent": None,
            "status": "no_data",
        }
    else:
        waiting = r["due"] - r["checked"]
        retention = {
            "label": "Retention after placement",
            "source": "PI 360 follow-ups (completed check-ins with a stated source)",
            "count": r["retained"],
            "of": r["checked"],
            "text": (
                f"{r['retained']} of {r['checked']} placements checked at {r['point_days']} days"
                f" were still in the placement"
                + (f" ({waiting} due, not yet checked)" if waiting else "")
            ),
            "percent": round(r["retained"] / r["checked"] * 100)
            if retention_enough and r["checked"]
            else None,
            "status": "shown" if retention_enough else "insufficient",
        }
    same = {
        **retention,
        "label": "Retention with this employer",
        "text": (
            f"{r['same_employer']} of {r['checked']} placements checked at {r['point_days']} days"
            f" were still with this employer (working definition, not yet approved)"
        )
        if retention["of"]
        else retention["text"],
        "count": r["same_employer"],
        "percent": round(r["same_employer"] / r["checked"] * 100)
        if retention_enough and r["checked"]
        else None,
    }

    f = employers.feedback_counts(employer_id, since.date(), setting("employer.positive_rating"))
    feedback_enough = f["count"] >= setting("employer.min_feedback")
    feedback = {
        "label": "Employer feedback",
        "source": "Feedback logged by officers (each with a stated source)",
        "count": f["positive"],
        "of": f["count"],
        "text": f"{f['positive']} of {f['count']} feedback entries were positive",
        "percent": round(f["positive"] / f["count"] * 100)
        if feedback_enough and f["count"]
        else None,
        "status": ("shown" if feedback_enough else "insufficient") if f["count"] else "no_data",
    }

    criteria = []
    for row in employers.criterion_summary(employer_id, since.date()):
        shown = row["count"] >= setting("employer.min_feedback")
        criteria.append(
            {
                "code": row["code"],
                "label": row["name"],
                "source": "Scores logged by officers (each with a stated source)",
                "count": row["count"],
                # One average per criterion, never an overall rating (D-027).
                "average": round(row["total"] / row["count"], 1) if shown else None,
                "text": f"{row['count']} score{'s' if row['count'] != 1 else ''}",
                "status": "shown" if shown else "insufficient",
            }
        )

    indicators = [
        ratio("Referrals answered", c["replied"], c["sent"], "referrals got a reply"),
        ratio("Interviews", c["interview"], c["sent"], "referrals reached an interview"),
        ratio("Placements", c["placed"], c["sent"], "referrals ended in a placement"),
        {
            "label": "Typical time to reply",
            "source": source,
            "count": c["replied"],
            "of": c["sent"],
            "text": (
                f"{c['reply_days_median']} days (middle value, {c['replied']} replies)"
                if c["reply_days_median"] is not None
                else "No replies yet"
            ),
            "percent": None,
            "status": "shown" if enough and c["replied"] else "insufficient",
        },
        retention,
        same,
        feedback,
    ]
    return {
        "period": {"from": since.date().isoformat(), "to": today.isoformat(), "days": days},
        "minimum_referrals": minimum,
        "referrals_in_period": c["sent"],
        "enough": enough,
        "summary": (
            "Counts from referrals recorded in PI 360 in this period."
            if enough
            else f"Insufficient evidence: {c['sent']} referral{'s' if c['sent'] != 1 else ''}"
            f" in the last {days} days; at least {minimum} are needed before a result is shown."
        ),
        "indicators": indicators,
        "criteria": criteria,
    }


# ---- Module A: support flags and the review queue ----

REVIEW_OUTCOMES = {
    "contacted": "Contacted the youth",
    "plan": "Support plan agreed",
    "no_action": "No action needed",
}
FLAGS = {
    "unsuccessful": "Several unsuccessful referrals",
    "stalled": "Referral not moving",
    "unreferred": "Ready for work, not referred",
}
# Flags that need data PI 360 does not hold yet. Listed so nobody thinks they were checked.
NOT_CAPTURED = [
    "Missing documents (no documentation barrier is recorded yet)",
]


def _support_numbers() -> dict:
    return {k: setting(k) for k in setting_values() if k.startswith("support.")}


def _support_flags(ids: list, n: dict, now, today: date) -> dict:
    """The flags of each youth given, before any review pause: {participant_id: [flag, ...]}.
    Shared by the queue and the profile so the two can never disagree."""
    from datetime import timedelta

    from apps.participants import services as participants
    from apps.referrals import services as referrals

    facts = referrals.support_facts(
        ids,
        since=now - timedelta(days=n["support.window_days"]),
        stalled_before=now - timedelta(days=n["support.stalled_days"]),
    )
    ready = participants.ready_since(ids, today)
    flags: dict = {}

    def add(pid, code, detail, days=0):
        flags.setdefault(pid, []).append(
            {"code": code, "label": FLAGS[code], "detail": detail, "days": days}
        )

    for pid, count in facts["unsuccessful"].items():
        if count >= n["support.unsuccessful"]:
            add(pid, "unsuccessful", f"{count} unsuccessful referrals in the last "
                f"{n['support.window_days']} days")  # fmt: skip
    for pid, (title, at) in facts["stalled"].items():
        d = (now - at).days
        add(pid, "stalled", f"Referral for {title} has not moved in {d} days", d)
    for pid, since in ready.items():
        d = (today - since).days
        if pid not in facts["referred"] and d >= n["support.unreferred_days"]:
            add(
                pid,
                "unreferred",
                f"Available since {since.isoformat()} ({d} days), never referred",
                d,
            )
    return flags


def support_queue(visible_ids, today: date, limit: int = 100) -> dict:
    """Youth the caller may see who need a look, with the reason for each flag. Nothing here is
    a score: a flag is a plain fact (a count or a number of days) against a number an
    administrator sets. Youth reviewed recently are left out until the pause ends."""
    from datetime import timedelta

    from apps.participants import services as participants

    from .models import SupportReview

    n = _support_numbers()
    now = timezone.now()
    ids = list(visible_ids)
    flags = _support_flags(ids, n, now, today)
    paused = set(
        SupportReview.objects.filter(
            participant_id__in=list(flags),
            created_at__gte=now - timedelta(days=n["support.review_days"]),
        ).values_list("participant_id", flat=True)
    )
    live = {pid: f for pid, f in flags.items() if pid not in paused}
    names = participants.names(live)
    rows = [
        {
            "participant_id": str(pid),
            "name": names.get(pid, ""),
            "flags": f,
            "longest_days": max(x["days"] for x in f),
        }
        for pid, f in live.items()
    ]
    rows.sort(key=lambda r: (-len(r["flags"]), -r["longest_days"], r["name"]))
    return {
        "numbers": {k.removeprefix("support."): v for k, v in n.items()},
        "counts": {"visible": len(ids), "flagged": len(live), "paused": len(paused)},
        "items": rows[:limit],
        "truncated": len(rows) > limit,
        "not_captured": NOT_CAPTURED,
        "outcomes": REVIEW_OUTCOMES,
    }


def _staff_label(user) -> str:
    """A reviewer's name for the screen; never an e-mail address."""
    if user is None:
        return ""
    name = user.get_full_name().strip()
    if name:
        return name
    login = user.get_username()
    return "" if "@" in login else login


def support_for(participant_id, today: date) -> dict:
    """The support flags of one youth, for their profile. Same facts and numbers as the queue.
    A recent review does not hide them here: it is shown beside them with the date the pause
    ends, so an officer opening the profile sees both the concern and that someone acted."""
    from datetime import timedelta

    from .models import SupportReview

    n = _support_numbers()
    now = timezone.now()
    flags = _support_flags([participant_id], n, now, today).get(participant_id, [])
    last = (
        SupportReview.objects.filter(participant_id=participant_id)
        .select_related("reviewed_by")
        .order_by("-created_at")
        .first()
    )
    pause_ends = last.created_at + timedelta(days=n["support.review_days"]) if last else None
    return {
        "flags": flags,
        "last_review": {
            "outcome": last.outcome,
            "outcome_label": REVIEW_OUTCOMES.get(last.outcome, last.outcome),
            "note": last.note,
            "by": _staff_label(last.reviewed_by),
            "at": last.created_at.isoformat(),
        }
        if last
        else None,
        "paused_until": pause_ends.isoformat() if pause_ends and pause_ends > now else None,
        "numbers": {k.removeprefix("support."): v for k, v in n.items()},
        "outcomes": REVIEW_OUTCOMES,
        "not_captured": NOT_CAPTURED,
    }


def review_support(*, actor, participant, outcome: str, note: str = "", flags=()) -> None:
    from .models import SupportReview

    if outcome not in REVIEW_OUTCOMES:
        raise RuleViolation("outcome", "Choose what you did.", "invalid")
    note = (note or "").strip()
    if outcome == "no_action" and not note:
        raise RuleViolation("note", "Say why no action is needed.", "required")
    if len(note) > 500:
        raise RuleViolation("note", "Keep the note under 500 characters.", "invalid")
    flags = [f for f in flags if f in FLAGS]
    with transaction.atomic():
        r = SupportReview.objects.create(
            participant=participant,
            reviewed_by=actor,
            outcome=outcome,
            note=note,
            flags=list(flags),
        )
        audit.record(
            actor=actor,
            action="support_review.create",
            object_type="participant",
            object_id=participant.pk,
            after={"outcome": outcome, "note": note, "review": str(r.pk)},
        )


# ---- Open for opportunities (D-073) -----------------------------------------------------------


def open_for_opportunities(participant_ids) -> set:
    """The youth, among those given, who are open for opportunities."""
    from . import availability

    return {pid for pid, v in availability.effective(participant_ids).items() if v["open"]}


def availability_choice_made(participant_ids) -> set:
    """The youth, among those given, whose availability was ever set (by them, an officer or a
    placement); the rest are on the default."""
    from . import availability

    return {pid for pid, v in availability.effective(participant_ids).items()
            if v["source"] != "default"}  # fmt: skip


def close_for_placement(*, actor, participant_id) -> None:
    """A youth who has just been placed starts off not open for opportunities (D-073, revised)."""
    from . import availability

    availability.close_for_placement(actor=actor, participant_id=participant_id)


def stale_availability(participant_ids) -> set:
    """Youth whose Open choice has not been changed for ``availability.stale_days`` days."""
    from . import availability

    days = setting("availability.stale_days")
    return {pid for pid, v in availability.effective(participant_ids, days).items() if v["stale"]}


def unverified_email(participant_ids) -> set:
    """Youth whose e-mail is not verified. Empty until verification is required, so the dashboard
    alert only appears once it matters."""
    from . import verification

    return verification.blocked_ids(participant_ids)
