"""Staff notifications (bell): who is told, scope, de-duplication, read, 30-day purge."""

# ruff: noqa: F811  (pytest fixtures imported from other test modules)

from datetime import timedelta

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


# ---- Slice 2: the daily digest -------------------------------------------------------------

from datetime import date, datetime  # noqa: E402

from django.core import mail  # noqa: E402

from apps.notifications import digest, schedule  # noqa: E402
from apps.notifications.models import DigestRun  # noqa: E402

MON, SAT = date(2026, 11, 30), date(2026, 11, 28)


def _flagged_for(make_user, youth, enrollment, name="dg"):
    project_id = youth.enrollments.first().project_id
    u = _staff(make_user, name, project_id, role="Placement officer")
    u.email = f"{name}@example.org"
    u.save()
    Participant.objects.filter(pk=youth.pk).update(
        review_state=Participant.REVIEW_NEEDED, review_reason="self_edit"
    )
    return u


def test_digest_sends_counts_only_once_a_day(make_user, world, youth, enrollment):
    u = _flagged_for(make_user, youth, enrollment)
    first = digest.send_all(day=MON)
    assert first["sent"] >= 1 and DigestRun.objects.filter(user=u, run_date=MON).exists()
    msg = [m for m in mail.outbox if u.email in m.to][0]
    assert youth.full_name_source not in msg.body and "need" in msg.body
    again = digest.send_all(day=MON)  # a restart repeats the job: no second e-mail
    assert again["sent"] == 0
    assert len([m for m in mail.outbox if u.email in m.to]) == 1
    assert Notification.objects.filter(recipient=u, kind="digest").count() == 1


def test_digest_skips_weekends_unless_forced(make_user, world, youth, enrollment):
    _flagged_for(make_user, youth, enrollment, "dg2")
    assert digest.send_all(day=SAT)["skipped"] == "weekend"
    assert not DigestRun.objects.exists()
    assert digest.send_all(day=SAT, force=True)["sent"] >= 1


def test_digest_is_silent_when_nothing_is_open(make_user, world):
    u = _staff(make_user, "quiet")
    u.email = "quiet@example.org"
    u.save()
    digest.send_all(day=MON)
    assert not [m for m in mail.outbox if "quiet@example.org" in m.to]


def test_scheduler_runs_each_job_once_after_its_time():
    nairobi = schedule.TZ
    before = datetime(2026, 11, 30, 5, 0, tzinfo=nairobi)
    assert schedule.due(before, set()) == []
    at = datetime(2026, 11, 30, 6, 1, tzinfo=nairobi)
    names = [n for n, _ in schedule.due(at, set())]
    assert "send_daily_digest" in names and "purge_notifications" in names
    done = {(at.date(), n) for n in names}
    assert schedule.due(at, done) == []


def test_user_ids_tells_that_person_and_administrators_only(make_user, world):
    a = _staff(make_user, "assignee")
    b = _staff(make_user, "bystander")
    notify.notify("referral", title="X", link="/referrals/1", user_ids=[a.pk])
    assert Notification.objects.filter(recipient=a).exists()
    assert not Notification.objects.filter(recipient=b).exists()


def test_urgent_item_is_also_e_mailed(make_user, world):
    a = _staff(make_user, "urgent1")
    a.email = "urgent1@example.org"
    a.save()
    notify.notify("security", title="Audit check failed", link="/audit", user_ids=[a.pk],
                  urgent=True)  # fmt: skip
    msgs = [m for m in mail.outbox if "urgent1@example.org" in m.to]
    assert len(msgs) == 1 and "Audit check failed" in msgs[0].body


# ---- Slice 3 and 4: more events, preferences ---------------------------------------------------


def test_muting_a_group_stops_that_group_but_never_security(make_user, world):
    u = _staff(make_user, "mutes")
    services.set_preferences(u, muted_groups=["employers"])
    notify.notify("employer", title="E", link="/x", user_ids=[u.pk])
    notify.notify("security", title="S", link="/x", user_ids=[u.pk])
    kinds = set(Notification.objects.filter(recipient=u).values_list("kind", flat=True))
    assert kinds == {"security"}


def test_preferences_api_is_per_person(make_user, world):
    a, b = _staff(make_user, "pa"), _staff(make_user, "pb")
    ca = client_for(a)
    r = ca.put(f"{N}/preferences", {"muted_groups": ["imports"], "digest_email": False},
               content_type=JSON)  # fmt: skip
    assert r.status_code == 200
    assert [g["on"] for g in r.json()["groups"] if g["code"] == "imports"] == [False]
    assert client_for(b).get(f"{N}/preferences").json()["digest_email"] is True


def test_digest_email_off_keeps_the_bell_summary(make_user, world, youth, enrollment):
    u = _flagged_for(make_user, youth, enrollment, "noemail")
    services.set_preferences(u, digest_email=False)
    digest.send_all(day=MON)
    assert not [m for m in mail.outbox if u.email in m.to]
    assert Notification.objects.filter(recipient=u, kind="digest").exists()


