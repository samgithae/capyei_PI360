"""Referral e-mails and employer notices: the youth and the employer are told when a referral is
made, the youth at each later step, and the employer when CAP-YEI staff move it (not when the
company moved it itself). Sent only after the change is saved. Synthetic data only."""

from datetime import date, timedelta

import pytest
from django.core import mail
from django.db import transaction
from django.utils import timezone

from apps.api import email as email_service
from apps.employer_portal.models import EmployerMember
from apps.employers.models import Employer, EmployerContact, Opportunity
from apps.identity import services as identity
from apps.participants.models import Participant, ParticipantContact
from apps.portal.models import YouthAccount
from apps.referrals import services
from apps.referrals.models import Referral

YOUTH_MAIL = "youth.mail@example.org"


@pytest.fixture
def opp(db):
    employer = Employer.objects.create(name="Acme Security")
    return Opportunity.objects.create(
        employer=employer, title="Security Officer", status=Opportunity.OPEN,
        closing_date=date.today() + timedelta(days=30),
    )  # fmt: skip


@pytest.fixture
def officer(make_user):
    user = make_user("wanjiru", "Placement officer")
    identity.set_scopes(actor=None, user=user, scopes=[("officer", "self")])
    return user


@pytest.fixture
def youth(officer):
    p = Participant.objects.create(full_name_source="John Mwangi Kamau", assigned_officer=officer)
    ParticipantContact.objects.create(
        participant=p, kind="email", value=YOUTH_MAIL, is_primary=True
    )
    return p


def _account(make_user, youth):
    YouthAccount.objects.create(user=make_user("john"), participant=youth)  # john@example.org


def _member(make_user, opp, username="hr"):
    user = make_user(username, "Employer viewer")
    EmployerMember.objects.create(user=user, employer=opp.employer, full_name="HR Person")
    return user


def _refer(officer, youth, opp, **kw):
    return services.create_referral(
        actor=officer, participant_id=youth.pk, opportunity_id=opp.pk, **kw
    )


def _to(address):
    return [m for m in mail.outbox if address in m.to]


def test_referral_e_mails_the_youth_and_the_employer(
    make_user, officer, youth, opp, django_capture_on_commit_callbacks
):
    _account(make_user, youth)
    hr = _member(make_user, opp)
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp, note="staff only: strong candidate")

    [y] = _to("john@example.org")
    assert y.subject == "You were referred to an opportunity"
    assert "You were referred to Security Officer at Acme Security." in y.body
    assert f"/me/opportunities/{r.pk}" in y.body
    assert "Hello John," in y.body

    [e] = _to(hr.email)
    assert e.subject == "New candidate referred: Security Officer"
    assert "referred John Mwangi Kamau to your opportunity Security Officer" in e.body
    assert f"/employer/referrals/{r.pk}" in e.body
    for m in (y, e):
        assert "strong candidate" not in m.body
        assert YOUTH_MAIL not in m.body


def test_no_portal_accounts_falls_back_to_records(
    officer, youth, opp, django_capture_on_commit_callbacks
):
    EmployerContact.objects.create(employer=opp.employer, name="Other", email="ops@acme.example")
    EmployerContact.objects.create(
        employer=opp.employer, name="Boss", email="boss@acme.example", is_primary=True
    )
    with django_capture_on_commit_callbacks(execute=True):
        _refer(officer, youth, opp)

    [y] = _to(YOUTH_MAIL)
    assert "/me/opportunities/" not in y.body
    assert "Ask your officer for an invitation" in y.body
    [e] = _to("boss@acme.example")  # the primary contact only, and no portal link
    assert "/employer/referrals/" not in e.body
    assert not _to("ops@acme.example")


def test_a_member_without_referral_access_is_not_e_mailed(
    make_user, officer, youth, opp, django_capture_on_commit_callbacks
):
    user = make_user("nobody")
    EmployerMember.objects.create(user=user, employer=opp.employer, full_name="No Role")
    with django_capture_on_commit_callbacks(execute=True):
        _refer(officer, youth, opp)
    assert not _to(user.email)


def test_drafts_and_rolled_back_changes_send_nothing(
    officer, youth, opp, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp, submit=False)
        with pytest.raises(RuntimeError), transaction.atomic():
            services.transition(actor=officer, referral=r, to=Referral.SUBMITTED)
            raise RuntimeError("rolled back")
    assert mail.outbox == []

    with django_capture_on_commit_callbacks(execute=True):
        services.transition(actor=officer, referral=r, to=Referral.SUBMITTED)
    assert [m.subject for m in _to(YOUTH_MAIL)] == ["You were referred to an opportunity"]


