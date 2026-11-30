from django.core.management.base import BaseCommand, CommandError

from apps.configuration import services
from apps.configuration.models import Course


class Command(BaseCommand):
    help = (
        "NEW-006 step 2. Merge two courses that are the same course (same name) into one, "
        "moving every cohort offering and enrolment. Use course_code_report first."
    )

    def add_arguments(self, parser):
        parser.add_argument("--keep", required=True, help="Code of the course to keep")
        parser.add_argument("--drop", required=True, help="Code of the course to fold in")
        parser.add_argument("--keep-project", help="Project code, when the code is shared")
        parser.add_argument("--drop-project", help="Project code, when the code is shared")
        parser.add_argument("--reason", required=True)

    def _one(self, code, project):
        qs = Course.objects.filter(code__iexact=code)
        if project:
            qs = qs.filter(project__code__iexact=project)
        found = list(qs[:2])
        if len(found) != 1:
            raise CommandError(f"Course {code} {project or ''}: need exactly one match.")
        return found[0]

    def handle(self, *args, **o):
        keep = self._one(o["keep"], o["keep_project"])
        drop = self._one(o["drop"], o["drop_project"])
        try:
            out = services.merge_courses(
                actor=None, keep_id=keep.pk, drop_id=drop.pk, reason=o["reason"]
            )
        except services.ConfigError as e:
            raise CommandError(str(e)) from e
        self.stdout.write(f"Merged. {out['offerings_moved']} offerings moved.")
