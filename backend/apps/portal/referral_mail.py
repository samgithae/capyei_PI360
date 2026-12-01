"""E-mail the youth when one of their referrals moves on (referred, interview, selected, placed,
not selected, withdrawn) or their interview details are set. Connected to
``referrals.referral_changed`` at start-up, so referrals never needs to know about the portal.

The message holds the same plain sentence the youth sees under the bell, plus the interview
details meant for them. Never staff notes, reasons or scores."""

import logging
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from apps.api import email as email_service
from apps.participants import services as participants
from apps.referrals import services as referrals

from .models import YouthAccount

log = logging.getLogger(__name__)

SUBJECTS = {
    "submitted": "You were referred to an opportunity",
    "under_review": "Your referral is being reviewed",
    "interview": "You are invited to an interview",
    "selected": "Good news: you were selected",
    "placed": "Congratulations: you were placed",
    "rejected": "An update on your referral",
    "no_response": "An update on your referral",
    "withdrawn": "Your referral was withdrawn",
    referrals.INTERVIEW_DETAILS: "Your interview details",
}


def _recipient(participant_id):
    """The youth's sign-in e-mail when they have an account they can use, else the first e-mail
    on their record. ``(address, has_account, first_name)``."""
    p = participants.find_active(participant_id)
    if p is None:
        return "", False, ""
    first = (str(p).split() or [""])[0]
    acct = YouthAccount.objects.select_related("user").filter(participant_id=participant_id).first()
    if acct and acct.user.is_active and acct.user.has_usable_password() and acct.user.email:
        return acct.user.email, True, first
    emails = participants.email_addresses(p)
    return (emails[0] if emails else ""), False, first


def _interview_lines(interview) -> list[str]:
    if not interview:
        return []
    at = timezone.localtime(datetime.fromisoformat(interview["at"]))
    lines = [f"When: {at:%A %d %B %Y, %H:%M}"]
    if interview.get("place"):
        lines.append(f"Where: {interview['place']}")
    if interview.get("note"):
        lines.append(f"Note: {interview['note']}")
    return lines


def send_referral_mail(*, referral_id, what) -> bool:
    facts = referrals.mail_facts(referral_id, what)
    if facts is None or what not in SUBJECTS:
        return False
    to, has_account, first = _recipient(facts["participant_id"])
    if not to:
        return False
    site = settings.FRONTEND_URL.rstrip("/")
    paragraphs = [facts["learner_text"], *_interview_lines(facts["interview"])]
    if has_account:
        button, link = "See the details", f"{site}/me/opportunities/{facts['referral_id']}"
        note = "You can also follow every step under the bell when you sign in."
    else:
        button, link = "", ""
        note = "Ask your officer for an invitation to follow your referrals online."
    email_service.send(
        to=to,
        subject=SUBJECTS[what],
        greeting=f"Hello {first}," if first else "Hello,",
        paragraphs=paragraphs,
        button=button,
        link=link,
        note=note,
        footer=f"{email_service.BRAND}. You received this because your officer referred you "
        "to an opportunity.",
    )
    return True


def on_referral_changed(sender, *, referral_id, what, **kwargs):
    try:
        send_referral_mail(referral_id=referral_id, what=what)
    except Exception:  # a mail outage must never undo or block the referral
        log.exception("referral e-mail to the youth failed")


def connect():
    referrals.referral_changed.connect(on_referral_changed, dispatch_uid="portal.referral_mail")