def test_interview_steps_e_mail_the_youth(
    make_user, officer, youth, opp, django_capture_on_commit_callbacks
):
    hr = _member(make_user, opp)
    r = _refer(officer, youth, opp)
    at = timezone.now() + timedelta(days=3)
    with django_capture_on_commit_callbacks(execute=True):
        services.transition(
            actor=officer, referral=r, to=Referral.INTERVIEW, note="staff: ask about gaps"
        )
        services.set_interview(
            actor=officer, referral=r, at=at, place="Acme gate B", note="Bring your ID"
        )

    subjects = [m.subject for m in _to(YOUTH_MAIL)]
    assert subjects == ["You are invited to an interview", "Your interview details"]
    details = _to(YOUTH_MAIL)[1].body
    assert "Where: Acme gate B" in details
    assert "Note: Bring your ID" in details
    assert all("ask about gaps" not in m.body for m in mail.outbox)
    assert all("Bring your ID" not in m.body for m in _to(hr.email))  # the youth's details only


def test_staff_moves_tell_the_employer(
    make_user, officer, youth, opp, django_capture_on_commit_callbacks
):
    from apps.notifications.models import Notification

    hr = _member(make_user, opp)
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp)
    mail.outbox.clear()
    Notification.objects.filter(recipient=hr).update(read_at=timezone.now())
    with django_capture_on_commit_callbacks(execute=True):
        services.transition(
            actor=officer, referral=r, to=Referral.UNDER_REVIEW, note="staff: call HR"
        )
        services.transition(actor=officer, referral=r, to=Referral.INTERVIEW)

    sent = _to(hr.email)
    assert [m.subject for m in sent] == ["Referral update: Security Officer"] * 2
    assert "John Mwangi Kamau for Security Officer: invited to an interview" in sent[1].body
    assert f"/employer/referrals/{r.pk}" in sent[1].body
    assert all("call HR" not in m.body for m in sent)
    # Both moves share one unread bell item, showing the latest step.
    [n] = Notification.objects.filter(recipient=hr, read_at__isnull=True)
    assert n.title == "John Mwangi Kamau for Security Officer: invited to an interview"
    assert n.link == f"/employer/referrals/{r.pk}"


def test_the_company_s_own_moves_are_not_echoed_back(
    make_user, officer, youth, opp, django_capture_on_commit_callbacks
):
    from apps.notifications.models import Notification

    hr = _member(make_user, opp)
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp)
    mail.outbox.clear()
    Notification.objects.filter(recipient=hr).delete()
    with django_capture_on_commit_callbacks(execute=True):
        services.move_own_referral(
            actor=hr, employer_id=opp.employer_id, pk=r.pk, to=Referral.INTERVIEW, people={}
        )

    assert not _to(hr.email)
    assert not Notification.objects.filter(recipient=hr).exists()
    assert [m.subject for m in _to(YOUTH_MAIL)] == ["You are invited to an interview"]


def test_staff_moves_skip_companies_without_portal_users(
    officer, youth, opp, django_capture_on_commit_callbacks
):
    EmployerContact.objects.create(
        employer=opp.employer, name="Boss", email="boss@acme.example", is_primary=True
    )
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp)
        services.transition(actor=officer, referral=r, to=Referral.INTERVIEW)
    assert [m.subject for m in _to("boss@acme.example")] == [
        "New candidate referred: Security Officer"
    ]


def test_a_mail_outage_never_blocks_the_referral(
    officer, youth, opp, monkeypatch, django_capture_on_commit_callbacks
):
    def broken(**kw):
        raise OSError("smtp down")

    monkeypatch.setattr(email_service, "send", broken)
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp)
    assert Referral.objects.get(pk=r.pk).stage == Referral.SUBMITTED


def test_the_employer_gets_a_bell_notice_too(
    make_user, officer, youth, opp, django_capture_on_commit_callbacks
):
    from apps.notifications.models import Notification

    hr = _member(make_user, opp)
    admin = make_user("boss", "Administrator")
    with django_capture_on_commit_callbacks(execute=True):
        r = _refer(officer, youth, opp)

    [n] = Notification.objects.filter(recipient=hr)
    assert n.title == "New candidate: John Mwangi Kamau referred to Security Officer"
    assert n.link == f"/employer/referrals/{r.pk}"
    # Staff never get this one: it links to a page only the company can open.
    assert not Notification.objects.filter(recipient=admin, kind="employer_referral").exists()


def test_the_bell_notice_survives_a_mail_outage(
    make_user, officer, youth, opp, monkeypatch, django_capture_on_commit_callbacks
):
    from apps.notifications.models import Notification

    hr = _member(make_user, opp)

    def broken(**kw):
        raise OSError("smtp down")

    monkeypatch.setattr(email_service, "send", broken)
    with django_capture_on_commit_callbacks(execute=True):
        _refer(officer, youth, opp)
    assert Notification.objects.filter(recipient=hr, kind="employer_referral").exists()
