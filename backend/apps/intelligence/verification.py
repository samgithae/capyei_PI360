"""Verified contact (item 5, NEW-048). During the pilot nothing is required. When an administrator
switches ``verification.email_required`` on, a youth whose e-mail is not verified is flagged for
review and left out of suggestions. Phone is added when an SMS channel exists (D-016).

An e-mail counts as verified when any of these is true: the youth confirmed it when signing up,
the youth activated a portal account from an invitation sent to it, or an officer recorded that
they checked it (with a note)."""

from django.apps import apps as django_apps
from django.utils import timezone

from apps.audit import services as audit

from .models import ContactVerification


class VerificationError(ValueError):
    def __init__(self, field, message, code):
        super().__init__(message)
        self.field, self.message, self.code = field, message, code


def required() -> bool:
    from .services import setting

    return setting("verification.email_required") > 0


def email_verified(ids) -> dict:
    """``{participant_id: {verified, via}}`` where ``via`` is signup, portal, officer or ''."""
    ids = list(ids)
    out = {pid: {"verified": False, "via": ""} for pid in ids}
    for pid in ContactVerification.objects.filter(
        participant_id__in=ids, kind=ContactVerification.EMAIL
    ).values_list("participant_id", flat=True):
        out[pid] = {"verified": True, "via": "officer"}
    account = django_apps.get_model("portal", "YouthAccount")
    for pid in account.objects.filter(participant_id__in=ids).values_list(
        "participant_id", flat=True
    ):
        if not out[pid]["verified"]:
            out[pid] = {"verified": True, "via": "portal"}
    request = django_apps.get_model("portal", "RegistrationRequest")
    for pid in request.objects.filter(
        participant_id__in=ids, email_verified_at__isnull=False
    ).values_list("participant_id", flat=True):
        if not out[pid]["verified"]:
            out[pid] = {"verified": True, "via": "signup"}
    return out


def unverified_ids(ids) -> set:
    return {pid for pid, v in email_verified(ids).items() if not v["verified"]}


def blocked_ids(ids) -> set:
    """The youth to leave out of suggestions: nobody until verification is required."""
    return unverified_ids(ids) if required() else set()


def read(participant_id) -> dict:
    v = email_verified([participant_id])[participant_id]
    row = ContactVerification.objects.filter(participant_id=participant_id).first()
    return {
        **v,
        "required": required(),
        "note": row.note if row else "",
        "verified_at": row.verified_at if row else None,
    }


def record(*, actor, participant_id, note: str) -> dict:
    note = (note or "").strip()[:300]
    if not note:
        raise VerificationError("note", "Say how you checked it.", "note_required")
    ContactVerification.objects.update_or_create(
        participant_id=participant_id,
        kind=ContactVerification.EMAIL,
        defaults={"verified_at": timezone.now(), "verified_by": actor, "note": note},
    )
    audit.record(
        actor=actor, action="contact.verified_by_officer", object_type="participant",
        object_id=participant_id, before=None, after={"kind": "email"}, reason=note,
    )  # fmt: skip
    return read(participant_id)


def flag_unverified(*, actor, ids) -> int:
    """Put every unverified youth among ``ids`` on the review list. Does nothing unless
    verification is required. Returns how many were flagged."""
    if not required():
        return 0
    from apps.participants import services as participants

    count = 0
    for pid in unverified_ids(ids):
        p = participants.find_active(pid)
        if p is not None:
            participants.flag_for_review(
                p=p, reason="unverified_contact", actor=actor, note="E-mail not verified"
            )
            count += 1
    return count
