from django.core.management.base import BaseCommand

from apps.casework import services


class Command(BaseCommand):
    help = (
        "Add the youth-feedback entry for exit ratings given before they fed employer "
        "indicators. Dry run unless --apply is given. Prints counts only."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Make the changes.")

    def handle(self, *args, **opts):
        r = services.backfill_exit_ratings(apply=opts["apply"])
        verb = "Added" if r["applied"] else "Would add"
        self.stdout.write(
            f"{verb} {r['to_add']} entries; {r['skipped']} already there or unlinked."
        )
