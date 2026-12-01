"""Staff notifications (plan: docs/capyei-notifications-plan.md). Other modules call
``apps.api.notify.notify``; this module turns that into one row per recipient."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.api import access
from apps.api import email as email_service

from .models import Notification, Preference

KEEP_DAYS = 30
LATEST = 20


def handle(kind, *, title, link, permission="", project_ids=(), group_key="", urgent=False,
           user_ids=(), admins=True):  # fmt: skip
    people = {}
    if user_ids:
        for user in get_user_model().objects.filter(pk__in=user_ids, is_active=True):
            people[user.pk] = user
    elif permission:
        for project_id in project_ids or (None,):
            for user in access.holders(permission, project_id):
                people[user.pk] = user
    if admins:  # the Administrators see everything staff see
        for user in access.holders("identity.manage_users"):
            people.setdefault(user.pk, user)
    for user in people.values():
        _add(user, kind, title, link, group_key, urgent)


def handle_direct(user, kind, title, link, group_key="", urgent=False):
    """One notice to one person (the daily summary, or an assignee)."""
    _add(user, kind, title, link, group_key, urgent)


GROUPS = {  # what the person sees on the preferences page
    "youth": "Youth records: sign-ups, changes, feedback, duplicates and data fixes",
    "referrals": "Referrals moved by employers",
    "employers": "Employers: opportunities, new users, reviews",
    "imports": "Imports waiting or finished",
    "admin": "Accounts, roles, rules and retention",
}
_KIND_GROUP = {
    "referral": "referrals", "employer_referral": "referrals", "employer": "employers",
    "import": "imports", "admin": "admin", "rules": "admin",
}  # fmt: skip


def group_of(kind: str) -> str:
    """Which switch a kind belongs to. ``""`` means it cannot be switched off."""
    if kind in ("security", "digest"):
        return ""
    return _KIND_GROUP.get(kind, "youth")


def _muted(user, kind, urgent) -> bool:
    group = group_of(kind)
    if urgent or not group:
        return False
    pref = Preference.objects.filter(user=user).first()
    return bool(pref and group in pref.muted_groups)


def preferences(user) -> dict:
    pref = Preference.objects.filter(user=user).first()
    return {
        "groups": [
            {"code": c, "label": label, "on": not (pref and c in pref.muted_groups)}
            for c, label in GROUPS.items()
        ],
        "digest_email": pref.digest_email if pref else True,
    }


def set_preferences(user, *, muted_groups=None, digest_email=None) -> dict:
    pref, _ = Preference.objects.get_or_create(user=user)
    if muted_groups is not None:
        pref.muted_groups = [g for g in muted_groups if g in GROUPS]
    if digest_email is not None:
        pref.digest_email = bool(digest_email)
    pref.save()
    return preferences(user)


def wants_digest_email(user) -> bool:
    pref = Preference.objects.filter(user=user).first()
    return pref.digest_email if pref else True


def _add(user, kind, title, link, group_key, urgent):
    if _muted(user, kind, urgent):
        return
    if group_key:
        open_row = Notification.objects.filter(
            recipient=user, group_key=group_key, read_at__isnull=True
        ).first()
        if open_row:  # the same thing again: one item, moved to the top
            Notification.objects.filter(pk=open_row.pk).update(
                title=title, link=link, created_at=timezone.now()
            )
            return
    Notification.objects.create(
        recipient=user, kind=kind, title=title[:200], link=link, group_key=group_key, urgent=urgent
    )
    if urgent and user.email:
        _urgent_email(user, title, link)


def _urgent_email(user, title, link):
    """Urgent items (an audit failure, for example) also go to the login e-mail. The text is the
    same title the bell shows: no more than a name and what happened."""
    try:
        email_service.send(
            to=user.email,
            subject="Urgent: " + title[:80],
            greeting=f"Hello {user.get_username()},",
            paragraphs=[title],
            button="Open PI 360",
            link=settings.FRONTEND_URL.rstrip("/") + link,
        )
    except Exception:  # a mail outage must not undo the notice
        import logging

        logging.getLogger(__name__).exception("urgent notification e-mail failed")


def _row(n) -> dict:
    return {
        "id": n.pk, "kind": n.kind, "title": n.title, "link": n.link, "urgent": n.urgent,
        "created_at": n.created_at, "read": n.read_at is not None,
    }  # fmt: skip


def summary(user) -> dict:
    mine = Notification.objects.filter(recipient=user)
    return {
        "unread": mine.filter(read_at__isnull=True).count(),
        "items": [_row(n) for n in mine[:LATEST]],
    }


def mark_read(user, ids=None) -> int:
    qs = Notification.objects.filter(recipient=user, read_at__isnull=True)
    if ids is not None:
        qs = qs.filter(pk__in=ids)
    return qs.update(read_at=timezone.now())


def resolve(group_key: str) -> int:
    """The work behind a notification is done: mark it read for everyone."""
    return Notification.objects.filter(group_key=group_key, read_at__isnull=True).update(
        read_at=timezone.now()
    )


def purge(now=None) -> int:
    cutoff = (now or timezone.now()) - timedelta(days=KEEP_DAYS)
    return Notification.objects.filter(created_at__lt=cutoff).delete()[0]
