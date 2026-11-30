"""NEW-052/053: a youth sees their own placement history, gives portal exit feedback once,
and tells us about a job change. Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

import pytest
from django.contrib.auth.models import User

from apps.api import tunables
from apps.intelligence.models import RuleSetting
from apps.participants.models import Participant, ParticipantContact, ReviewEvent
from apps.placements.models import ExitFeedback, Placement
from apps.portal import services

from .test_casework import JSON, PL, client_for, enrollment, officer, place, youth  # noqa: F401
from .test_participants import world  # noqa: F401
from .test_youth_portal import EMAIL, _fresh_throttle, activate, api, steward  # noqa: F401

P = "/api/v1/youth/placement"
COMMENT = "The pay came late twice"


@pytest.fixture
def me(officer, youth, enrollment, steward):  # noqa: F811
    ParticipantContact.objects.create(participant=youth, kind="email", value=EMAIL, is_primary=True)
    activate(youth, steward)
    c = api(User.objects.get(username=EMAIL))
    c.post("/api/v1/youth/consent", {"version": services.CONSENT_VERSION}, content_type=JSON)
    return c


def ended(staff, youth, **kw):
    pid = place(staff, youth, **kw).json()["id"]
    staff.post(f"{PL}/{pid}/end", {"end_date": "2026-06-01"}, content_type=JSON)
    return pid


def test_history_lists_running_first_with_feedback_state(me, officer, youth):
    staff = client_for(officer)
    old = ended(staff, youth)
    place(staff, youth, start_date="2026-07-01", employer_name_source="Beta Ltd")
    rows = me.get(P).json()["placements"]
    assert [r["running"] for r in rows] == [True, False]
    assert rows[0]["can_give_feedback"] is False
    assert rows[1]["id"] == old and rows[1]["can_give_feedback"] is True
    assert rows[1]["exit_feedback"] is None


def test_exit_feedback_once_for_an_ended_placement(me, officer, youth):
    staff = client_for(officer)
    pid = ended(staff, youth)
    from apps.employers.models import Employer
    from apps.placements.models import Placement

    Placement.objects.filter(pk=pid).update(employer=Employer.objects.create(name="Acme Ltd"))
    r = me.post(f"{P}/{pid}/exit-feedback", {"rating": 2, "comment": COMMENT}, content_type=JSON)
    assert r.status_code == 201, r.content
    row = r.json()["placements"][0]
    assert row["exit_feedback"]["rating"] == 2 and row["can_give_feedback"] is False
    fb = ExitFeedback.objects.get()
    assert fb.assisted is False and fb.confidential is True
    from apps.employers.models import EmployerFeedback

    shared = EmployerFeedback.objects.get(placement_id=fb.placement_id)  # counts for the employer
    assert (shared.party, shared.source, shared.rating, shared.note) == (
        "youth",
        "exit_form",
        2,
        "",
    )
    again = me.post(f"{P}/{pid}/exit-feedback", {"rating": 5}, content_type=JSON)
    assert again.status_code == 400
    assert ExitFeedback.objects.count() == 1


def test_a_youth_can_rate_the_job_they_left_before_staff_end_it(me, officer, youth):
    staff = client_for(officer)
    running = place(staff, youth).json()["id"]
    row = me.get(f"{P}").json()["placements"][0]
    assert row["can_rate_leaving"] and not row["can_give_feedback"]
    assert (
        me.post(f"{P}/{running}/exit-feedback", {"rating": 6}, content_type=JSON).status_code == 400
    )
    assert (
        me.post(f"{P}/{running}/exit-feedback", {"rating": 3}, content_type=JSON).status_code == 201
    )
    assert not me.get(f"{P}").json()["placements"][0]["can_rate_leaving"]
    assert (
        me.post(f"{P}/{running}/exit-feedback", {"rating": 5}, content_type=JSON).status_code == 400
    )


def test_the_admin_default_decides_whether_the_comment_is_confidential(me, officer, youth):
    RuleSetting.objects.update_or_create(key="exit.confidential_default", defaults={"value": 0})
    pid = ended(client_for(officer), youth)
    me.post(f"{P}/{pid}/exit-feedback", {"rating": 4, "comment": COMMENT}, content_type=JSON)
    assert ExitFeedback.objects.get().confidential is False


def test_another_youths_placement_is_not_found(me, officer, world):
    from .test_participants import enrol

    other = Participant.objects.create(full_name_source="Test Youth C", assigned_officer=officer)
    enrol(world, other)
    theirs = ended(client_for(officer), other)
    r = me.post(f"{P}/{theirs}/exit-feedback", {"rating": 3}, content_type=JSON)
    assert r.status_code == 404
    assert me.get(P).json()["placements"] == []
    assert not ExitFeedback.objects.exists()


def test_consent_is_required(officer, youth, enrollment, steward):
    ParticipantContact.objects.create(participant=youth, kind="email", value=EMAIL, is_primary=True)
    activate(youth, steward)
    c = api(User.objects.get(username=EMAIL))
    assert c.post("/api/v1/youth/job-change", {}, content_type=JSON).status_code == 400
    assert c.get(P).status_code == 400


def test_job_change_flags_for_review_and_changes_nothing_else(me, officer, youth):
    staff = client_for(officer)
    place(staff, youth)
    before = list(Placement.objects.values())
    r = me.post("/api/v1/youth/job-change", {"note": "Moved to Beta Ltd"}, content_type=JSON)
    assert r.status_code == 201, r.content
    youth.refresh_from_db()
    assert youth.review_state and youth.review_reason == "job_change_report"
    assert ReviewEvent.objects.filter(participant=youth, reason="job_change_report").count() == 1
    assert list(Placement.objects.values()) == before


def test_job_change_once_a_day_and_note_length(me, youth):
    assert me.post("/api/v1/youth/job-change", {}, content_type=JSON).status_code == 201
    assert me.post("/api/v1/youth/job-change", {}, content_type=JSON).status_code == 400
    assert (
        me.post("/api/v1/youth/job-change", {"note": "x" * 501}, content_type=JSON).status_code
        == 400
    )


def test_tunables_fall_back_when_no_reader_is_registered(monkeypatch):
    monkeypatch.setattr(tunables, "_reader", None, raising=False)
    assert tunables.get("anything", 7) == 7


def test_backfill_adds_older_exit_ratings_once(me, officer, youth):
    from apps.casework import services as casework
    from apps.employers.models import Employer, EmployerFeedback
    from apps.placements.models import Placement

    pid = ended(client_for(officer), youth)
    Placement.objects.filter(pk=pid).update(employer=Employer.objects.create(name="Acme Ltd"))
    me.post(f"{P}/{pid}/exit-feedback", {"rating": 3}, content_type=JSON)
    EmployerFeedback.objects.all().delete()  # as it was before ratings fed the indicators
    dry = casework.backfill_exit_ratings()
    assert dry == {"to_add": 1, "skipped": 0, "applied": False}
    assert EmployerFeedback.objects.count() == 0  # a dry run changes nothing
    assert casework.backfill_exit_ratings(apply=True)["to_add"] == 1
    assert EmployerFeedback.objects.get().note == ""  # rating only, never the comment
    assert casework.backfill_exit_ratings(apply=True) == {
        "to_add": 0, "skipped": 1, "applied": True,
    }  # fmt: skip
