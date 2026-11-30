from django.apps import AppConfig


class ParticipantsConfig(AppConfig):
    name = "apps.participants"
    label = "participants"
    verbose_name = "Participants"

    def ready(self):
        from apps.api import digest

        from . import digest_lines

        digest.register(digest_lines.lines)
