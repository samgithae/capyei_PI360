"""Public interface of apps.employers (T-044). Every change is audited in the same transaction."""

import uuid
from collections import Counter
from datetime import date
from difflib import SequenceMatcher

from django.db import transaction
from django.db.models import Count, Min, ProtectedError, Sum
from django.dispatch import Signal
from django.utils import timezone

from apps.api import notify
from apps.api.archive import archived_filter
from apps.audit import services as audit
from apps.configuration import services as configuration
from apps.configuration.services import normalise as norm

from .models import (
    ClusterDecision,
    Employer,
    EmployerAlias,
    EmployerContact,
    EmployerCounty,
    EmployerFeedback,
    EmployerFeedbackScore,
    EmployerReview,
    EmployerSector,
    FeedbackCriterion,
    Opportunity,
    OpportunityCounty,
    OpportunityRequirement,
    OpportunitySector,
)

SIMILAR = (
    0.88  # name similarity that triggers the duplicate warning; steward decides, never auto-merged
)
FIELDS = (
    "name", "sub_county", "address", "website", "description", "status", "notes",
    "under_investigation", "investigation_note",
)  # fmt: skip
# Many-to-many links, given as lists of reference ids: payload key -> (attribute, reference kind).
LINKS = {"sector_ids": ("sectors", "sectors"), "county_ids": ("counties", "counties")}
SINGULAR = {"sectors": "sector", "counties": "county"}


class DuplicateWarning(Exception):
    def __init__(self, matches):
        self.matches = matches


def exists(employer_id) -> bool:
    return Employer.objects.filter(pk=employer_id).exists()


def is_active(employer_id) -> bool:
    """True while the company may use the employer portal: it exists, is not archived and has not
    been set to inactive."""
    return (
        Employer.objects.filter(pk=employer_id, archived_at__isnull=True)
        .exclude(status__in=Employer.BLOCKED)
        .exists()
    )


def find_similar(name, *, exclude=None):
    """Existing employers whose name is the same after normalising, or nearly so."""
    key = norm(name)
    if not key:
        return []
    out = []
    for e in Employer.objects.filter(archived_at__isnull=True).exclude(pk=exclude):
        ratio = (
            1.0
            if e.name_normalised == key
            else SequenceMatcher(None, key, e.name_normalised).ratio()
        )
        if ratio >= SIMILAR:
            out.append(
                {"id": str(e.pk), "name": e.name, "status": e.status, "score": round(ratio, 2)}
            )
    return sorted(out, key=lambda m: -m["score"])


def _snapshot(e):
    out = {f: (str(getattr(e, f)) if getattr(e, f) is not None else None) for f in FIELDS}
    for key, (attr, _kind) in LINKS.items():
        out[key] = _link_ids(e, attr) if e.pk else []
    return out


def _link_ids(obj, attr):
    """Ids of the linked reference rows, sorted so before/after audit snapshots compare."""
    return sorted(str(i) for i in getattr(obj, attr).values_list("pk", flat=True))


def _unique(ids):
    """Duplicates are normalised away (first occurrence wins) rather than rejected."""
    return list(dict.fromkeys(str(i) for i in ids))


def _resolve(kind, ids, field, *, allowed=None, owner="", keep=()):
    """Reference rows for ``ids``. Each must exist and be active (``keep`` ids may be retired:
    they are links already stored, kept as history). When ``allowed`` is given, each must also be
    one of those ids, else the error names what to do about it."""
    ids = _unique(ids)
    rows = configuration.references_by_id(kind, ids)
    noun = SINGULAR[kind]
    missing = [i for i in ids if i not in rows]
    if missing:
        raise RuleViolation(field, f"Unknown {noun}: {', '.join(missing)}.", "unknown")
    retired = [rows[i].name for i in ids if not rows[i].active and i not in keep]
    if retired:
        raise RuleViolation(
            field, f"{', '.join(retired)} is no longer in use; choose another {noun}.", "inactive"
        )
    if allowed is not None:
        outside = [rows[i].name for i in ids if i not in allowed]
        if outside:
            raise RuleViolation(
                field,
                f"{', '.join(outside)} {'is' if len(outside) == 1 else 'are'} not among "
                f"{owner}'s {kind}. Add {'it' if len(outside) == 1 else 'them'} to the employer "
                f"profile first, or remove {'it' if len(outside) == 1 else 'them'} here.",
                f"{noun}_not_in_employer",
            )
    return [rows[i] for i in ids]


def _check_not_in_use(employer, key, rows):
    """Refuse to drop a county or sector that a draft or open opportunity of this employer still
    uses; closed, expired and archived ones keep it as history."""
    attr, _kind = LINKS[key]
    dropped = set(_link_ids(employer, attr)) - {str(r.pk) for r in rows}
    if not dropped:
        return
    live = Opportunity.objects.filter(
        employer=employer,
        archived_at__isnull=True,
        status__in=[Opportunity.DRAFT, Opportunity.OPEN],
        **{f"{attr}__in": dropped},
    ).distinct()
    if (first := live.first()) is not None:
        names = ", ".join(
            getattr(employer, attr).filter(pk__in=dropped).values_list("name", flat=True)
        )
        raise RuleViolation(
            key,
            f"Cannot remove {names}: the opportunity \u201c{first.title}\u201d still uses it"
            f"{'' if live.count() == 1 else f' (and {live.count() - 1} more)'}. "
            f"Change those opportunities first.",
            "in_use",
        )


def _check_investigation(under, note):
    if under and not (note or "").strip():
        raise RuleViolation(
            "investigation_note", "Say why the employer is under investigation.", "note_required"
        )


@transaction.atomic
def create_employer(*, actor, data, confirm_duplicate=False):
    if not confirm_duplicate and (matches := find_similar(data["name"])):
        raise DuplicateWarning(matches)
    data = dict(data)
    _check_investigation(data.get("under_investigation"), data.get("investigation_note"))
    links = {k: data.pop(k) for k in LINKS if k in data}
    resolved = {k: _resolve(LINKS[k][1], v, k) for k, v in links.items()}
    e = Employer.objects.create(**data)
    for k, rows in resolved.items():
        getattr(e, LINKS[k][0]).set(rows)
    audit.record(
        actor=actor, action="employer.created", object_type="employer", object_id=e.pk,
        after=_snapshot(e),
    )  # fmt: skip
    return e


