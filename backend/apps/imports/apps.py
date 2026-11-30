from django.apps import AppConfig


class ImportsConfig(AppConfig):
    name = "apps.imports"
    label = "imports"
    verbose_name = "Import & reconciliation"

    def ready(self):
        from apps.api import digest

        from . import digest_lines

        digest.register(digest_lines.lines)
