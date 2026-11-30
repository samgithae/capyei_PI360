"""The 06:00 digest (Mon to Fri, Africa/Nairobi): one e-mail to each staff member who has open
work, counts only, plus one "Daily summary" item in the bell. Idempotent per user per day."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model

from apps.api import access, digest
from apps.api import email as email_service

from .models import DigestRun
from .services import handle_direct, wants_digest_email

TZ = ZoneInfo("Africa/Nairobi")


def today_local(now: datetime | None = None) -> date:
    return (now or datetime.now(TZ)).astimezone(TZ).date()


def is_weekday(day: date) -> bool:
    return day.weekday() < 5


def _staff():
    for user in get_user_model().objects.filter(is_active=True).exclude(email=""):
        if "youth.self_service" in access.permissions_of(user):
            continue
        yield user


def send_all(*, day: date | None = None, force: bool = False) -> dict:
    """Send today's digest. On Saturday and Sunday nothing is sent unless ``force``."""
    day = day or today_local()
    if not force and not is_weekday(day):
        return {"skipped": "weekend", "sent": 0, "users": 0}
    sent = users = 0
    for user in _staff():
        users += 1
        if DigestRun.objects.filter(user=user, run_date=day).exists():
            continue
        lines = digest.lines_for(user)
        if not lines:
            continue
        run = DigestRun.objects.create(user=user, run_date=day, lines=lines)
        handle_direct(user, "digest", "Daily summary: " + ", ".join(lines), "/", group_key="digest")
        if not wants_digest_email(user):  # in-app summary only
            continue
        email_service.send(
            to=user.email,
            subject="Your CAP-YEI PI 360 summary for today",
            greeting=f"Hello {user.get_username()},",
            paragraphs=["Today the following need attention:", *[f"- {x}" for x in lines]],
            button="Open PI 360",
            link=settings.FRONTEND_URL.rstrip("/") + "/notifications",
            footer="CAP-YEI Placement Intelligence 360. This summary lists counts only, "
            "sent on weekdays at 06:00.",
        )
        run.emailed = True
        run.save(update_fields=["emailed"])
        sent += 1
    return {"skipped": "", "sent": sent, "users": users}