@transaction.atomic
def update_employer(*, actor, employer, data, confirm_duplicate=False):
    if (
        "name" in data
        and norm(data["name"]) != employer.name_normalised
        and not confirm_duplicate
        and (matches := find_similar(data["name"], exclude=employer.pk))
    ):
        raise DuplicateWarning(matches)
    before = _snapshot(employer)
    data = dict(data)
    if "under_investigation" in data or "investigation_note" in data:
        on = data.get("under_investigation", employer.under_investigation)
        if not on:
            data["investigation_note"] = ""  # clearing the flag clears its note
        _check_investigation(on, data.get("investigation_note", employer.investigation_note))
    links = {k: data.pop(k) for k in LINKS if k in data}
    resolved = {k: _resolve(LINKS[k][1], v, k, keep=before[k]) for k, v in links.items()}
    for k, rows in resolved.items():
        _check_not_in_use(employer, k, rows)
    for k, v in data.items():
        setattr(employer, k, v)
    employer.save()
    for k, rows in resolved.items():
        getattr(employer, LINKS[k][0]).set(rows)
    after = _snapshot(employer)
    changed = [k for k in after if after[k] != before[k]]
    if changed:
        audit.record(
            actor=actor, action="employer.updated", object_type="employer", object_id=employer.pk,
            before={k: before[k] for k in changed}, after={k: after[k] for k in changed},
        )  # fmt: skip
    return employer


# Sent after a contact is saved, with the saved ``contact``. The employer portal listens, so a
# person's sign-in follows their contact record without this module knowing about it.
contact_saved = Signal()


def set_contact_email(contact, email):
    """Put a contact's e-mail address back, without treating it as an edit."""
    EmployerContact.objects.filter(pk=contact.pk).update(email=email)
    contact.email = email


def _audited(data):
    """The audit trail never holds an e-mail address: it records that one was set."""
    out = {k: v for k, v in data.items() if k != "email"}
    if "email" in data:
        out["email_set"] = bool(data["email"])
    return out


@transaction.atomic
def save_contact(*, actor, employer, data, contact=None):
    """Create or update a contact; making one primary demotes the previous primary."""
    if data.get("is_primary"):
        employer.contacts.exclude(pk=getattr(contact, "pk", None)).update(is_primary=False)
    if contact is None:
        contact = EmployerContact.objects.create(employer=employer, **data)
        action, before = "employer.contact_added", None
    else:
        before = _audited({k: getattr(contact, k) for k in data})
        for k, v in data.items():
            setattr(contact, k, v)
        contact.save()
        action = "employer.contact_updated"
    contact_saved.send(sender=EmployerContact, contact=contact)
    audit.record(
        actor=actor, action=action, object_type="employer", object_id=employer.pk,
        before=before, after={"contact": str(contact.pk), **_audited(data)},
    )  # fmt: skip
    return contact


@transaction.atomic
def remove_contact(*, actor, employer, contact):
    snap = {"contact": str(contact.pk), "name": contact.name}
    try:
        with transaction.atomic():
            contact.delete()
    except ProtectedError as exc:  # something is linked to this person: today, a portal sign-in
        raise RuleViolation(
            "contact",
            f"{contact.name} can sign in to the employer portal. Suspend the account, or withdraw "
            "the invitation, before removing the person.",
            "has_portal_access",
        ) from exc
    audit.record(
        actor=actor, action="employer.contact_removed", object_type="employer",
        object_id=employer.pk, before=snap,
    )  # fmt: skip


MAX_RATING = 5


@transaction.atomic
def add_feedback(*, actor, employer, data):
    """Log one piece of feedback. A rating outside 1 to 5 or a date in the future is refused."""
    if not 1 <= data["rating"] <= MAX_RATING:
        raise RuleViolation("rating", f"Rate from 1 to {MAX_RATING}.", "invalid_rating")
    if data["given_on"] > timezone.localdate():
        raise RuleViolation("given_on", "The date cannot be in the future.", "future_date")
    data = dict(data)
    scores = _clean_scores(data.pop("scores", None) or {})
    row = EmployerFeedback.objects.create(employer=employer, recorded_by=actor, **data)
    for criterion, score in scores:
        EmployerFeedbackScore.objects.create(feedback=row, criterion=criterion, score=score)
    audit.record(
        actor=actor, action="employer.feedback_added", object_type="employer",
        object_id=employer.pk,
        after={"feedback": str(row.pk), "party": row.party, "source": row.source,
               "rating": row.rating, "criteria_scored": len(scores)},
    )  # fmt: skip
    return row


def has_exit_rating(placement_id) -> bool:
    return EmployerFeedback.objects.filter(
        placement_id=placement_id, source=EmployerFeedback.EXIT_FORM
    ).exists()


def add_exit_rating(*, actor, employer_id, placement_id, rating, given_on):
    """The youth's exit rating of a job counts as one piece of youth feedback about that employer
    (D-079: exit feedback feeds employer indicators). One per placement; it carries the rating
    only, never the comment, so the employer view cannot trace it to the youth."""
    existing = EmployerFeedback.objects.filter(
        placement_id=placement_id, source=EmployerFeedback.EXIT_FORM
    )
    if employer_id is None or existing.exists():
        return None
    return add_feedback(
        actor=actor,
        employer=Employer.objects.get(pk=employer_id),
        data={
            "party": EmployerFeedback.YOUTH,
            "source": EmployerFeedback.EXIT_FORM,
            "rating": rating,
            "given_on": min(given_on, timezone.localdate()),
            "placement_id": placement_id,
            "kind": EmployerFeedback.PLACEMENT,
            "channel": "exit feedback",
        },
    )


def _clean_scores(scores: dict) -> list:
    """``{criterion code: score}`` to ``[(criterion, score)]``. An unknown or switched-off
    criterion, or a score outside 1 to 5, is refused."""
    out = []
    for code, score in scores.items():
        criterion = FeedbackCriterion.objects.filter(code=code, active=True).first()
        if criterion is None:
            raise RuleViolation("scores", "That criterion is not in use.", "unknown_criterion")
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= MAX_RATING:
            raise RuleViolation(
                "scores", f"Score {criterion.name} from 1 to {MAX_RATING}.", "invalid_score"
            )
        out.append((criterion, score))
    return out


def criteria(active_only=True):
    rows = FeedbackCriterion.objects.all()
    return rows.filter(active=True) if active_only else rows


def set_review_status(*, actor, employer, feedback, status, reason=""):
    """Leave an entry out of the counts, or count it again. The reason goes to the audit trail."""
    if status not in (EmployerFeedback.INCLUDED, EmployerFeedback.EXCLUDED):
        raise RuleViolation("review_status", "Unknown status.", "invalid_status")
    if status == EmployerFeedback.EXCLUDED and not reason.strip():
        raise RuleViolation("reason", "Say why this is being left out.", "reason_required")
    before = feedback.review_status
    feedback.review_status = status
    feedback.save(update_fields=["review_status"])
    audit.record(
        actor=actor, action="employer.feedback_review", object_type="employer",
        object_id=employer.pk, before={"feedback": str(feedback.pk), "review_status": before},
        after={"feedback": str(feedback.pk), "review_status": status}, reason=reason.strip(),
    )  # fmt: skip
    return feedback


