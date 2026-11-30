"""Staff notifications (bell): who is told, scope, de-duplication, read, 30-day purge."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.utils import timezone

from apps.api import notify
from apps.identity import services as identity
from apps.notifications import services
from apps.notifications.models import Notification
from apps.participants import review_flag
from apps.participants.models import Participant

from .test_casework import JSON, client_for, enrollment, officer, youth  # noqa: F401
from .test_participants import world  # noqa: F401

N = "/api/v1/notifications"


def _staff(make_user, name, project_id=None, role="Placement officer"):
    u = make_user(name, role)
    identity.set_scopes(
        actor=None, user=u, scopes=[("project", str(project_id))] if project_id else []
    )
    return u


def test_flag_tells_officers_of_that_project_only(make_user, world, youth, enrollment):
    project_id = youth.enrollments.first().project_id
    mine = _staff(make_user, "mine", project_id)
    other = _staff(make_user, "other", 999999)
    review_flag.flag(p=youth, reason=review_flag.JOB_CHANGE)
    assert Notification.objects.filter(recipient=mine).count() == 1
    assert not Notification.objects.filter(recipient=other).exists()
    row = Notification.objects.get(recipient=mine)
    assert row.link == f"/youth/{youth.pk}"
    assert "changed jobs" in row.title


def test_repeat_is_one_unread_item_and_review_clears_it(make_user, world, youth, enrollment):
    project_id = youth.enrollments.first().project_id
    mine = _staff(make_user, "mine2", project_id)
    review_flag.flag(p=youth, reason=review_flag.SELF_EDIT)
    review_flag.flag(p=youth, reason=review_flag.SELF_EDIT)
    assert services.summary(mine)["unread"] == 1
    review_flag.mark_reviewed(actor=mine, participants=[Participant.objects.get(pk=youth.pk)])
    assert services.summary(mine)["unread"] == 0


def test_officer_flag_is_not_announced(make_user, world, youth, enrollment):
    project_id = youth.enrollments.first().project_id
    _staff(make_user, "mine3", project_id)
    review_flag.flag(p=youth, reason=review_flag.OFFICER)
    assert not Notification.objects.exists()


def test_api_returns_only_own_and_marks_read(make_user, world):
    a, b = (
        _staff(make_user, "a1", role="Data steward"),
        _staff(make_user, "b1", role="Data steward"),
    )
    notify.notify("registration", title="X signed up", link="/registrations",
                  permission="participants.invite", group_key="registration:1")  # fmt: skip
    ca, cb = client_for(a), client_for(b)
    assert ca.get(N).json()["unread"] == 1
    ids = [i["id"] for i in ca.get(N).json()["items"]]
    assert cb.post(N + "/read", {"ids": ids}, content_type=JSON).status_code == 200
    assert ca.get(N).json()["unread"] == 1  # b cannot mark a's items
    ca.post(N + "/read", {}, content_type=JSON)
    assert ca.get(N).json()["unread"] == 0


def test_purge_after_30_days(make_user, world):
    u = _staff(make_user, "p1")
    old = Notification.objects.create(recipient=u, kind="k", title="t", link="/")
    Notification.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
    Notification.objects.create(recipient=u, kind="k", title="new", link="/")
    assert services.purge() == 1
    assert Notification.objects.count() == 1


def test_no_handler_is_a_no_op(monkeypatch):
    monkeypatch.setattr(notify, "_handler", None)
    notify.notify("k", title="t", link="/", permission="x")
