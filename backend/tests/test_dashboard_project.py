"""NEW-063: dashboard tiles filtered by project, with follow-ups due. Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

from datetime import date, timedelta

from apps.placements import services as placements
from apps.placements.models import FollowUp, Placement

from .test_participants import enrol, world  # noqa: F401
from .test_project_isolation import client, officer, people  # noqa: F401
from .test_reporting import DASH, DRILL


def place_with_followups(enrollment, *, days=(-3, 2, 40)):
    p = placements.record_manual(
        actor=None, enrollment_id=enrollment.pk, pathway="wage",
        start_date=date.today() - timedelta(days=60), employer_name_source="Synthetic Bakery",
    )  # fmt: skip
    FollowUp.objects.filter(placement=p).delete()  # only the ones this test makes
    for i, d in enumerate(days):
        FollowUp.objects.create(
            placement=Placement.objects.get(pk=p.pk), kind="early", label=f"Check {i}",
            due_date=date.today() + timedelta(days=d),
        )  # fmt: skip
    return p


def test_the_project_filter_narrows_youth_and_placements(people, world, make_user):  # noqa: F811
    from apps.participants.models import ParticipantEnrollment as E

    place_with_followups(E.objects.get(source_enrollment_no="A1"))
    place_with_followups(E.objects.get(source_enrollment_no="B1"))
    admin = make_user("admin", "Administrator")
    c = client(admin)
    everyone = c.get(DASH).json()
    assert everyone["tiles"]["registered"] == 4 and everyone["tiles"]["placed"] == 2
    assert {p["name"] for p in everyone["projects"]} >= {world["progs"][0].name}

    first = str(world["progs"][0].pk)
    d = c.get(DASH, {"project": first}).json()
    assert d["project"] == first
    assert d["tiles"]["registered"] == 2  # one, and shared
    assert d["tiles"]["placed"] == 1
    body = c.get(DRILL, {"key": "youth.registered", "project": first}).json()
    assert body["total"] == 2


def test_follow_ups_due_counts_overdue_and_soon_only(people, make_user):
    from apps.participants.models import ParticipantEnrollment as E

    place_with_followups(E.objects.get(source_enrollment_no="A1"))
    admin = make_user("admin", "Administrator")
    t = client(admin).get(DASH).json()["tiles"]
    assert t["follow_ups"] == {"due": 2, "overdue": 1}  # the one 40 days away is not due


def test_an_officer_never_sees_youth_outside_their_scope_in_any_filter(people, world, make_user):  # noqa: F811
    from apps.participants.models import ParticipantEnrollment as E

    place_with_followups(E.objects.get(source_enrollment_no="A1"))
    place_with_followups(E.objects.get(source_enrollment_no="B1"))
    mine = officer(make_user, "off", world["progs"][0])
    c = client(mine)
    other = str(world["progs"][1].pk)
    d = c.get(DASH, {"project": other}).json()
    # a project the officer is not assigned to is no filter, and is never listed to them
    assert d["project"] == ""
    assert [p["id"] for p in d["projects"]] == [str(world["progs"][0].pk)]
    assert d["tiles"]["registered"] == 2  # their own two: "one" and the shared youth
    assert d["tiles"]["placed"] == 1  # only "one" (A1); B1's placement is outside their view
    rows = c.get(DRILL, {"key": "youth.registered", "project": other}).json()
    assert rows["total"] == 2
    assert c.get(DASH).json()["tiles"]["registered"] == 2


def test_an_unknown_project_is_ignored(people, make_user):
    admin = make_user("admin", "Administrator")
    d = client(admin).get(DASH, {"project": "not-a-project"}).json()
    assert d["project"] == "" and d["tiles"]["registered"] == 4


def test_follow_ups_due_definition_is_approved(people, make_user):
    from apps.reporting.services import METRICS

    row = next(m for m in METRICS if m[0] == "Follow-ups due")
    assert row[2] is True  # D-089 approved as written, 30 Nov 2026