def criterion_summary(employer_id, since: date) -> list:
    """Per active criterion: how many scores and their sum, from counted entries only."""
    rows = (
        EmployerFeedbackScore.objects.filter(
            feedback__employer_id=employer_id,
            feedback__given_on__gte=since,
            feedback__review_status=EmployerFeedback.INCLUDED,
            criterion__active=True,
        )
        .values("criterion__code", "criterion__name", "criterion__position")
        .annotate(count=Count("pk"), total=Sum("score"))
        .order_by("criterion__position", "criterion__name")
    )
    return [
        {"code": r["criterion__code"], "name": r["criterion__name"], "count": r["count"],
         "total": r["total"] or 0}
        for r in rows
    ]  # fmt: skip


@transaction.atomic
def remove_feedback(*, actor, employer, feedback, reason):
    """Withdraw an entry that was logged by mistake. The reason is kept in the audit trail."""
    if not reason.strip():
        raise RuleViolation("reason", "Say why this is being removed.", "reason_required")
    snap = {"feedback": str(feedback.pk), "rating": feedback.rating, "source": feedback.source}
    feedback.delete()
    audit.record(
        actor=actor, action="employer.feedback_removed", object_type="employer",
        object_id=employer.pk, before=snap, reason=reason.strip(),
    )  # fmt: skip


def feedback_counts(employer_id, since: date, positive_from: int) -> dict:
    """Entries given on or after ``since``: how many, and how many rated ``positive_from`` or more.
    Every entry has a stated source, so all of them count."""
    rows = EmployerFeedback.objects.filter(
        employer_id=employer_id, given_on__gte=since, review_status=EmployerFeedback.INCLUDED
    )
    return {"count": rows.count(), "positive": rows.filter(rating__gte=positive_from).count()}


def feedback_ratings(employer_id, since: date) -> dict:
    """Entries given on or after ``since``: how many, the sum of their ratings and the lowest.
    Numbers only: nothing a person wrote."""
    rows = EmployerFeedback.objects.filter(
        employer_id=employer_id, given_on__gte=since, review_status=EmployerFeedback.INCLUDED
    )
    agg = rows.aggregate(count=Count("pk"), total=Sum("rating"), lowest=Min("rating"))
    return {"count": agg["count"], "total": agg["total"] or 0, "lowest": agg["lowest"]}


def history(employer):
    return audit.history("employer", employer.pk)


# --- opportunities (T-045, FR-12..FR-15) -----------------------------------------------------

OPP_FIELDS = (
    "title", "kind", "location", "positions", "description", "start_date", "closing_date",
)  # fmt: skip


class RuleViolation(Exception):
    def __init__(self, field, message, code):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def _opp_snapshot(o):
    out = {f: (None if getattr(o, f) is None else str(getattr(o, f))) for f in OPP_FIELDS}
    out["employer"] = str(o.employer_id)
    for key, (attr, _kind) in LINKS.items():
        out[key] = _link_ids(o, attr) if o.pk else []
    return out


def _check_dates(start, closing):
    if start and closing and closing < start:
        raise RuleViolation("closing_date", "Closing date is before the start date.", "bad_dates")


def _opportunity_links(employer, data, opportunity=None, *, employer_changed=False):
    """Resolve the counties and sectors an opportunity will have, each a subset of its employer's.

    Links the opportunity already stores stay valid (older records may predate this rule and are
    kept as history); anything newly added must belong to the employer. When the employer changes
    nothing is carried over unchecked: the stored links are re-validated against the new one."""
    out = {}
    for key, (attr, kind) in LINKS.items():
        stored = _link_ids(opportunity, attr) if opportunity else []
        if key in data:
            ids = data[key]
        elif employer_changed:
            ids = stored
        else:
            continue
        keep = [] if employer_changed else stored
        allowed = set(_link_ids(employer, attr)) | set(keep)
        out[key] = _resolve(kind, ids, key, allowed=allowed, owner=employer.name, keep=keep)
    return out


@transaction.atomic
def create_opportunity(*, actor, employer, data):
    if employer.status in Employer.BLOCKED:
        raise RuleViolation("employer", f"Employer is {employer.status}.", "employer_inactive")
    data = dict(data)
    _check_dates(data.get("start_date"), data.get("closing_date"))
    links = _opportunity_links(employer, {k: data.pop(k) for k in LINKS if k in data})
    o = Opportunity.objects.create(employer=employer, **data)
    for key, rows in links.items():
        getattr(o, LINKS[key][0]).set(rows)
    audit.record(
        actor=actor, action="opportunity.created", object_type="opportunity", object_id=o.pk,
        after=_opp_snapshot(o),
    )  # fmt: skip
    return o


@transaction.atomic
def update_opportunity(*, actor, opportunity, data):
    if opportunity.status in (Opportunity.CLOSED, Opportunity.EXPIRED):
        raise RuleViolation("status", "Reopen the opportunity before editing it.", "locked")
    data = dict(data)
    employer = data.pop("employer", None) or opportunity.employer
    changed_employer = employer.pk != opportunity.employer_id
    if changed_employer:
        if opportunity.status != Opportunity.DRAFT:
            raise RuleViolation(
                "employer_id",
                "The employer can only be changed while the opportunity is a draft.",
                "employer_locked",
            )
        if employer.status in Employer.BLOCKED or employer.archived_at is not None:
            raise RuleViolation("employer_id", "Choose an active employer.", "employer_inactive")
    merged = {**{f: getattr(opportunity, f) for f in ("start_date", "closing_date")}, **data}
    _check_dates(merged["start_date"], merged["closing_date"])
    if (
        opportunity.status == Opportunity.OPEN
        and merged["closing_date"]
        and merged["closing_date"] < date.today()
    ):
        raise RuleViolation("closing_date", "Closing date is in the past.", "past_closing")
    links = _opportunity_links(
        employer, {k: data.pop(k) for k in LINKS if k in data}, opportunity,
        employer_changed=changed_employer,
    )  # fmt: skip
    before = _opp_snapshot(opportunity)
    for k, v in data.items():
        setattr(opportunity, k, v)
    opportunity.employer = employer
    opportunity.save()
    for key, rows in links.items():
        getattr(opportunity, LINKS[key][0]).set(rows)
    after = _opp_snapshot(opportunity)
    changed = [k for k in after if after[k] != before[k]]
    if changed:
        audit.record(
            actor=actor, action="opportunity.updated", object_type="opportunity",
            object_id=opportunity.pk,
            before={k: before[k] for k in changed}, after={k: after[k] for k in changed},
        )  # fmt: skip
    return opportunity


