"""Mandatory e-mail verification after the pilot (item 5). Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

from apps.audit.models import AuditEvent
from apps.intelligence import services as intelligence
from apps.intelligence import verification
from apps.intelligence.models import RuleSetting

from .test_casework import JSON, client_for, enrollment, officer, youth  # noqa: F401
from .test_participants import world  # noqa: F401


def url(youth):
    return f"/api/v1/participants/{youth.pk}/contact-verification"


def turn_on():
    RuleSetting.objects.update_or_create(key="verification.email_required", defaults={"value": 1})


def test_nothing_is_blocked_during_the_pilot(youth):
    assert verification.required() is False
    assert verification.blocked_ids([youth.pk]) == set()
    assert intelligence.unverified_email([youth.pk]) == set()


def test_once_required_an_officer_note_verifies(officer, youth, enrollment):
    turn_on()
    staff = client_for(officer)
    assert staff.get(url(youth)).json()["verified"] is False
    assert verification.blocked_ids([youth.pk]) == {youth.pk}
    assert staff.put(url(youth), {"note": " "}, content_type=JSON).status_code == 409
    r = staff.put(url(youth), {"note": "Rang them, confirmed"}, content_type=JSON)
    assert r.status_code == 200 and r.json()["via"] == "officer"
    assert verification.blocked_ids([youth.pk]) == set()
    assert AuditEvent.objects.filter(action="contact.verified_by_officer").exists()


def test_flagging_puts_unverified_youth_on_the_review_list(officer, youth, enrollment):
    from apps.participants import services as participants

    staff = client_for(officer)
    assert verification.flag_unverified(actor=officer, ids=[youth.pk]) == 0  # not required yet
    turn_on()
    assert verification.flag_unverified(actor=officer, ids=[youth.pk]) == 1
    p = participants.find_active(youth.pk)
    assert p.review_state == "needs_review" and p.review_reason == "unverified_contact"
    assert staff.get(url(youth)).status_code == 200
