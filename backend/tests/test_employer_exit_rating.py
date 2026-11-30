"""D-079/NEW-027: a youth's exit rating counts as youth feedback about the employer, rating only."""

import pytest

from apps.employers import services as employers
from apps.employers.models import Employer, EmployerFeedback


@pytest.mark.django_db
def test_exit_rating_is_added_once_and_without_the_comment(make_user):
    actor = make_user("amina", "Placement officer")
    e = Employer.objects.create(name="Acme Ltd")
    import datetime
    import uuid

    pid = uuid.uuid4()
    day = datetime.date.today()
    row = employers.add_exit_rating(
        actor=actor, employer_id=e.pk, placement_id=pid, rating=2, given_on=day
    )
    assert row.party == "youth" and row.source == "exit_form" and row.rating == 2 and row.note == ""
    assert (
        employers.add_exit_rating(
            actor=actor, employer_id=e.pk, placement_id=pid, rating=2, given_on=day
        )
        is None
    )
    assert EmployerFeedback.objects.filter(employer=e).count() == 1


@pytest.mark.django_db
def test_an_unlinked_employer_is_skipped(make_user):
    import datetime
    import uuid

    assert (
        employers.add_exit_rating(
            actor=make_user("amina", "Placement officer"),
            employer_id=None,
            placement_id=uuid.uuid4(),
            rating=4,
            given_on=datetime.date.today(),
        )
        is None
    )