def _check_can_open(opportunity, today):
    """The rules for opening: an active employer and a closing date that is still to come."""
    if opportunity.employer.status in Employer.BLOCKED:
        status = opportunity.employer.status
        raise RuleViolation("employer", f"Employer is {status}.", "employer_inactive")
    if not opportunity.closing_date or opportunity.closing_date < today:
        raise RuleViolation(
            "closing_date", "Set a closing date in the future before opening.", "closing_date"
        )


@transaction.atomic
def transition(*, actor, opportunity, to, reason="", today=None):
    """Move an opportunity along the state machine; opening needs a future closing date. Opening
    answers any publish request the company made."""
    today = today or date.today()
    if to not in Opportunity.TRANSITIONS.get(opportunity.status, set()):
        raise RuleViolation(
            "status", f"Cannot go from {opportunity.status} to {to}.", "bad_transition"
        )
    if to == Opportunity.OPEN:
        _check_can_open(opportunity, today)
    before = opportunity.status
    opportunity.status = to
    fields = ["status", "updated_at"]
    if to == Opportunity.OPEN and (
        opportunity.publish_requested_at or opportunity.publish_declined_at
    ):
        notify.resolve(f"publish:{opportunity.pk}")
        opportunity.publish_requested_at = opportunity.publish_declined_at = None
        opportunity.publish_requested_by = opportunity.publish_declined_reason = ""
        fields += [
            "publish_requested_at", "publish_requested_by", "publish_declined_at",
            "publish_declined_reason",
        ]  # fmt: skip
    opportunity.save(update_fields=fields)
    audit.record(
        actor=actor, action=f"opportunity.{to}", object_type="opportunity",
        object_id=opportunity.pk, before={"status": before}, after={"status": to}, reason=reason,
    )  # fmt: skip
    return opportunity


@transaction.atomic
def request_publish(*, actor, opportunity, label, today=None):
    """The company asks PI staff to open this opportunity. Staff see it waiting for approval; the
    company sees "waiting" until staff open it or decline with a reason."""
    today = today or date.today()
    if Opportunity.OPEN not in Opportunity.TRANSITIONS.get(opportunity.status, set()):
        raise RuleViolation("status", "This opportunity cannot be published now.", "bad_transition")
    if opportunity.publish_requested_at:
        raise RuleViolation("status", "Already waiting for approval.", "already_requested")
    _check_can_open(opportunity, today)
    opportunity.publish_requested_at = timezone.now()
    opportunity.publish_requested_by = (label or "")[:150]
    opportunity.publish_declined_at, opportunity.publish_declined_reason = None, ""
    opportunity.save(
        update_fields=[
            "publish_requested_at",
            "publish_requested_by",
            "publish_declined_at",
            "publish_declined_reason",
            "updated_at",
        ]  # fmt: skip
    )
    audit.record(
        actor=actor, action="opportunity.publish_requested", object_type="opportunity",
        object_id=opportunity.pk, after={"status": opportunity.status},
    )  # fmt: skip
    notify.notify(
        "employer", title=f"{opportunity.employer.name} asks to open “{opportunity.title}”",
        link=f"/opportunities/{opportunity.pk}", permission="employers.edit",
        group_key=f"publish:{opportunity.pk}",
    )  # fmt: skip
    return opportunity


@transaction.atomic
def withdraw_publish_request(*, actor, opportunity):
    if not opportunity.publish_requested_at:
        raise RuleViolation("status", "Nothing is waiting for approval.", "not_requested")
    opportunity.publish_requested_at, opportunity.publish_requested_by = None, ""
    opportunity.save(update_fields=["publish_requested_at", "publish_requested_by", "updated_at"])
    audit.record(
        actor=actor, action="opportunity.publish_withdrawn", object_type="opportunity",
        object_id=opportunity.pk,
    )  # fmt: skip
    return opportunity


@transaction.atomic
def decline_publish(*, actor, opportunity, reason):
    """Staff turn a publish request down. The reason is shown to the company."""
    reason = (reason or "").strip()
    if not opportunity.publish_requested_at:
        raise RuleViolation("status", "Nothing is waiting for approval.", "not_requested")
    if not reason:
        raise RuleViolation("reason", "Say why, so the company can fix it.", "reason_required")
    notify.resolve(f"publish:{opportunity.pk}")
    opportunity.publish_requested_at, opportunity.publish_requested_by = None, ""
    opportunity.publish_declined_at = timezone.now()
    opportunity.publish_declined_reason = reason[:500]
    opportunity.save(
        update_fields=[
            "publish_requested_at",
            "publish_requested_by",
            "publish_declined_at",
            "publish_declined_reason",
            "updated_at",
        ]  # fmt: skip
    )
    audit.record(
        actor=actor, action="opportunity.publish_declined", object_type="opportunity",
        object_id=opportunity.pk, reason=reason,
    )  # fmt: skip
    return opportunity


def expire_due(*, today=None):
    """Scheduled job: open opportunities past their closing date become expired. Idempotent."""
    today = today or date.today()
    due = Opportunity.objects.filter(status=Opportunity.OPEN, closing_date__lt=today)
    n = 0
    for o in due:
        transition(actor=None, opportunity=o, to=Opportunity.EXPIRED, reason="closing date passed")
        n += 1
    return n


def accepts_referrals(opportunity_id) -> bool:
    """For the referral workflow (T-046): only an open, not-yet-past opportunity takes referrals."""
    return Opportunity.objects.filter(
        pk=opportunity_id, status=Opportunity.OPEN, closing_date__gte=date.today()
    ).exists()


PATTERN_NAMES = {
    "full_time": "full time",
    "part_time": "part time",
    "shift": "shift work",
    "casual": "casual or short contract",
    "remote": "remote or home based",
}


