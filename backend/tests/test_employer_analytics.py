# ruff: noqa: F811
"""Employer portal: the dashboard charts.

What these prove: every chart counts only the signed-in company's referrals and hires, one person
is counted once however many records they have, small groups are hidden or folded so a chart never
points at one person, and the charts carry counts only: no names, contacts or ids."""

import json
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.identity.models import Role
from apps.participants.models import Participant
from apps.placements.models import Placement
from apps.referrals import services as referrals
from apps.referrals.models import Referral

from .test_employer_data import (  # noqa: F401
    P,
    _fresh_throttle,
    acme,
    admin,
    api,
    assert_clean,
    beta,
    boss_b,
    hr,
    officer,
    refer,
    steward,
    viewer,
)
from .test_participants import enrol, world  # noqa: F401


def charts(user):
    r = api(user).get(f"{P}/analytics")
    assert r.status_code == 200, r.content
    return r.json()


def place(officer, acme, name, title="Sales assistant"):
    """A referral taken through Selected to Placed."""
    youth, _, ref = refer(officer, acme, name, title, stage=Referral.SELECTED)
    referrals.transition(actor=officer, referral=ref, to=Referral.PLACED)
    return youth


def hire(world, employer, name, gender, **kw):
    """A placement record naming the company, with no referral behind it."""
    youth = Participant.objects.create(full_name_source=name, gender=gender)
    Placement.objects.create(
        enrollment=enrol(world, youth), employer=employer, status=kw.pop("status", "placed"),
        pathway="wage", start_date=timezone.localdate(),
    )  # fmt: skip
    return youth


@pytest.fixture
def pipeline(acme, officer):
    refer(officer, acme, "Youth One", "Driver")
    refer(officer, acme, "Youth Two", "Driver", stage=Referral.UNDER_REVIEW)
    refer(officer, acme, "Youth Three", "Clerk", stage=Referral.INTERVIEW)
    refer(officer, acme, "Youth Four", "Clerk", stage=Referral.SELECTED)
    place(officer, acme, "Youth Five", "Clerk")
    return acme


def test_the_funnel_counts_how_far_each_referral_got(admin, pipeline):
    funnel = {s["key"]: s["count"] for s in charts(admin)["funnel"]}
    # A placed referral still counts as looked at and selected.
    assert funnel == {"referred": 5, "reviewed": 4, "interviewed": 1, "selected": 2, "placed": 1}


def test_the_trend_covers_twelve_months_ending_this_month(admin, pipeline):
    trend = charts(admin)["trend"]
    assert len(trend) == 12
    assert trend[-1]["month"] == timezone.localdate().strftime("%Y-%m")
    assert trend[-1]["referred"] == 5 and trend[-1]["placed"] == 1
    assert sum(m["referred"] for m in trend[:-1]) == 0


def test_placements_by_opportunity_put_the_busiest_first(admin, pipeline):
    rows = charts(admin)["by_opportunity"]
    assert [(r["opportunity"], r["referred"], r["placed"]) for r in rows] == [
        ("Clerk", 3, 1),
        ("Driver", 2, 0),
    ]


def test_a_company_sees_none_of_another_companys_charts(boss_b, pipeline):
    other = charts(boss_b)
    assert all(s["count"] == 0 for s in other["funnel"])
    assert other["by_opportunity"] == [] and other["hires_total"] == 0
    assert all(m["referred"] == 0 and m["placed"] == 0 for m in other["trend"])
    assert other["decision"]["decided"] == 0


def test_a_person_is_counted_once_across_referral_and_placement_record(admin, acme, officer, world):
    youth = place(officer, acme, "Youth Placed Twice")
    Placement.objects.create(
        enrollment=enrol(world, youth), employer=acme, status="placed", pathway="wage",
        start_date=timezone.localdate() - timedelta(days=400),
    )  # fmt: skip
    body = charts(admin)
    assert body["hires_total"] == 1
    # Counted at the first hire, which is outside the twelve months shown.
    assert sum(m["placed"] for m in body["trend"]) == 0


def test_another_companys_placement_records_are_not_counted(admin, acme, beta, world):
    hire(world, beta, "Elsewhere", "female")
    hire(world, acme, "Here", "male", status="recorded_twice")
    assert charts(admin)["hires_total"] == 0


def test_gender_is_hidden_below_five_people(admin, acme, world):
    for i in range(4):
        hire(world, acme, f"Hire {i}", "female")
    gender = charts(admin)["people_placed"]
    assert gender["shown"] is False and gender["groups"] == [] and gender["total"] == 4


def test_small_gender_groups_are_folded_together(admin, acme, world):
    for i in range(3):
        hire(world, acme, f"Woman {i}", "female")
    hire(world, acme, "Man", "male")
    hire(world, acme, "Other", "other")
    gender = charts(admin)["people_placed"]
    assert gender["shown"] is True
    assert [(g["label"], g["count"]) for g in gender["groups"]] == [
        ("Female", 3),
        ("Smaller groups combined", 2),
    ]


def test_unrecorded_gender_is_shown_as_not_recorded(admin, acme, world):
    for i in range(3):
        hire(world, acme, f"Woman {i}", "female")
    for i in range(3):
        hire(world, acme, f"Unknown {i}", "unknown")
    groups = {g["label"]: g["count"] for g in charts(admin)["people_placed"]["groups"]}
    assert groups == {"Female": 3, "Not recorded": 3}


def test_decision_times_need_three_decisions_for_a_typical_time(admin, acme, officer):
    for i in range(2):
        refer(officer, acme, f"Chosen {i}", stage=Referral.SELECTED)
    refer(officer, acme, "Waiting")
    decision = charts(admin)["decision"]
    assert decision["decided"] == 2 and decision["median_days"] is None
    assert decision["undecided"] == 1
    late = refer(officer, acme, "Chosen late")[2]
    Referral.objects.filter(pk=late.pk).update(referred_at=timezone.now() - timedelta(days=10))
    referrals.transition(actor=officer, referral=late, to=Referral.SELECTED)
    decision = charts(admin)["decision"]
    buckets = {b["key"]: b["count"] for b in decision["buckets"]}
    assert decision["decided"] == 3 and decision["median_days"] == 0
    assert buckets["0-1"] == 2 and buckets["8-14"] == 1


def test_the_charts_carry_no_names_contacts_or_ids(admin, pipeline):
    r = api(admin).get(f"{P}/analytics")
    assert_clean(r, "notes")
    text = json.dumps(r.json()).lower()
    for youth in Participant.objects.all():
        assert youth.full_name_source.lower() not in text
        assert str(youth.pk) not in text
    for word in ("phone", "email", "disability", "date_of_birth", "participant"):
        assert word not in text


def test_a_role_that_may_not_open_referrals_gets_no_charts(viewer, pipeline):
    role = Role.objects.get(name="Employer viewer")
    role.permissions = [p for p in role.permissions if p != "employer.view_referrals"]
    role.save()
    assert charts(viewer) == {"can": {"referrals": False}}


def test_the_charts_need_an_employer_account(officer, admin, pipeline):
    assert Client().get(f"{P}/analytics").status_code in (401, 403)
    assert api(officer).get(f"{P}/analytics").status_code == 403
    # The dashboard itself stays as fast as before: the charts come only from their own request.
    assert "charts" not in api(admin).get(f"{P}/dashboard").json()
