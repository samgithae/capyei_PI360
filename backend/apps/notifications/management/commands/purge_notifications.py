from django.core.management.base import BaseCommand

from apps.notifications import services


class Command(BaseCommand):
    help = "Delete notifications older than 30 days (run daily; idempotent)."

    def handle(self, *args, **options):
        self.stdout.write(f"deleted {services.purge()} notifications")