def _typed(requirement, data):
    """Resolve typed ids to rows, drop values that do not belong to the factor, and write the
    plain-English description when none was given."""
    factor = data.get("factor", requirement.factor if requirement else "other")
    keep = OpportunityRequirement.TYPED.get(factor, ())
    out = dict(data)
    for fk, key, kind, label in (
        ("qualification_level", "qualification_level_id", "qualification-levels", "level"),
        ("skill", "skill_id", "skills", "skill"),
    ):
        if key in out and out[key] is not None:
            row = configuration.active_reference(kind, out[key])
            if row is None:
                raise RuleViolation(key, f"Unknown {label}.", "invalid")
            out[fk] = row
        elif key in out:
            out[fk] = None
        out.pop(key, None)
    level = out["qualification_level"] if "qualification_level" in out else (
        requirement.qualification_level if requirement else None
    )  # fmt: skip
    if out.get("min_grade_id"):
        if level is None:
            raise RuleViolation("min_grade_id", "Choose the level first.", "invalid")
        grade = configuration.active_grade(level.pk, out["min_grade_id"])
        if grade is None:
            raise RuleViolation(
                "min_grade_id", "That grade does not belong to this level.", "invalid"
            )
        out["min_grade"] = grade
    elif "min_grade_id" in out or (
        requirement and requirement.min_grade_id and "qualification_level" in out
        and (level is None or requirement.min_grade.level_id != level.pk)
    ):  # fmt: skip
        out["min_grade"] = None  # cleared, or the level changed so the old grade no longer fits
    out.pop("min_grade_id", None)
    if out.get("work_pattern") and out["work_pattern"] not in PATTERN_NAMES:
        raise RuleViolation("work_pattern", "Unknown work pattern.", "invalid")
    for f in (
        "qualification_level",
        "min_grade",
        "skill",
        "min_months",
        "needed_by",
        "work_pattern",
    ):
        if f not in keep and (f in out or (requirement and data.get("factor"))):
            out[f] = "" if f == "work_pattern" else None
    if (requirement is None and not out.get("description")) or (
        "description" in out and not out["description"]
    ):
        probe = {f: out.get(f, getattr(requirement, f, None)) for f in keep}
        if factor == "qualification" and probe.get("qualification_level"):
            name = probe["qualification_level"].name
            grade = probe.get("min_grade")
            out["description"] = (
                f"{name}, grade {grade.name} or above" if grade else f"{name} or higher"
            )
        elif factor == "skill" and probe.get("skill"):
            out["description"] = probe["skill"].name
        elif factor == "experience" and probe.get("min_months") is not None:
            out["description"] = f"At least {probe['min_months']} months of experience"
        elif factor == "availability" and (probe.get("needed_by") or probe.get("work_pattern")):
            bits = []
            if probe.get("needed_by"):
                bits.append(f"can start by {probe['needed_by']}")
            if probe.get("work_pattern"):
                bits.append(PATTERN_NAMES[probe["work_pattern"]])
            out["description"] = "Available: " + ", ".join(bits)
        else:
            raise RuleViolation("description", "Describe the requirement.", "required")
    return out


def _plain(d):
    """Audit-friendly copy: rows and dates become text."""
    return {
        k: (str(v) if v is not None and not isinstance(v, (str, int, bool)) else v)
        for k, v in d.items()
    }


@transaction.atomic
def save_requirement(*, actor, opportunity, data, requirement=None):
    if opportunity.status in (Opportunity.CLOSED, Opportunity.EXPIRED):
        raise RuleViolation("status", "Reopen the opportunity before editing it.", "locked")
    data = _typed(requirement, data)
    skill = data.get("skill")
    if skill is not None:
        twin = opportunity.requirements.filter(skill=skill)
        if requirement is not None:
            twin = twin.exclude(pk=requirement.pk)
        if twin.exists():
            raise RuleViolation("skill_id", f"“{skill.name}” is already required.", "duplicate")
    if requirement is None:
        requirement = OpportunityRequirement.objects.create(opportunity=opportunity, **data)
        action, before = "opportunity.requirement_added", None
    else:
        before = _plain({k: getattr(requirement, k) for k in data})
        for k, v in data.items():
            setattr(requirement, k, v)
        requirement.save()
        action = "opportunity.requirement_updated"
    audit.record(
        actor=actor, action=action, object_type="opportunity", object_id=opportunity.pk,
        before=before, after={"requirement": str(requirement.pk), **_plain(data)},
    )  # fmt: skip
    return requirement


MAX_SKILLS = 50  # a sanity limit on one request, not a product rule


def popular_skills(*, limit=8):
    """Skills opportunities ask for most, with how many opportunities want each. When fewer than
    ``limit`` skills have been asked for yet, the list is topped up from the skills list itself so
    a new installation still has something to start from (those carry ``used`` 0)."""
    from django.db.models import Count

    rows = (
        OpportunityRequirement.objects.filter(skill__isnull=False, skill__active=True)
        .values("skill")
        .annotate(n=Count("opportunity", distinct=True))
        .order_by("-n", "skill__name")[:limit]
    )
    used = {str(r["skill"]): r["n"] for r in rows}
    found = configuration.skills_by_ids(used)
    out = [{**found[k], "used": n} for k, n in used.items() if k in found]
    if len(out) < limit:
        _, more = configuration.search_skills(limit=limit + len(out))
        out += [{**m, "used": 0} for m in more if m["id"] not in used][: limit - len(out)]
    return out


@transaction.atomic
def sync_skill_requirements(*, actor, opportunity, items):
    """Make the opportunity's skill requirements exactly ``items`` (``skill_id``, ``is_mandatory``).

    One call saves the whole picker: skills not listed are removed, new ones added, and a kept
    skill only has its must-have flag updated. A skill repeated in ``items`` counts once."""
    if opportunity.status in (Opportunity.CLOSED, Opportunity.EXPIRED):
        raise RuleViolation("status", "Reopen the opportunity before editing it.", "locked")
    if len(items) > MAX_SKILLS:
        raise RuleViolation("skills", f"Choose at most {MAX_SKILLS} skills.", "too_many")
    want = {}
    for it in items:
        want[str(it["skill_id"])] = bool(it.get("is_mandatory"))
    rows = {}
    for sid in want:
        row = configuration.active_reference("skills", sid)
        if row is None:
            raise RuleViolation("skills", "One of the skills is not in the skills list.", "invalid")
        rows[sid] = row
    have = {str(r.skill_id): r for r in opportunity.requirements.filter(skill__isnull=False)}
    for sid, r in have.items():
        if sid not in want:
            remove_requirement(actor=actor, opportunity=opportunity, requirement=r)
    for sid, mandatory in want.items():
        r = have.get(sid)
        if r is None:
            save_requirement(
                actor=actor, opportunity=opportunity,
                data={"factor": "skill", "skill_id": sid, "is_mandatory": mandatory},
            )  # fmt: skip
        elif r.is_mandatory != mandatory:
            save_requirement(
                actor=actor, opportunity=opportunity,
                data={"is_mandatory": mandatory}, requirement=r,
            )  # fmt: skip
    return list(opportunity.requirements.all())


