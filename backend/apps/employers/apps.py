from django.apps import AppConfig


class EmployersConfig(AppConfig):
    name = "apps.employers"
    label = "employers"
    verbose_name = "Employers & opportunities"

    def ready(self):
        from apps.api import digest

        from . import digest_lines

        digest.register(digest_lines.lines)