def test_audit_chain_failure_is_urgent_and_e_mailed(make_user, world, monkeypatch):
    import pytest
    from django.core.management import call_command
    from django.core.management.base import CommandError

    from apps.audit import services as audit_services

    a = make_user("auditor", "Administrator")
    a.email = "auditor@example.org"
    a.save()
    monkeypatch.setattr(
        audit_services, "verify_chain",
        lambda: type("R", (), {"ok": False, "first_bad_id": 1, "problem": "x", "checked": 0})(),
    )  # fmt: skip
    with pytest.raises(CommandError):
        call_command("verify_audit_chain")
    row = Notification.objects.filter(recipient=a, kind="security").first()
    assert row and row.urgent
    assert [m for m in mail.outbox if "auditor@example.org" in m.to]


def test_new_account_and_role_tell_administrators_only(make_user, world):
    admin = make_user("boss", "Administrator")
    officer_user = _staff(make_user, "plain")
    identity.create_pending_account(actor=admin, email="new.staff@example.org",
                                    role_name="Placement officer")  # fmt: skip
    assert Notification.objects.filter(recipient=admin, kind="admin").exists()
    assert not Notification.objects.filter(recipient=officer_user).exists()


def test_import_upload_tells_approvers_and_cancel_clears_it(make_user, world):
    approver = make_user("approver", "Administrator")
    notify.notify("import", title="Import a.csv is ready", link="/imports/1",
                  permission="imports.commit", group_key="import:1")  # fmt: skip
    mine = Notification.objects.filter(recipient=approver, kind="import")
    assert mine.filter(read_at__isnull=True).count() == 1
    notify.resolve("import:1")
    assert mine.filter(read_at__isnull=True).count() == 0


def test_employer_moving_a_referral_tells_the_assigned_officer_only(make_user):
    from datetime import date, timedelta

    from apps.employers.models import Employer, Opportunity
    from apps.referrals import own
    from apps.referrals.models import Referral

    officer_user = make_user("refofficer", "Placement officer")
    other = make_user("refother", "Placement officer")
    youth_row = Participant.objects.create(full_name_source="Test Youth R")
    opp = Opportunity.objects.create(
        employer=Employer.objects.create(name="Acme"), title="Clerk", status=Opportunity.OPEN,
        closing_date=date.today() + timedelta(days=30),
    )  # fmt: skip
    r = Referral.objects.create(
        participant=youth_row, opportunity=opp, stage=Referral.SUBMITTED,
        assigned_to=officer_user,
    )  # fmt: skip
    own._tell_officer(r, "under review (set by the employer)")
    mine = Notification.objects.get(recipient=officer_user, kind="referral")
    assert mine.link == f"/referrals/{r.pk}" and "Test Youth R" in mine.title
    assert not Notification.objects.filter(recipient=other, kind="referral").exists()


def test_new_duplicates_tell_stewards_only_and_clear_when_decided(
    make_user, world, youth, enrollment
):
    from apps.participants import duplicates
    from apps.participants.models import DuplicateCandidate

    project_id = youth.enrollments.first().project_id
    mine = _staff(make_user, "stew", project_id, role="Data steward")
    other = _staff(make_user, "plain", project_id)  # officers do not review duplicates
    twin = Participant.objects.create(full_name_source=youth.full_name_source)
    a, b = sorted([youth.pk, twin.pk])
    cand = DuplicateCandidate.objects.create(participant_a_id=a, participant_b_id=b, score=0.9)
    duplicates._tell_stewards([(a, b)])
    row = Notification.objects.get(recipient=mine, kind="duplicate")
    assert row.link == "/duplicates" and youth.full_name_source not in row.title
    assert not Notification.objects.filter(recipient=other, kind="duplicate").exists()
    duplicates.dismiss(actor=mine, candidate=cand, note="different people")
    row.refresh_from_db()
    assert row.read_at is not None


def test_a_correction_and_an_import_clash_tell_data_reviewers_and_clear(
    make_user, world, youth, enrollment
):
    from apps.participants import corrections
    from apps.participants.models import ParticipantCorrection

    project_id = youth.enrollments.first().project_id
    mine = _staff(make_user, "dq", project_id, role="Data steward")
    other = _staff(make_user, "plain2", project_id)  # officers do not review data quality
    youth.enrollments.update(source_enrollment_no="M-1")
    rows = corrections.record(
        actor=mine, participant=youth, changes={"full_name": ("Old Name", "New Name")}
    )
    assert rows
    n = Notification.objects.get(recipient=mine, kind="data_quality")
    assert n.link == "/data-quality" and "New Name" not in n.title
    assert not Notification.objects.filter(recipient=other, kind="data_quality").exists()
    corrections.resolve(actor=mine, correction=rows[0], action="confirm")
    n.refresh_from_db()
    assert n.read_at is not None
    assert not ParticipantCorrection.objects.filter(state="open").exists()