@transaction.atomic
def remove_requirement(*, actor, opportunity, requirement):
    if opportunity.status in (Opportunity.CLOSED, Opportunity.EXPIRED):
        raise RuleViolation("status", "Reopen the opportunity before editing it.", "locked")
    snap = {"requirement": str(requirement.pk), "description": requirement.description}
    requirement.delete()
    audit.record(
        actor=actor, action="opportunity.requirement_removed", object_type="opportunity",
        object_id=opportunity.pk, before=snap,
    )  # fmt: skip


def opportunity_history(opportunity):
    return audit.history("opportunity", opportunity.pk)


# --- Employer clustering for placement imports (T-087 stage B, doc 15 §8) ---------------------

LEGAL_SUFFIXES = {"ltd", "limited", "co", "company", "inc", "plc", "llc"}


class ClusterError(ValueError):
    """The decision cannot be made or reversed; the message is safe to show."""


def cluster_key(text):
    """Normalised grouping key: case, spacing and punctuation ignored, trailing legal suffixes
    (Ltd, Limited, Co, Company, Inc...) dropped. 'ACME Ltd.' and 'Acme Limited' share a key."""
    words = norm(text).split()
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return " ".join(words)


def build_clusters(names):
    """Group source spellings into review clusters, largest first. Suggestions only: each cluster
    lists existing employers (by name or alias) that share its key. Nothing is changed."""
    spellings = Counter(n.strip() for n in names if n and n.strip())
    groups = {}
    for text, n in spellings.items():
        groups.setdefault(cluster_key(text), []).append((text, n))
    existing = {}
    for e in Employer.objects.filter(archived_at__isnull=True):
        existing.setdefault(cluster_key(e.name), {})[str(e.pk)] = e.name
    for a in EmployerAlias.objects.select_related("employer").filter(
        employer__archived_at__isnull=True
    ):
        existing.setdefault(a.name_key, {})[str(a.employer_id)] = a.employer.name
    clusters = []
    for key, members in groups.items():
        members.sort(key=lambda m: (-m[1], m[0]))
        clusters.append(
            {
                "key": key,
                "spellings": [{"text": t, "count": n} for t, n in members],
                "count": sum(n for _, n in members),
                "suggested": [{"id": i, "name": nm} for i, nm in existing.get(key, {}).items()],
            }
        )
    return sorted(clusters, key=lambda c: (-c["count"], c["key"]))


def resolve_name(text):
    """The employer a source spelling was linked to, or None if no steward has decided it."""
    a = EmployerAlias.objects.filter(source_name=(text or "").strip()).first()
    return a.employer_id if a else None


def _add_alias(employer, text, decision):
    if EmployerAlias.objects.filter(source_name=text).exists():
        raise ClusterError(f"'{text}' is already linked to an employer.")
    return EmployerAlias.objects.create(
        employer=employer, source_name=text, name_key=cluster_key(text), decision=decision
    )


@transaction.atomic
def decide_cluster(*, actor, key, spellings, action, employer_id=None, source=""):
    """Link the spellings to an existing employer, create one employer, or keep them apart (one
    new employer per spelling). Returns the decision."""
    texts = list(dict.fromkeys(s.strip() for s in spellings if s and s.strip()))
    if not texts:
        raise ClusterError("Choose at least one spelling.")
    if action not in {c for c, _ in ClusterDecision.ACTIONS}:
        raise ClusterError(f"Unknown action '{action}'.")
    decision = ClusterDecision.objects.create(
        key=key, action=action, spellings=texts, source=source, decided_by=actor
    )
    created = []
    if action == ClusterDecision.LINK:
        employer = Employer.objects.filter(pk=employer_id, archived_at__isnull=True).first()
        if employer is None:
            raise ClusterError("Choose the existing employer to link to.")
        for t in texts:
            _add_alias(employer, t, decision)
    else:
        groups = [texts] if action == ClusterDecision.CREATE else [[t] for t in texts]
        for group in groups:
            employer = create_employer(actor=actor, data={"name": group[0]}, confirm_duplicate=True)
            created.append(str(employer.pk))
            for t in group:
                _add_alias(employer, t, decision)
    decision.created_employers = created
    decision.save(update_fields=["created_employers"])
    audit.record(
        actor=actor, action="employer.cluster_decided", object_type="cluster_decision",
        object_id=decision.pk,
        after={"action": action, "key": key, "spellings": len(texts), "created": len(created)},
    )  # fmt: skip
    return decision


@transaction.atomic
def reverse_decision(*, actor, decision):
    """Undo a decision: remove its aliases and delete the employers it created. Refused if a
    created employer is already in use (placements or opportunities point at it)."""
    if decision.reversed_at:
        raise ClusterError("This decision was already reversed.")
    decision.aliases.all().delete()
    for emp in Employer.objects.filter(pk__in=decision.created_employers):
        try:
            with transaction.atomic():
                emp.delete()
        except ProtectedError as exc:
            raise ClusterError(
                f"'{emp.name}' is already used by placements or opportunities; unlink those first."
            ) from exc
    decision.reversed_at, decision.reversed_by = timezone.now(), actor
    decision.save(update_fields=["reversed_at", "reversed_by"])
    audit.record(
        actor=actor, action="employer.cluster_reversed", object_type="cluster_decision",
        object_id=decision.pk, after={"key": decision.key},
    )  # fmt: skip
    return decision


def enrich_from_import(*, actor, employer_id, address="", contact_name="", phone="", email=""):
    """Add what a placement file knows about an employer without overwriting anything: the
    address only if blank, a contact only if one with that name does not exist (N-03: phone and
    email are stored as received). Returns what was added, so a rollback can undo exactly it."""
    employer = Employer.objects.get(pk=employer_id)
    undone = {}
    if address.strip() and not employer.address:
        employer.address = address.strip()[:200]
        employer.save(update_fields=["address", "updated_at"])
        undone["address"] = employer.address
    name = contact_name.strip()
    if (
        name
        and (phone.strip() or email.strip())
        and not employer.contacts.filter(name__iexact=name).exists()
    ):
        c = save_contact(
            actor=actor, employer=employer,
            data={"name": name[:150], "phone": phone.strip()[:50], "email": email.strip()[:200],
                  "is_primary": not employer.contacts.exists()},
        )  # fmt: skip
        undone["contact"] = str(c.pk)
    return undone


def undo_enrichment(*, employer_id, undone):
    """Remove what ``enrich_from_import`` added, if it is still as it was."""
    employer = Employer.objects.filter(pk=employer_id).first()
    if employer is None:
        return
    if "contact" in undone:
        EmployerContact.objects.filter(pk=undone["contact"]).delete()
    if "address" in undone and employer.address == undone["address"]:
        employer.address = ""
        employer.save(update_fields=["address", "updated_at"])


