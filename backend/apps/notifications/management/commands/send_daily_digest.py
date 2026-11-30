from django.core.management.base import BaseCommand

from apps.notifications import digest


class Command(BaseCommand):
    help = "Send the daily summary (counts only). Weekdays only unless --force. Safe to re-run."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="send on a weekend too")

    def handle(self, *args, **opts):
        self.stdout.write(str(digest.send_all(force=opts["force"])))
