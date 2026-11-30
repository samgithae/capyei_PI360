"""NEW-006: the course code clash report (006a), the reversible relax step, then global code
uniqueness and merging two copies of the same course (D-071)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.configuration import services
from apps.configuration.models import Course, Project

pytestmark = pytest.mark.django_db


@pytest.fixture
def two_projects(db):
    a = Project.objects.create(code="SYN-A", name="Synthetic A")
    b = Project.objects.create(code="SYN-B", name="Synthetic B")
    return a, b


def test_a_code_names_one_course_across_projects(two_projects):
    a, b = two_projects
    Course.objects.create(project=a, code="HOSP", name="Hospitality")
    with pytest.raises(IntegrityError), transaction.atomic():
        Course.objects.create(project=b, code="hosp", name="Hospitality again")
    assert services.course_code_clashes() == []


def test_the_report_has_nothing_to_say_once_codes_are_unique(two_projects):
    out = StringIO()
    call_command("course_code_report", "--check", stdout=out)
    assert "No course code" in out.getvalue()


def _two_offerings(a, b):
    from apps.configuration.models import Cohort, CohortCourse, County, TrainingInstitution

    inst = TrainingInstitution.objects.create(
        code="I1", name="Centre", kind="vtc", county=County.objects.get(code="01")
    )
    keep = Course.objects.create(project=a, code="HOSP", name="Hospitality")
    drop = Course.objects.create(project=b, code="HOSP-B", name="Hospitality")
    cohort = Cohort.objects.create(
        project=b, institution=inst, code="C1", name="Cohort", intake_year=2025, batch_no=1
    )
    link = CohortCourse.objects.create(cohort=cohort, course=drop)
    return keep, drop, link


def test_merging_moves_the_offerings_and_removes_the_duplicate(two_projects):
    keep, drop, link = _two_offerings(*two_projects)
    out = services.merge_courses(actor=None, keep_id=keep.pk, drop_id=drop.pk, reason="Same")
    assert out["offerings_moved"] == 1
    link.refresh_from_db()
    assert link.course_id == keep.pk
    assert not Course.objects.filter(pk=drop.pk).exists()


def test_merging_needs_a_reason_and_the_same_name(two_projects):
    keep, drop, _ = _two_offerings(*two_projects)
    with pytest.raises(services.ConfigError):
        services.merge_courses(actor=None, keep_id=keep.pk, drop_id=drop.pk, reason="")
    Course.objects.filter(pk=drop.pk).update(name="Other", name_normalised="other")
    with pytest.raises(services.ConfigError):
        services.merge_courses(actor=None, keep_id=keep.pk, drop_id=drop.pk, reason="x")


def test_courses_are_found_by_code_whatever_the_project(two_projects):
    a, b = two_projects
    course = Course.objects.create(project=a, code="HOSP", name="Hospitality")
    assert services._find_course(b, "hosp") == course


def _settle():
    """Postgres refuses ALTER TABLE while deferred foreign-key checks are pending in the test's
    transaction, so run them now."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_migration_keeps_every_course_and_its_project_and_reverses():
    before = [("configuration", "0013_seed_outcome_lists")]
    after = [("configuration", "0014_course_relax_project")]
    executor = MigrationExecutor(connection)
    executor.migrate(before)
    old = executor.loader.project_state(before).apps
    Project_, Course_ = (
        old.get_model("configuration", "Project"),
        old.get_model("configuration", "Course"),
    )
    a = Project_.objects.create(code="MIG-A", name="A", name_normalised="a")
    b = Project_.objects.create(code="MIG-B", name="B", name_normalised="b")
    Course_.objects.create(project=a, code="X", name="X", name_normalised="x")
    Course_.objects.create(project=b, code="X", name="X", name_normalised="x")
    n = Course_.objects.count()
    _settle()

    executor = MigrationExecutor(connection)
    executor.migrate(after)
    new = executor.loader.project_state(after).apps.get_model("configuration", "Course")
    assert new.objects.count() == n
    assert all(c.legacy_project_id == c.project_id for c in new.objects.all())

    # Simulate a later step that detaches a course, then go back: it gets its project back.
    c = new.objects.first()
    pid = c.project_id
    new.objects.filter(pk=c.pk).update(project=None)
    _settle()
    executor = MigrationExecutor(connection)
    executor.migrate(before)
    back = executor.loader.project_state(before).apps.get_model("configuration", "Course")
    assert back.objects.count() == n and back.objects.get(pk=c.pk).project_id == pid

    # Codes must be unique before the last step will run (migration 0016 refuses clashes).
    back.objects.filter(code="X").first().delete()
    _settle()
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