@transaction.atomic
def reverse_source(*, actor, source):
    """Reverse every live cluster decision made for one source (e.g. an import batch)."""
    n = 0
    for d in ClusterDecision.objects.filter(source=source, reversed_at__isnull=True):
        reverse_decision(actor=actor, decision=d)
        n += 1
    return n


def compatibility_inputs(opportunity_id):
    """What the compatibility rules read from an opportunity, or None when it does not exist.
    Each requirement carries its typed value; a requirement the rules cannot compare (free text,
    or a category they do not check) has ``structured`` false so the caller can say so."""
    o = Opportunity.objects.filter(pk=opportunity_id).select_related("employer").first()
    if o is None:
        return None
    rows = []
    for r in o.requirements.select_related("qualification_level", "min_grade", "skill"):
        rows.append(
            {
                "id": str(r.pk),
                "factor": r.factor,
                "description": r.description,
                "mandatory": r.is_mandatory,
                "structured": r.factor in r.TYPED and not r.needs_structuring,
                "level_rank": r.qualification_level.rank if r.qualification_level_id else None,
                "min_grade_rank": r.min_grade.rank if r.min_grade_id else None,
                "min_grade": r.min_grade.name if r.min_grade_id else "",
                "skill_id": str(r.skill_id) if r.skill_id else None,
                "min_months": r.min_months,
                "needed_by": r.needed_by.isoformat() if r.needed_by else None,
                "work_pattern": r.work_pattern,
            }
        )
    return {
        "id": str(o.pk),
        "title": o.title,
        "status": o.status,
        "employer": {
            "id": str(o.employer_id),
            "name": o.employer.name,
            "active": o.employer.status not in Employer.BLOCKED,
            "status": o.employer.status,
            "under_investigation": o.employer.under_investigation,
        },
        "sector_ids": [str(i) for i in o.sectors.values_list("pk", flat=True)],
        "requirements": rows,
    }


# --- for reporting (T-070) -------------------------------------------------------------------


def report_facts() -> dict:
    """Active employers and every live opportunity, as plain facts. An employer or opportunity
    in several counties or sectors lists all of them (``county_ids``, ``sector_ids``; empty when
    none is recorded)."""
    counties, sectors, opp_counties, opp_sectors = {}, {}, {}, {}
    for owner, county in EmployerCounty.objects.values_list("employer_id", "county_id"):
        counties.setdefault(owner, []).append(county)
    for owner, sector in EmployerSector.objects.values_list("employer_id", "sector_id"):
        sectors.setdefault(owner, []).append(sector)
    for owner, county in OpportunityCounty.objects.values_list("opportunity_id", "county_id"):
        opp_counties.setdefault(owner, []).append(county)
    for owner, sector in OpportunitySector.objects.values_list("opportunity_id", "sector_id"):
        opp_sectors.setdefault(owner, []).append(sector)
    employers = [
        {"id": i, "name": n, "county_ids": counties.get(i, []), "sector_ids": sectors.get(i, [])}
        for i, n in Employer.objects.filter(
            status=Employer.ACTIVE, archived_at__isnull=True
        ).values_list("pk", "name")
    ]
    opportunities = [
        {
            "id": i, "status": s, "closing": d, "employer_id": e,
            "county_ids": opp_counties.get(i, []), "sector_ids": opp_sectors.get(i, []),
            "created_at": t,
        }
        for i, s, d, e, t in Opportunity.objects.filter(
            archived_at__isnull=True, employer__archived_at__isnull=True
        ).values_list("pk", "status", "closing_date", "employer_id", "created_at")
    ]  # fmt: skip
    return {"employers": employers, "opportunities": opportunities, "sectors_of": sectors}


def employer_names(ids=None) -> dict:
    """``{employer id: name}`` for the given employers (all when none are given)."""
    qs = Employer.objects.all() if ids is None else Employer.objects.filter(pk__in=list(ids))
    return dict(qs.values_list("pk", "name"))


def county_names(opportunity) -> str:
    """The opportunity's counties as one readable line (``""`` when none)."""
    return ", ".join(opportunity.counties.order_by("name").values_list("name", flat=True))


def brief_employers(ids) -> dict:
    return {
        e.pk: {"name": e.name, "detail": ", ".join(c.name for c in e.counties.order_by("name"))}
        for e in Employer.objects.filter(pk__in=list(ids)).prefetch_related("counties")
    }


def contact_emails(employer_id) -> list[str]:
    """E-mail addresses on the employer's contact list, the primary contact first."""
    seen, out = set(), []
    for c in EmployerContact.objects.filter(employer_id=employer_id).exclude(email=""):
        address = c.email.strip()
        if address and address.lower() not in seen:
            seen.add(address.lower())
            out.append(address)
    return out


def brief_opportunities(ids) -> dict:
    out = {}
    for o in Opportunity.objects.filter(pk__in=list(ids)).select_related("employer"):
        close = f" · closes {o.closing_date.isoformat()}" if o.closing_date else ""
        out[o.pk] = {
            "name": o.title,
            "detail": f"{o.employer.name} · {o.get_status_display()}{close}",
        }
    return out


# --- list filters, shared by the tables and their exports ------------------------------------


def filter_employers(params):
    """The employers list as a queryset. A bad id raises ``ValueError``."""
    qs = archived_filter(Employer.objects.prefetch_related("sectors", "counties"), params)
    if q := params.get("q", "").strip():
        qs = qs.filter(name_normalised__contains=norm(q))
    if params.get("status") in {s for s, _ in Employer.STATUSES}:
        qs = qs.filter(status=params["status"])
    if params.get("sector"):
        qs = qs.filter(sectors__id=uuid.UUID(params["sector"]))
    if params.get("county"):
        qs = qs.filter(counties__id=uuid.UUID(params["county"]))
    return qs


def filter_opportunities(params):
    """The opportunities list as a queryset. A bad id raises ``ValueError``."""
    qs = archived_filter(
        Opportunity.objects.select_related("employer").prefetch_related("counties", "sectors"),
        params,
    )
    if params.get("archived") != "1":  # an archived employer takes its opportunities with it
        qs = qs.filter(employer__archived_at__isnull=True)
    if q := params.get("q", "").strip():
        qs = qs.filter(title__icontains=q)
    if params.get("status") in {s for s, _ in Opportunity.STATUSES}:
        qs = qs.filter(status=params["status"])
    if params.get("kind") in {k for k, _ in Opportunity.TYPES}:
        qs = qs.filter(kind=params["kind"])
    if params.get("awaiting") == "1":  # companies asking PI staff to publish
        qs = qs.filter(publish_requested_at__isnull=False)
    if params.get("employer"):
        qs = qs.filter(employer_id=uuid.UUID(params["employer"]))
    return qs


