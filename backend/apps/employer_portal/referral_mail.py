"""Tell the employer about its referrals: a notice under the bell for the company's portal users,
and an e-mail. Connected to ``referrals.referral_changed`` at start-up, so referrals never needs
to know about the employer portal.

When: a CAP-YEI officer refers a candidate, and whenever CAP-YEI staff later move the referral
(review, interview, selected, placed, not selected, withdrawn) or change the interview details.
Moves the company made itself are not echoed back to it.

Who is told: the company's portal users who may see referrals. A company with nobody signed up
yet is told about new referrals through the first e-mail on its contact list instead, without a
portal link; later moves reach it through its officer. The message names the candidate, the
opportunity and the step, nothing more: no notes, reasons, scores or contact details."""

import logging

from django.conf import settings

from apps.api import access, notify
from apps.api import email as email_service
from apps.employers import services as employers
from apps.participants import services as participants
from apps.referrals import services as referrals

from .models import EmployerMember

log = logging.getLogger(__name__)

VIEW = "employer.view_referrals"


def _people(employer_id):
    """The company's portal users who may see referrals."""
    for m in EmployerMember.objects.select_related("user").filter(employer_id=employer_id):
        u = m.user
        if u.is_active and u.has_usable_password() and access.has_permission(u, VIEW):
            yield u


def _members(employer_id) -> list[str]:
    return [u.email for u in _people(employer_id) if u.email]


def _candidate(facts) -> str:
    p = participants.find_active(facts["participant_id"])
    return participants.display_name(p) if p else "a candidate"


# What a staff move means for the company, in its own words.
STAFF_MOVES = {
    referrals.Referral.UNDER_REVIEW: "under review",
    referrals.Referral.INTERVIEW: "invited to an interview",
    referrals.Referral.SELECTED: "selected",
    referrals.Referral.PLACED: "placed",
    referrals.Referral.REJECTED: "not selected",
    referrals.Referral.NO_RESPONSE: "closed without a response",
    referrals.Referral.WITHDRAWN: "withdrawn by CAP-YEI",
    referrals.INTERVIEW_DETAILS: "interview details updated",
}


def _by_the_company(employer_id, actor_id) -> bool:
    return (
        bool(actor_id)
        and EmployerMember.objects.filter(employer_id=employer_id, user_id=actor_id).exists()
    )


def _facts(referral_id, what, actor_id):
    """The facts for a step the company is told about, or None."""
    if what != "submitted" and what not in STAFF_MOVES:
        return None
    facts = referrals.mail_facts(referral_id, what)
    if facts is None or (what != "submitted" and _by_the_company(facts["employer_id"], actor_id)):
        return None
    return facts


def send_referral_notice(*, referral_id, what, actor_id=None) -> int:
    """The bell item. Returns how many people it went to."""
    facts = _facts(referral_id, what, actor_id)
    if facts is None:
        return 0
    who, title = _candidate(facts), facts["opportunity"]
    if what == "submitted":
        text = f"New candidate: {who} referred to {title}"
    else:
        text = f"{who} for {title}: {STAFF_MOVES[what]}"
    ids = [u.pk for u in _people(facts["employer_id"])]
    if ids:
        notify.notify(
            "employer_referral",
            title=text,
            link=f"/employer/referrals/{facts['referral_id']}",
            user_ids=ids,
            admins=False,
            group_key=f"employer-referral:{facts['referral_id']}",
        )
    return len(ids)


def send_referral_mail(*, referral_id, what, actor_id=None) -> int:
    """Returns how many e-mails went out."""
    facts = _facts(referral_id, what, actor_id)
    if facts is None:
        return 0
    who, title = _candidate(facts), facts["opportunity"]
    site = settings.FRONTEND_URL.rstrip("/")
    members = _members(facts["employer_id"])
    link = f"{site}/employer/referrals/{facts['referral_id']}"
    if what == "submitted":
        subject = f"New candidate referred: {title}"
        opening = f"A CAP-YEI officer referred {who} to your opportunity {title}."
        note = "Please review it and let us know whether you will interview the candidate."
    else:
        subject = f"Referral update: {title}"
        opening = f"CAP-YEI updated the referral of {who} for {title}: {STAFF_MOVES[what]}."
        note = "Open the referral to see where it stands."
    recipients, button = members, "Open the referral"
    if not members:
        if what != "submitted":
            return 0  # no portal users: the officer keeps the company posted
        recipients, button, link = employers.contact_emails(facts["employer_id"])[:1], "", ""
        note = "Your CAP-YEI officer will be in touch with the candidate's CV and next steps."
    for to in recipients:
        email_service.send(
            to=to,
            subject=subject,
            paragraphs=[opening],
            button=button,
            link=link,
            note=note,
            footer=f"{email_service.BRAND}. You received this because {facts['employer']} "
            "works with CAP-YEI.",
        )
    return len(recipients)


def on_referral_changed(sender, *, referral_id, what, actor_id=None, **kwargs):
    # Each on its own, so a mail outage never stops the bell item (or undoes the referral).
    try:
        send_referral_notice(referral_id=referral_id, what=what, actor_id=actor_id)
    except Exception:
        log.exception("referral notice to the employer failed")
    try:
        send_referral_mail(referral_id=referral_id, what=what, actor_id=actor_id)
    except Exception:
        log.exception("referral e-mail to the employer failed")


def connect():
    referrals.referral_changed.connect(
        on_referral_changed, dispatch_uid="employer_portal.referral_mail"
    )
