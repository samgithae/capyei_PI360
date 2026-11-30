"""A self-registered youth signs in before staff confirm them (D-083 as revised 2026-11-30).
Synthetic data only.

Acceptance: confirming the e-mail with a password opens the youth's account and gives them a draft
record they can fill in, shown as "Waiting confirmation" and hidden from staff lists; the youth
submits it for review; an officer confirms it (same record, nothing copied twice), folds it into
the record already held (a real merge: the account and what the youth added move across), or
rejects it (draft archived, account switched off). Every e-mail has an HTML and a text part."""

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import Client

from apps.configuration.models import FeatureFlag
from apps.participants.models import Participant
from apps.portal import services
from apps.portal.models import RegistrationRequest, YouthAccount

URL = "/api/v1/registrations"
SUBMIT, VERIFY, CHECK = URL + "/submit", URL + "/verify", URL + "/verify/check"
EMAIL, PASSWORD = "wanjiru.test@example.org", "a-strong-pass-2026"
FORM = {
    "given_name": "Wanjiru", "family_name": "Testperson", "date_of_birth": "2003-05-01",
    "email": EMAIL, "phone": "0700 000 009", "consent": True,
}  # fmt: skip
JSON = "application/json"


def api(user=None):
    c = Client()
    if user:
        c.force_login(user)
    return c


@pytest.fixture(autouse=True)
def _fresh(db):
    cache.clear()
    FeatureFlag.objects.update_or_create(key=services.REGISTRATION_FLAG, defaults={"enabled": True})


@pytest.fixture
def steward(make_user):
    return make_user("steward", "Data steward")


def token():
    return mail.outbox[-1].body.split("#token=")[1].split()[0]


def signed_up(password=PASSWORD):
    """Sign up, confirm with a password; returns the youth's signed-in client."""
    api().post(SUBMIT, FORM, content_type=JSON)
    r = api().post(VERIFY, {"token": token(), "password": password}, content_type=JSON)
    assert r.status_code == 200 and r.json() == {"account": "created"}, r.content
    return api(User.objects.get(username=EMAIL))


def test_the_verification_mail_is_branded_html_with_a_text_twin(db):
    api().post(SUBMIT, FORM, content_type=JSON)
    m = mail.outbox[-1]
    html, kind = m.alternatives[0]
    assert kind == "text/html" and "Confirm my e-mail" in html and "/register/verify#token=" in html
    assert m.body.startswith("Hello Wanjiru,") and "/register/verify#token=" in m.body
    assert "<" not in m.body  # the text part is plain


def test_the_link_check_says_a_password_is_wanted(db):
    api().post(SUBMIT, FORM, content_type=JSON)
    r = api().post(CHECK, {"token": token()}, content_type=JSON)
    assert r.json() == {"needs_password": True, "name": "Wanjiru"}
    assert api().post(CHECK, {"token": "nope"}, content_type=JSON).status_code == 400


def test_confirming_opens_the_account_and_a_hidden_draft(steward):
    youth = signed_up()
    req = RegistrationRequest.objects.get()
    draft = req.participant
    assert req.status == RegistrationRequest.VERIFIED and draft.signup_pending
    assert YouthAccount.objects.get(participant=draft).user.is_active
    # Staff do not see the draft yet: not in lists, not openable, not a duplicate match.
    assert not Participant.objects.visible_to(steward).filter(pk=draft.pk).exists()
    assert api(steward).get(f"/api/v1/participants/{draft.pk}").status_code == 404
    me = youth.get("/api/v1/youth/me").json()
    assert me["signup"] == {
        "status": "in_progress", "label": "Waiting confirmation", "submitted_at": None,
        "can_submit": True,
    }  # fmt: skip
    assert me["consent"]["given"] is True  # they agreed on the sign-up form
    assert youth.get("/api/v1/youth/journey").status_code == 200


def test_the_youth_edits_their_profile_while_waiting(db):
    youth = signed_up()
    r = youth.put("/api/v1/youth/details", {"other_names": "Njeri"}, content_type=JSON)
    assert r.status_code == 200, r.content
    assert RegistrationRequest.objects.get().participant.other_names == "Njeri"


def test_a_weak_password_changes_nothing(db):
    api().post(SUBMIT, FORM, content_type=JSON)
    t = token()
    bad = api().post(VERIFY, {"token": t, "password": "123"}, content_type=JSON)
    assert bad.status_code == 400 and "password" in str(bad.json())
    assert RegistrationRequest.objects.get().status == RegistrationRequest.PENDING
    assert not Participant.objects.exists() and not User.objects.filter(username=EMAIL).exists()
    ok = api().post(VERIFY, {"token": t, "password": PASSWORD}, content_type=JSON)
    assert ok.status_code == 200  # the link still works