def _names(rows):
    return ", ".join(sorted(r.name for r in rows))


def _contact_line(c) -> str:
    who = f"{c.name} ({c.role})" if c.role else c.name
    return ", ".join(x for x in (who, c.email, c.phone) if x)


def export_employers(user, params, keys=None) -> list[dict]:
    """Employers as plain rows for an export. Only the keys asked for (``None`` = all) are worked
    out. No notes. Company contacts (name, role, email, phone) are offered as one cell each."""
    want = lambda k: keys is None or k in keys  # noqa: E731
    qs = filter_employers(params).order_by("name", "pk").distinct()
    if want("contacts"):
        qs = qs.prefetch_related("contacts")
    found = list(qs)
    counts: dict = {}
    if want("opportunities") or want("open_opportunities"):
        for emp_id, status in Opportunity.objects.filter(
            employer_id__in=[e.pk for e in found]
        ).values_list("employer_id", "status"):
            c = counts.setdefault(emp_id, {"all": 0, "open": 0})
            c["all"] += 1
            c["open"] += status == Opportunity.OPEN
    return [
        {
            "name": e.name,
            "status": e.get_status_display(),
            "sectors": _names(e.sectors.all()),
            "counties": _names(e.counties.all()),
            "sub_county": e.sub_county,
            "address": e.address,
            "website": e.website,
            "about": e.description,
            "opportunities": counts.get(e.pk, {}).get("all", 0),
            "open_opportunities": counts.get(e.pk, {}).get("open", 0),
            "contacts": "; ".join(_contact_line(c) for c in e.contacts.all())
            if want("contacts")
            else "",
            "registered_on": e.created_at.date().isoformat(),
        }
        for e in found
    ]


def export_opportunities(user, params, keys=None) -> list[dict]:
    """Opportunities as plain rows for an export. No notes."""
    return [
        {
            "title": o.title,
            "employer": o.employer.name,
            "kind": o.get_kind_display(),
            "status": o.get_status_display(),
            "counties": _names(o.counties.all()),
            "sectors": _names(o.sectors.all()),
            "positions": o.positions,
            "location": o.location,
            "start_date": o.start_date.isoformat() if o.start_date else "",
            "closing_date": o.closing_date.isoformat() if o.closing_date else "",
            "description": o.description,
            "created_on": o.created_at.date().isoformat(),
        }
        for o in filter_opportunities(params).order_by("title", "pk").distinct()
    ]


# The company-scoped functions the employer portal calls. Imported last because ``own`` imports
# this module; always import ``services``, never ``own``.
from . import own as _own  # noqa: E402

Missing = _own.Missing
KIND_CHOICES = _own.KIND_CHOICES
FACTOR_CHOICES = _own.FACTOR_CHOICES
contact_by_email = _own.contact_by_email
contact_dict = _own.contact_dict
contacts_of = _own.contacts_of
create_own_opportunity = _own.create_own_opportunity
move_own_opportunity = _own.move_own_opportunity
opportunity_detail = _own.opportunity_detail
opportunity_figures = _own.opportunity_figures
opportunity_summary = _own.opportunity_summary
own_contact = _own.own_contact
own_opportunities = _own.own_opportunities
own_opportunity = _own.own_opportunity
LogoError = _own.LogoError
own_logo = _own.own_logo
own_profile = _own.own_profile
publish_request_dict = _own.publish_request_dict
refs = _own.refs
remove_own_contact = _own.remove_own_contact
remove_own_logo = _own.remove_own_logo
remove_own_requirement = _own.remove_own_requirement
requirement_dict = _own.requirement_dict
save_own_contact = _own.save_own_contact
save_own_logo = _own.save_own_logo
save_own_requirement = _own.save_own_requirement
sync_own_skills = _own.sync_own_skills
update_own_opportunity = _own.update_own_opportunity
update_own_profile = _own.update_own_profile


# --- reviews opened by low ratings (NEW-028, D-078) -------------------------------------------

REVIEW_REASONS = {
    EmployerReview.LOW_AVERAGE: "Recent ratings average below the set level",
    EmployerReview.VERY_POOR: "At least one rating of 1 (very poor)",
}


@transaction.atomic
def open_review(*, employer_id, reasons, ratings_count, today):
    """Open a review unless one is already open. Returns the new review or None. It changes
    nothing about the employer: no suspension, no status change."""
    if (
        not reasons
        or EmployerReview.objects.filter(
            employer_id=employer_id, status=EmployerReview.OPEN
        ).exists()
    ):
        return None
    review = EmployerReview.objects.create(
        employer_id=employer_id, opened_on=today, reasons=list(reasons),
        ratings_count=ratings_count,
    )  # fmt: skip
    audit.record(
        actor=None, action="employer.review_opened", object_type="employer",
        object_id=employer_id, after={"reasons": list(reasons), "ratings": ratings_count},
    )  # fmt: skip
    notify.notify(
        "employer", title=f"{review.employer.name} needs a review",
        link="/employers/reviews", permission="employers.review",
        group_key=f"employer-review:{review.pk}",
    )  # fmt: skip
    return review


@transaction.atomic
def decide_review(*, actor, review, outcome, reason):
    """Close an open review as Monitor or Ignore. A reason is required; a closed review stays."""
    reason = (reason or "").strip()
    if review.status != EmployerReview.OPEN:
        raise RuleViolation("status", "This review is already closed.", "already_closed")
    if outcome not in (EmployerReview.MONITOR, EmployerReview.IGNORE):
        raise RuleViolation("outcome", "Choose Monitor or Ignore.", "invalid_outcome")
    if not reason:
        raise RuleViolation("reason", "Say why.", "reason_required")
    review.status = EmployerReview.CLOSED
    review.outcome, review.reason = outcome, reason
    review.decided_by, review.decided_at = actor, timezone.now()
    review.save(update_fields=["status", "outcome", "reason", "decided_by", "decided_at"])
    audit.record(
        actor=actor, action="employer.review_decided", object_type="employer",
        object_id=review.employer_id, before={"status": "open"},
        after={"status": "closed", "outcome": outcome}, reason=reason,
    )  # fmt: skip
    notify.resolve(f"employer-review:{review.pk}")
    return review


def reviews(*, status=None, employer_id=None):
    qs = EmployerReview.objects.select_related("employer", "decided_by")
    if status:
        qs = qs.filter(status=status)
    if employer_id:
        qs = qs.filter(employer_id=employer_id)
    return qs


def active_employer_ids():
    return list(
        Employer.objects.filter(status=Employer.ACTIVE, archived_at__isnull=True).values_list(
            "pk", flat=True
        )
    )
