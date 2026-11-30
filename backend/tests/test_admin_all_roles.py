"""The Administrator can do the work of every staff role (owner's decision, 2026-11-30). Synthetic
data only.

Acceptance: an administrator holds every staff permission, restricted ones included, without a
grant and whatever the stored role lists, sees every record, and can record a salary or a band
on a placement and at a follow-up. Portal-only codes (youth and employer) stay out."""

from datetime import timedelta

from apps.identity.catalogue import BY_CODE, GRANT_ONLY
from apps.identity.defaults import DEFAULT_ROLES
from apps.identity.models import Role

from .test_followup_outcomes import ago, band, complete  # noqa: F401
from .test_followups import (  # noqa: F401
    JSON,
    PL,
    client_for,
    enrollment,
    first_open,
    officer,
    place,
    today,
    youth,
)
from .test_participants import world  # noqa: F401

STAFF_ROLES = [r["name"] for r in DEFAULT_ROLES if "youth.self_service" not in r["permissions"]
               and not any(p.startswith("employer.") for p in r["permissions"])]  # fmt: skip


def test_the_administrator_holds_every_staff_permission(make_user):
    admin = make_user("admin-all", "Administrator")
    from apps.api.access import permissions_of

    held = permissions_of(admin)
    for name in STAFF_ROLES:
        role = next(r for r in DEFAULT_ROLES if r["name"] == name)
        assert set(role["permissions"]) <= held, name
    assert GRANT_ONLY <= held
    assert "youth.self_service" not in held
    assert not any(c.startswith("employer.") for c in held)
    assert set(BY_CODE) - held == {
        c for c in BY_CODE if c == "youth.self_service" or c.startswith("employer.")
    }


def test_it_holds_them_even_if_the_stored_role_was_trimmed(make_user):
    role = Role.objects.get(name="Administrator")
    role.permissions = ["identity.manage_roles"]
    role.save()
    from apps.api.access import has_permission

    admin = make_user("admin-trim", "Administrator")
    assert has_permission(admin, "placements.edit")
    assert has_permission(admin, "restricted.view_background")


def test_a_switched_off_administrator_role_gives_nothing(make_user):
    admin = make_user("admin-off", "Administrator")
    Role.objects.filter(name="Administrator").update(active=False)
    from apps.api.access import permissions_of

    admin = type(admin).objects.get(pk=admin.pk)  # a fresh user, no cached permissions
    assert permissions_of(admin) == frozenset()


def test_the_administrator_records_a_salary_without_a_grant(
    make_user, officer, youth, enrollment, band,  # noqa: F811
):  # fmt: skip
    c = client_for(make_user("admin-pay", "Administrator"))
    body = {"participant_id": str(youth.pk), "pathway": "wage", "start_date": ago(1),
            "employer_name_source": "Acme", "salary_amount": "15000.00"}  # fmt: skip
    r = c.post(PL, body, content_type=JSON)
    assert r.status_code == 201, r.content
    d = c.get(f"{PL}/{r.json()['id']}").json()
    assert d["salary_amount"] == "15000.00" and d["salary_band_id"] == str(band.pk)


def test_the_administrator_records_a_band_alone(make_user, officer, youth, enrollment, band):  # noqa: F811
    c = client_for(make_user("admin-band", "Administrator"))
    body = {"participant_id": str(youth.pk), "pathway": "wage", "start_date": ago(1),
            "employer_name_source": "Acme", "salary_band_id": str(band.pk)}  # fmt: skip
    r = c.post(PL, body, content_type=JSON)
    assert r.status_code == 201, r.content
    d = c.get(f"{PL}/{r.json()['id']}").json()
    assert d["salary_amount"] is None and d["salary_band"] == band.name


def test_the_administrator_records_pay_at_a_follow_up(make_user, officer, youth, enrollment, band):  # noqa: F811
    pid = place(client_for(officer), youth, start=today() - timedelta(days=100))
    c = client_for(make_user("admin-fu", "Administrator"))
    fid = first_open(c, placement=pid)["id"]
    r = complete(c, fid, outcome="same_employer", current_work={"salary_amount": "15000.00"})
    assert r.status_code == 200, r.content
    d = c.get(f"{PL}/{pid}").json()
    assert d["salary_amount"] == "15000.00" and d["salary_band_id"] == str(band.pk)