def test_an_address_with_an_account_only_confirms_the_mail(db):
    User.objects.create_user("someone", EMAIL, "a-long-test-password")
    api().post(SUBMIT, FORM, content_type=JSON)
    check = api().post(CHECK, {"token": token()}, content_type=JSON).json()
    assert check["needs_password"] is False
    r = api().post(VERIFY, {"token": token(), "password": PASSWORD}, content_type=JSON)
    assert r.json() == {"account": "existing"}
    req = RegistrationRequest.objects.get()
    assert req.status == RegistrationRequest.VERIFIED and req.participant_id is None


def test_submit_for_review_once(db):
    youth = signed_up()
    r = youth.post("/api/v1/youth/signup/submit")
    assert r.status_code == 200 and r.json()["signup"]["status"] == "submitted"
    assert r.json()["signup"]["label"] == "Waiting confirmation"
    assert RegistrationRequest.objects.get().status == RegistrationRequest.REVIEW
    assert youth.post("/api/v1/youth/signup/submit").status_code == 400
    # Still editable while waiting.
    put = youth.put("/api/v1/youth/details", {"other_names": "N"}, content_type=JSON)
    assert put.status_code == 200


def test_confirming_keeps_the_same_record(steward):
    youth = signed_up()
    youth.post("/api/v1/youth/signup/submit")
    req = RegistrationRequest.objects.get()
    mail.outbox.clear()
    r = api(steward).post(f"{URL}/{req.pk}/create", {"reason": "Checked"}, content_type=JSON)
    assert r.status_code == 200, r.content
    assert r.json()["invite"] == {"sent": False, "reason": "already_signed_in"}
    assert Participant.objects.count() == 1
    p = Participant.objects.get()
    assert not p.signup_pending and Participant.objects.visible_to(steward).filter(pk=p.pk).exists()
    assert [m.subject for m in mail.outbox] == ["Your CAP-YEI PI 360 registration is confirmed"]
    assert youth.get("/api/v1/youth/me").json()["signup"] is None


def test_linking_folds_the_draft_into_the_held_record(steward):
    held = Participant.objects.create(full_name_source="Wanjiru Testperson", given_name="Wanjiru")
    youth = signed_up()
    youth.put("/api/v1/youth/details", {"other_names": "Njeri"}, content_type=JSON)
    req = RegistrationRequest.objects.get()
    draft = req.participant
    r = api(steward).post(
        f"{URL}/{req.pk}/link", {"participant_id": str(held.pk), "reason": "Same youth"},
        content_type=JSON,
    )  # fmt: skip
    assert r.status_code == 200, r.content
    draft.refresh_from_db()
    held.refresh_from_db()
    assert draft.merged_into_id == held.pk
    assert held.other_names == "Njeri"  # the gap was filled from what the youth typed
    assert YouthAccount.objects.get(user__username=EMAIL).participant_id == held.pk
    assert held.review_state == Participant.REVIEW_NEEDED
    assert youth.get("/api/v1/youth/me").json()["signup"] is None


def test_linking_is_refused_when_the_held_record_has_its_own_account(steward, make_user):
    held = Participant.objects.create(full_name_source="Wanjiru Testperson")
    YouthAccount.objects.create(user=make_user("old-youth"), participant=held)
    signed_up()
    req = RegistrationRequest.objects.get()
    r = api(steward).post(
        f"{URL}/{req.pk}/link", {"participant_id": str(held.pk), "reason": "Same"},
        content_type=JSON,
    )  # fmt: skip
    assert r.status_code == 400 and "portal account" in str(r.json())
    req.refresh_from_db()
    assert req.status == RegistrationRequest.VERIFIED and req.participant.signup_pending


def test_rejecting_archives_the_draft_and_closes_the_account(steward):
    signed_up()
    req = RegistrationRequest.objects.get()
    r = api(steward).post(f"{URL}/{req.pk}/reject", {"reason": "Not a youth"}, content_type=JSON)
    assert r.status_code == 200
    draft = Participant.objects.get()
    assert draft.archived_at is not None
    assert not User.objects.get(username=EMAIL).is_active


def test_view_shows_the_draft_profile_to_staff(steward):
    youth = signed_up()
    youth.put("/api/v1/youth/details", {"other_names": "Njeri"}, content_type=JSON)
    req = RegistrationRequest.objects.get()
    body = api(steward).get(f"{URL}/{req.pk}/profile").json()
    assert body["registration"]["id"] == str(req.pk) and body["registration"]["has_draft"]
    assert body["cv"] is not None and "completeness" in body["cv"]
    # Not yet confirmed: no draft, so nothing to show beyond the request itself.
    api().post(SUBMIT, {**FORM, "email": "other@example.org"}, content_type=JSON)
    other = RegistrationRequest.objects.get(email="other@example.org")
    assert api(steward).get(f"{URL}/{other.pk}/profile").json()["cv"] is None
    assert api().get(f"{URL}/{req.pk}/profile").status_code in (401, 403)


