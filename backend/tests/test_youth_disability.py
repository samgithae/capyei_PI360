"""NEW-040: a youth can see and update their own disability answer from the portal, behind the
same flag as the staff route, and every read and change is logged without the answer.
Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

import pytest
from django.core.cache import cache

from apps.audit.models import AuditEvent
from apps.configuration.models import FeatureFlag
from apps.participants.models import Participant

from .test_casework import JSON, client_for, enrollment, officer, youth  # noqa: F401
from .test_participants import world  # noqa: F401
from .test_youth_placements import me  # noqa: F401
from .test_youth_portal import _fresh_throttle, steward  # noqa: F401

U = "/api/v1/youth/disability"
NOTE = "Needs step-free access"


@pytest.fixture(autouse=True)
def _fresh_cache():
    cache.clear()


@pytest.fixture
def flag_on(db):
    FeatureFlag.objects.update_or_create(key="participants.disability", defaults={"enabled": True})


def test_not_found_while_the_flag_is_off(me):
    assert me.get(U).status_code == 404
    assert me.put(U, {"disability": "yes"}, content_type=JSON).status_code == 404


def test_a_new_youth_is_not_recorded(me, flag_on):
    assert me.get(U).json()["disability"] == "not_recorded"


def test_youth_gives_and_changes_their_own_answer(me, youth, flag_on):
    r = me.put(U, {"disability": "yes", "description": NOTE}, content_type=JSON)
    assert r.status_code == 200, r.content
    assert r.json()["disability"] == "yes" and r.json()["source"] == "self"
    youth.refresh_from_db()
    assert youth.disability == Participant.DISABILITY_YES and youth.disability_description == NOTE
    me.put(U, {"disability": "no", "description": NOTE}, content_type=JSON)
    youth.refresh_from_db()
    assert youth.disability == "no" and youth.disability_description == ""


def test_junk_and_prefer_not_to_say_are_refused(me, flag_on):
    assert me.put(U, {"disability": "prefer_not"}, content_type=JSON).status_code == 400
    long = {"disability": "yes", "description": "x" * 301}
    assert me.put(U, long, content_type=JSON).status_code == 400


def test_reads_and_changes_are_logged_without_the_answer(me, flag_on):
    me.put(U, {"disability": "yes", "description": NOTE}, content_type=JSON)
    me.get(U)
    assert AuditEvent.objects.filter(action="participant.disability_changed").count() == 1
    assert AuditEvent.objects.filter(action="participant.disability_viewed").count() == 1
    for ev in AuditEvent.objects.filter(action__startswith="participant.disability"):
        assert NOTE not in str(ev.before) + str(ev.after) + ev.reason


def test_no_other_portal_reply_carries_it(me, flag_on):
    me.put(U, {"disability": "yes", "description": NOTE}, content_type=JSON)
    for path in ("/api/v1/youth/me", "/api/v1/youth/placement", "/api/v1/youth/cv"):
        assert NOTE not in me.get(path).content.decode()


def test_staff_cannot_use_the_portal_route(officer, flag_on):
    assert client_for(officer).get(U).status_code in (403, 404)
