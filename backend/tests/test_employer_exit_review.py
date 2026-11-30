"""The employer's exit review of a young person: given in the employer portal, one per ended
placement, never edited, and readable by staff holding the grant only. Synthetic data only."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

from apps.audit.models import AuditEvent
from apps.identity import services as identity
from apps.placements.models import EmployerExitReview, Placement

from .test_casework import JSON, PL, client_for, enrollment, officer, place, youth  # noqa: F401
from .test_employer_portal import acme, activate, api, beta, onboard, staff_invite, steward  # noqa: F401
from .test_participants import world  # noqa: F401

COMMENT = "Often late and rude to customers"


def ended_at(c, youth, employer, end="2026-06-01"):
    pid = place(c, youth).json()["id"]
    c.post(f"{PL}/{pid}/end", {"end_date": end}, content_type=JSON)
    Placement.objects.filter(pk=pid).update(employer=employer)
    return pid


def review(user, pid, **kw):
    body = {"rating": 2, "comment": COMMENT, **kw}
    return api(user).post(f"/api/v1/employer/leavers/{pid}/review", body, content_type=JSON)


def test_the_company_lists_its_leavers_and_reviews_one_once(
    steward,
    acme,
    officer,
    youth,
    enrollment,  # noqa: F811
):
    boss = onboard(steward, acme)
    pid = ended_at(client_for(officer), youth, acme)
    rows = api(boss).get("/api/v1/employer/leavers").json()["results"]
    assert [r["id"] for r in rows] == [pid] and rows[0]["reviewed"] is False
    assert review(boss, pid).status_code == 201
    assert review(boss, pid, rating=5).status_code == 400
    assert EmployerExitReview.objects.count() == 1
    assert api(boss).get("/api/v1/employer/leavers").json()["results"][0]["reviewed"] is True
    # The comment is never in the portal list, and never in the audit trail.
    assert COMMENT not in api(boss).get("/api/v1/employer/leavers").content.decode()
    assert not any(COMMENT in str(e.after) for e in AuditEvent.objects.all())


def test_another_company_cannot_review_or_see_it(steward, acme, beta, officer, youth, enrollment):  # noqa: F811
    onboard(steward, acme)
    staff_invite(steward, beta, email="dir@beta.example")
    assert activate().status_code == 204
    from django.contrib.auth.models import User

    other = User.objects.get(username="dir@beta.example")
    pid = ended_at(client_for(officer), youth, acme)
    assert api(other).get("/api/v1/employer/leavers").json()["results"] == []
    assert review(other, pid).status_code == 400
    assert EmployerExitReview.objects.count() == 0


def test_a_running_job_cannot_be_reviewed(steward, acme, officer, youth, enrollment):  # noqa: F811
    boss = onboard(steward, acme)
    pid = place(client_for(officer), youth).json()["id"]
    Placement.objects.filter(pk=pid).update(employer=acme)
    assert review(boss, pid).status_code == 400


def test_a_rating_outside_one_to_five_is_refused(steward, acme, officer, youth, enrollment):  # noqa: F811
    boss = onboard(steward, acme)
    pid = ended_at(client_for(officer), youth, acme)
    assert review(boss, pid, rating=9).status_code == 400


def test_staff_see_it_only_with_the_grant(make_user, steward, acme, officer, youth, enrollment):  # noqa: F811
    boss = onboard(steward, acme)
    c = client_for(officer)
    pid = ended_at(c, youth, acme)
    review(boss, pid)
    plain = identity.create_role(
        actor=None, name="Plain viewer", scope_mode="all", permissions=["placements.view"]
    )
    reader = identity.create_role(
        actor=None, name="Review reader", scope_mode="all",
        permissions=["placements.view", "placements.view_employer_reviews"],
    )  # fmt: skip
    a, b = make_user("a"), make_user("b")
    identity.assign_role(actor=None, user=a, role=plain)
    identity.assign_role(actor=None, user=b, role=reader)
    assert client_for(a).get(f"{PL}/{pid}").json()["employer_review"] is None
    got = client_for(b).get(f"{PL}/{pid}").json()["employer_review"]
    assert got["rating"] == 2 and got["comment"] == COMMENT


def test_the_staff_list_shows_it_only_with_the_grant(
    make_user,
    steward,
    acme,
    officer,
    youth,
    enrollment,  # noqa: F811
):
    boss = onboard(steward, acme)
    pid = ended_at(client_for(officer), youth, acme)
    review(boss, pid)
    role = identity.create_role(
        actor=None, name="Review lister", scope_mode="all",
        permissions=["placements.view", "placements.view_employer_reviews"],
    )  # fmt: skip
    plain = identity.create_role(
        actor=None, name="Plain lister", scope_mode="all", permissions=["placements.view"]
    )
    a, b = make_user("a"), make_user("b")
    identity.assign_role(actor=None, user=a, role=plain)
    identity.assign_role(actor=None, user=b, role=role)
    rows_a = client_for(a).get(PL).json()["results"]
    rows_b = client_for(b).get(PL).json()["results"]
    assert rows_a[0]["employer_review"] is None
    assert rows_b[0]["employer_review"]["rating"] == 2
