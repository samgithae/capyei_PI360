from django.apps import AppConfig


class PortalConfig(AppConfig):
    name = "apps.portal"
    label = "portal"
    verbose_name = "Youth portal"

    def ready(self):
        from apps.api import digest

        from . import digest_lines, referral_mail

        digest.register(digest_lines.lines)
        referral_mail.connect()