def test_bulk_approve_and_reject_each_on_its_own(steward):
    signed_up()
    first = RegistrationRequest.objects.get()
    api().post(
        SUBMIT, {**FORM, "email": "b@example.org", "given_name": "Akinyi"}, content_type=JSON
    )
    pending = RegistrationRequest.objects.get(email="b@example.org")  # e-mail not confirmed yet
    r = api(steward).post(
        f"{URL}/bulk", {"action": "approve", "ids": [str(first.pk), str(pending.pk)],
                        "reason": "Checked"}, content_type=JSON,
    )  # fmt: skip
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["done"] == 1 and body["failed"] == 1
    ok, bad = body["results"]
    assert ok["ok"] and ok["invite"]["reason"] == "already_signed_in"
    assert not bad["ok"] and bad["message"]
    first.refresh_from_db()
    assert first.status == RegistrationRequest.APPROVED
    rej = api(steward).post(
        f"{URL}/bulk", {"action": "reject", "ids": [str(pending.pk)], "reason": "Test"},
        content_type=JSON,
    )  # fmt: skip
    assert rej.json()["done"] == 1
    pending.refresh_from_db()
    assert pending.status == RegistrationRequest.REJECTED


def test_bulk_approve_skips_sign_ups_with_similar_records(steward):
    Participant.objects.create(
        full_name_source="Wanjiru Testperson", given_name="Wanjiru", family_name="Testperson"
    )
    signed_up()
    req = RegistrationRequest.objects.get()
    r = api(steward).post(
        f"{URL}/bulk", {"action": "approve", "ids": [str(req.pk)], "reason": "Checked"},
        content_type=JSON,
    )  # fmt: skip
    assert r.json()["results"][0]["ok"] is False and "similar" in r.json()["results"][0]["message"]
    req.refresh_from_db()
    assert req.status == RegistrationRequest.VERIFIED


def test_bulk_needs_a_reason_and_ids(steward):
    r = api(steward).post(
        f"{URL}/bulk", {"action": "reject", "ids": [], "reason": ""}, content_type=JSON
    )
    assert r.status_code == 400


def _offering():
    from apps.configuration.models import (
        Cohort,
        CohortCourse,
        County,
        Course,
        Project,
        TrainingInstitution,
    )

    proj = Project.objects.create(code="P1", name="Project One")
    inst = TrainingInstitution.objects.create(
        code="I1", name="Centre", kind="vtc", county=County.objects.get(code="01")
    )
    cohort = Cohort.objects.create(
        code="C1", name="Cohort A", project=proj, institution=inst, intake_year=2026, batch_no=1
    )
    course = Course.objects.create(code="K1", name="Welding", project=proj)
    return CohortCourse.objects.create(cohort=cohort, course=course)


def test_approving_can_place_the_youth_in_a_project_course(steward):
    off = _offering()
    signed_up()
    req = RegistrationRequest.objects.get()
    listed = api(steward).get(f"{URL}/offers").json()
    assert listed == [{"id": str(off.pk), "project": "Project One",
                       "label": "Project One / Cohort A / Welding"}]  # fmt: skip
    r = api(steward).post(
        f"{URL}/{req.pk}/create", {"reason": "Checked", "cohort_course_id": str(off.pk)},
        content_type=JSON,
    )  # fmt: skip
    assert r.status_code == 200, r.content
    e = Participant.objects.get().enrollments.get()
    assert e.cohort_course_id == off.pk and e.project_id == off.cohort.project_id


def test_a_refused_placement_undoes_the_approval(steward):
    signed_up()
    req = RegistrationRequest.objects.get()
    r = api(steward).post(
        f"{URL}/{req.pk}/create",
        {"reason": "Checked", "cohort_course_id": "00000000-0000-0000-0000-000000000001"},
        content_type=JSON,
    )  # fmt: skip
    assert r.status_code == 400
    req.refresh_from_db()
    assert req.status == RegistrationRequest.VERIFIED


def test_bulk_approve_places_each_in_the_chosen_course(steward):
    off = _offering()
    signed_up()
    req = RegistrationRequest.objects.get()
    r = api(steward).post(
        f"{URL}/bulk",
        {
            "action": "approve", "ids": [str(req.pk)], "reason": "Ok",
            "cohort_course_id": str(off.pk),
        },
        content_type=JSON,
    )  # fmt: skip
    assert r.json()["done"] == 1
    assert Participant.objects.get().enrollments.filter(cohort_course=off).exists()
