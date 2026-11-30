"""Open for opportunities (D-073, revised). Open by default, but a youth who is placed in a job
starts off closed and turns it on themselves when they want new opportunities. The youth or an
officer may change it, the latest change wins and is audited. Matching leaves closed youth out of suggestions. Existing referrals are never
withdrawn: closing only warns."""

from datetime import timedelta

from django.utils import timezone

from apps.audit import services as audit

from .models import Availability


class AvailabilityError(ValueError):
    def __init__(self, field, message, code):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def effective(ids, stale_days: int | None = None) -> dict:
    """``{participant_id: {open, source, reason, set_at, stale}}``. ``source`` is
    ``youth``, ``officer``, ``placement`` or ``default``."""
    ids = list(ids)
    rows = {a.participant_id: a for a in Availability.objects.filter(participant_id__in=ids)}
    cutoff = timezone.now() - timedelta(days=stale_days) if stale_days else None
    out = {}
    for pid in ids:
        a = rows.get(pid)
        if a is None:
            out[pid] = {
                "open": True, "source": "default", "reason": "", "set_at": None,
                "stale": False,
            }  # fmt: skip
        else:
            out[pid] = {
                "open": a.open, "source": a.set_by, "reason": a.reason, "set_at": a.set_at,
                "stale": bool(cutoff and a.open and a.set_at < cutoff),
            }  # fmt: skip
    return out


def closed_ids(ids) -> set:
    return {pid for pid, v in effective(ids).items() if not v["open"]}


def open_count(ids) -> int:
    return sum(1 for v in effective(ids).values() if v["open"])


def stale_count(ids, stale_days: int) -> int:
    return sum(1 for v in effective(ids, stale_days).values() if v["stale"])


def _open_referrals(participant_id) -> int:
    from apps.referrals import services as referrals

    return len(referrals.active_opportunities(participant_id))


def read(participant_id, stale_days: int | None = None) -> dict:
    v = effective([participant_id], stale_days)[participant_id]
    return {**v, "open_referrals": _open_referrals(participant_id)}


def change(*, actor, participant_id, open: bool, reason: str = "", by: str) -> dict:
    """Record a choice. An officer must say why. Closing never touches existing referrals; the
    reply says how many are still open so the officer can look at them."""
    reason = (reason or "").strip()[:300]
    if by == Availability.OFFICER and not reason:
        raise AvailabilityError("reason", "Say why you are changing this.", "reason_required")
    before = effective([participant_id])[participant_id]
    Availability.objects.update_or_create(
        participant_id=participant_id,
        defaults={
            "open": open, "set_by": by, "set_by_user": actor if by == "officer" else None,
            "reason": reason, "set_at": timezone.now(),
        },
    )  # fmt: skip
    audit.record(
        actor=actor,
        action="availability.changed",
        object_type="participant",
        object_id=participant_id,
        before={"open": before["open"], "source": before["source"]},
        after={"open": open, "source": by},
        reason=reason,
    )
    return read(participant_id)


PLACED_REASON = "Placed in a job. The youth turns this on when they want new opportunities."


def close_for_placement(*, actor, participant_id) -> None:
    """Placement closes it. Already closed: leave the existing choice and its reason alone."""
    if not effective([participant_id])[participant_id]["open"]:
        return
    before = effective([participant_id])[participant_id]
    Availability.objects.update_or_create(
        participant_id=participant_id,
        defaults={
            "open": False, "set_by": Availability.PLACEMENT, "set_by_user": None,
            "reason": PLACED_REASON, "set_at": timezone.now(),
        },
    )  # fmt: skip
    audit.record(
        actor=actor,
        action="availability.changed",
        object_type="participant",
        object_id=participant_id,
        before={"open": before["open"], "source": before["source"]},
        after={"open": False, "source": Availability.PLACEMENT},
        reason=PLACED_REASON,
    )
