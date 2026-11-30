from django.core.management.base import BaseCommand

from apps.casework import services


class Command(BaseCommand):
    help = (
        "Close 'open for opportunities' for youth placed before it closed on placement "
        "(D-073 revised). Skips anyone who has made a choice. Dry run unless --apply."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Make the changes.")

    def handle(self, *args, **opts):
        r = services.backfill_placed_availability(apply=opts["apply"])
        verb = "Closed" if r["applied"] else "Would close"
        self.stdout.write(f"{verb} {r['to_close']} youth; {r['left_alone']} already chose.")
