import time
from datetime import datetime

from django.core.management import call_command
from django.core.management.base import BaseCommand

from apps.notifications import schedule


class Command(BaseCommand):
    help = "Run the daily jobs at their Nairobi times (05:30 housekeeping, 06:00 digest)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="check once and exit")

    def handle(self, *args, **opts):
        done: set = set()
        while True:
            now = datetime.now(schedule.TZ)
            for name, argv in schedule.due(now, done):
                try:
                    call_command(name, *argv)
                except Exception as exc:  # one failing job must not stop the others
                    self.stderr.write(f"{name} failed: {exc}")
                done.add((now.date(), name))
            done = {d for d in done if d[0] == now.date()}
            if opts["once"]:
                return
            time.sleep(60)
