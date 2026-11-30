"""Trainer competency assessments (D-074, D-075). Only Administrators and Placement officers
record them. A submitted assessment is never edited: a correction replaces it and keeps it. The
result is shown beside a match as information only; it carries no weight until CAP-YEI approves
one (D-076), and it can never make a youth fail a requirement."""

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit

from . import instrument
from .models import Assessment, AssessmentScore


class AssessmentError(ValueError):
    def __init__(self, field, message, code):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def _clean(scores) -> dict:
    if not isinstance(scores, dict):
        raise AssessmentError("scores", "Send the scores as a list of criterion and value.", "bad")
    out = {}
    for code, value in scores.items():
        if code not in instrument.CRITERIA:
            raise AssessmentError("scores", f"Unknown criterion {code}.", "unknown_criterion")
        if value in (None, ""):
            continue
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
            raise AssessmentError(code, "Score from 1 to 5, or leave it blank.", "out_of_range")
        out[code] = value
    return out


def _values(a: Assessment) -> dict:
    return {s.criterion: s.value for s in a.scores.all()}


def _row(a: Assessment, staff: bool = True) -> dict:
    values = _values(a)
    return {
        "id": str(a.pk),
        "status": a.status,
        "round": a.round or None,
        "assessed_on": a.assessed_on.isoformat(),
        "assessor": (a.assessor.get_full_name() or a.assessor.get_username()) if a.assessor else "",
        "comment": a.comment if staff else "",
        "reason": a.reason,
        "supersedes": str(a.supersedes_id) if a.supersedes_id else None,
        "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        "scores": values,
        "result": instrument.score(values),
    }


def read(participant_id) -> dict:
    """The history, newest first, with the draft (if any) on its own."""
    rows = list(
        Assessment.objects.filter(participant_id=participant_id)
        .select_related("assessor")
        .prefetch_related("scores")
    )
    rows.sort(key=lambda a: a.submitted_at or a.created_at, reverse=True)
    items = [_row(a) for a in rows]
    return {
        "instrument": instrument.describe(),
        "scale": list(instrument.SCALE),
        "draft": next((i for i in items if i["status"] == Assessment.DRAFT), None),
        "history": [i for i in items if i["status"] != Assessment.DRAFT],
    }


def save_draft(*, actor, participant_id, scores, assessed_on=None, comment="") -> dict:
    values = _clean(scores)
    when = assessed_on or date.today()
    if isinstance(when, str):
        try:
            when = date.fromisoformat(when)
        except ValueError:
            raise AssessmentError("assessed_on", "Use a valid date.", "bad_date") from None
    if when > date.today():
        raise AssessmentError("assessed_on", "The date cannot be in the future.", "future_date")
    with transaction.atomic():
        a = Assessment.objects.filter(participant_id=participant_id, status="draft").first()
        if a is None:
            a = Assessment.objects.create(
                participant_id=participant_id, template=instrument.TEMPLATE, assessed_on=when,
                assessor=actor, comment=str(comment or "")[:2000],
            )  # fmt: skip
        else:
            a.assessed_on, a.comment = when, str(comment or "")[:2000]
            a.assessor = actor
            a.save(update_fields=["assessed_on", "comment", "assessor"])
        a.scores.all().delete()
        AssessmentScore.objects.bulk_create(
            [AssessmentScore(assessment=a, criterion=k, value=v) for k, v in values.items()]
        )
    return _row(a)


def discard_draft(*, actor, participant_id) -> None:
    Assessment.objects.filter(participant_id=participant_id, status="draft").delete()


def submit(*, actor, participant_id) -> dict:
    with transaction.atomic():
        a = (
            Assessment.objects.select_for_update()
            .filter(participant_id=participant_id, status="draft")
            .first()
        )
        if a is None:
            raise AssessmentError("draft", "There is no draft to submit.", "no_draft")
        if not a.scores.exists():
            raise AssessmentError("scores", "Score at least one criterion.", "empty")
        a.round = (
            Assessment.objects.filter(participant_id=participant_id).exclude(status="draft")
            .filter(supersedes__isnull=True).count() + 1
        )  # fmt: skip
        a.status, a.submitted_at = Assessment.SUBMITTED, timezone.now()
        a.save(update_fields=["round", "status", "submitted_at"])
    audit.record(
        actor=actor, action="assessment.submitted", object_type="participant",
        object_id=participant_id, after={"round": a.round, "total": _row(a)["result"]["total"]},
    )  # fmt: skip
    return _row(a)


def correct(*, actor, assessment_id, scores, reason, assessed_on=None, comment="") -> dict:
    """Replace a submitted assessment. The old one is kept, marked superseded."""
    reason = (reason or "").strip()[:300]
    if not reason:
        raise AssessmentError("reason", "Say why you are correcting this.", "reason_required")
    values = _clean(scores)
    if not values:
        raise AssessmentError("scores", "Score at least one criterion.", "empty")
    with transaction.atomic():
        old = (
            Assessment.objects.select_for_update()
            .filter(pk=assessment_id, status=Assessment.SUBMITTED)
            .first()
        )
        if old is None:
            raise AssessmentError(
                "assessment",
                "Only the current submitted assessment can be corrected.",
                "not_current",
            )
        before = _row(old)
        new = Assessment.objects.create(
            participant_id=old.participant_id, template=old.template, round=old.round,
            status=Assessment.SUBMITTED, assessed_on=assessed_on or old.assessed_on,
            assessor=actor, comment=str(comment or old.comment)[:2000], supersedes=old,
            reason=reason, submitted_at=timezone.now(),
        )  # fmt: skip
        old.status = Assessment.SUPERSEDED
        old.save(update_fields=["status"])
        AssessmentScore.objects.bulk_create(
            [AssessmentScore(assessment=new, criterion=k, value=v) for k, v in values.items()]
        )
    audit.record(
        actor=actor, action="assessment.corrected", object_type="participant",
        object_id=old.participant_id, before={"scores": before["scores"]},
        after={"scores": values}, reason=reason,
    )  # fmt: skip
    return _row(new)


def latest(participant_ids) -> dict:
    """``{str(participant_id): {total, answered, of, assessed_on}}`` from the current submitted
    assessment. Drafts and superseded ones are ignored. A youth with none is simply absent."""
    out = {}
    rows = (
        Assessment.objects.filter(participant_id__in=list(participant_ids), status="submitted")
        .prefetch_related("scores")
        .order_by("assessed_on", "created_at")
    )
    for a in rows:
        r = instrument.score(_values(a))
        out[str(a.participant_id)] = {
            "total": r["total"], "answered": r["answered"], "of": r["of"],
            "assessed_on": a.assessed_on.isoformat(),
        }  # fmt: skip
    return out
