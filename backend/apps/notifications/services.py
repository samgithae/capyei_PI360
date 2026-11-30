"""Staff notifications (plan: docs/capyei-notifications-plan.md). Other modules call
``apps.api.notify.notify``; this module turns that into one row per recipient."""

from datetime import timedelta

from django.utils import timezone

from apps.api import access

from .models import Notification

KEEP_DAYS = 30
LATEST = 20


def handle(kind, *, title, link, permission, project_ids=(), group_key="", urgent=False):
    people = {}
    for project_id in project_ids or (None,):
        for user in access.holders(permission, project_id):
            people[user.pk] = user
    for user in access.holders("identity.manage_users"):  # the Administrators see everything
        people.setdefault(user.pk, user)
    for user in people.values():
        _add(user, kind, title, link, group_key, urgent)


def _add(user, kind, title, link, group_key, urgent):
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
