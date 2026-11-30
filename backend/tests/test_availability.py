"""D-073 / NEW-014..018: Open for opportunities. Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

from django.contrib.auth.models import User

from apps.audit.models import AuditEvent

from .test_casework import JSON, client_for, enrollment, officer, place, youth  # noqa: F401
from .test_participants import world  # noqa: F401
from .test_suggestions import activate_compatibility  # noqa: F401
from .test_suggestions import api as login
from .test_suggestions import world as sworld  # noqa: F401
from .test_youth_placements import me  # noqa: F401
from .test_youth_portal import EMAIL, activate, steward  # noqa: F401


def url(youth):
    return f"/api/v1/participants/{youth.pk}/availability"


def test_open_by_default_and_placement_turns_it_off(officer, youth, enrollment):
    staff = client_for(officer)
    assert staff.get(url(youth)).json()["open"] is True
    assert staff.get(url(youth)).json()["source"] == "default"
    place(staff, youth)
    body = staff.get(url(youth)).json()
    assert body["open"] is False and body["source"] == "placement"
    ev = AuditEvent.objects.filter(action="availability.changed").latest("pk")
    assert ev.object_id == str(youth.pk) and ev.after["source"] == "placement"


def test_the_youth_turns_it_on_after_placement_and_it_stays_on(me, officer, youth, enrollment):
    staff = client_for(officer)
    place(staff, youth)
    assert me.get("/api/v1/youth/availability").json()["open"] is False
    r = me.put("/api/v1/youth/availability", {"open": True}, content_type=JSON)
    assert r.json()["open"] is True and r.json()["source"] == "youth"
    assert staff.get(url(youth)).json()["open"] is True


def test_a_job_that_already_ended_does_not_close_it(officer, youth, enrollment):
    staff = client_for(officer)
    r = place(staff, youth, end_date="2026-06-01")
    assert r.status_code == 201
    assert staff.get(url(youth)).json()["source"] == "default"


def test_changing_employer_keeps_a_choice_the_youth_made(me, officer, youth, enrollment):
    staff = client_for(officer)
    first = place(staff, youth).json()
    me.put("/api/v1/youth/availability", {"open": True}, content_type=JSON)
    r = staff.post(
        f"/api/v1/placements/{first['id']}/change-employer",
        {"end_date": "2026-05-01", "start_date": "2026-05-02", "pathway": "wage",
         "employer_name_source": "Beta Ltd"},
        content_type=JSON,
    )  # fmt: skip
    assert r.status_code == 201, r.content
    # the new job is a fresh placement, so it closes the youth's choice again
    assert staff.get(url(youth)).json()["open"] is False


def test_an_officer_must_say_why_and_it_is_audited(officer, youth):
    staff = client_for(officer)
    r = staff.put(url(youth), {"open": False}, content_type=JSON)
    assert r.status_code == 409 and r.json()["errors"][0]["code"] == "reason_required"
    r = staff.put(url(youth), {"open": False, "reason": "Went back to school"}, content_type=JSON)
    assert r.status_code == 200 and r.json()["open"] is False and r.json()["source"] == "officer"
    ev = AuditEvent.objects.filter(action="availability.changed").latest("pk")
    assert ev.reason == "Went back to school" and ev.object_id == str(youth.pk)


def test_the_youth_chooses_without_a_reason_and_latest_wins(me, officer, youth):
    staff = client_for(officer)
    assert (
        me.put("/api/v1/youth/availability", {"open": False}, content_type=JSON).status_code == 200
    )
    body = staff.get(url(youth)).json()
    assert body["open"] is False and body["source"] == "youth"
    staff.put(url(youth), {"open": True, "reason": "Asked us to reopen"}, content_type=JSON)
    mine = me.get("/api/v1/youth/availability").json()
    assert mine["open"] is True and mine["source"] == "officer"
    assert mine["reason"] == "Asked us to reopen"


def test_closing_warns_about_open_referrals_and_withdraws_nothing(officer, youth):
    from apps.employers.models import Employer, Opportunity
    from apps.referrals.models import Referral

    o = Opportunity.objects.create(
        employer=Employer.objects.create(name="Acme"), title="Cook", status="open"
    )
    r = Referral.objects.create(participant=youth, opportunity=o, stage="submitted")
    body = (
        client_for(officer)
        .put(url(youth), {"open": False, "reason": "Unreachable"}, content_type=JSON)
        .json()
    )
    assert body["open_referrals"] == 1
    r.refresh_from_db()
    assert r.stage == "submitted"


def test_closed_youth_are_left_out_of_suggestions(sworld, make_user):
    from apps.participants.models import Participant

    activate_compatibility()
    admin = login(make_user("admin", "Administrator"))
    a = Participant.objects.get(full_name_source="A Strong")
    names = lambda: {s["name"] for s in admin.get(sworld["url"]).json()["suggestions"]}  # noqa: E731
    assert "A Strong" in names()
    admin.put(url(a), {"open": False, "reason": "Not looking"}, content_type=JSON)
    body = admin.get(sworld["url"]).json()
    assert "A Strong" not in names() and body["counts"]["closed"] == 1


def test_the_dashboard_counts_open_youth(officer, youth):
    from apps.reporting import services as reporting

    def tile():
        return reporting.dashboard(User.objects.get(pk=officer.pk))["tiles"][
            "open_for_opportunities"
        ]

    before = tile()
    client_for(officer).put(url(youth), {"open": False, "reason": "Away"}, content_type=JSON)
    assert tile() == before - 1


def test_backfill_closes_youth_placed_before_the_rule_and_respects_choices(
    me, officer, youth, enrollment
):
    from apps.casework import services as casework
    from apps.intelligence.models import Availability

    staff = client_for(officer)
    place(staff, youth)
    Availability.objects.all().delete()  # as if placed before the close-on-placement rule
    assert staff.get(url(youth)).json()["open"] is True

    dry = casework.backfill_placed_availability()
    assert dry["to_close"] == 1 and not dry["applied"]
    assert staff.get(url(youth)).json()["open"] is True

    casework.backfill_placed_availability(actor=officer, apply=True)
    body = staff.get(url(youth)).json()
    assert body["open"] is False and body["source"] == "placement"

    me.put("/api/v1/youth/availability", {"open": True}, content_type=JSON)
    again = casework.backfill_placed_availability(actor=officer, apply=True)
    assert again["to_close"] == 0
    assert staff.get(url(youth)).json()["open"] is True
