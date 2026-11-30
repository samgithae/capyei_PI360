from django.apps import AppConfig


class CaseworkConfig(AppConfig):
    name = "apps.casework"
    label = "casework"
    verbose_name = "Case management"

    def ready(self):
        # NEW-077: the merge in participants asks this coordinator for the conflicts it cannot
        # see itself (placements, referrals, portal accounts).
        from apps.participants import services as participants

        from . import merge_checks

        participants.add_check(merge_checks.check)

        from apps.placements import services as placements

        from . import services

        # D-079: an exit rating, from staff or the youth, counts as youth feedback on the employer.
        placements.exit_feedback_recorded.connect(
            services.share_exit_rating, dispatch_uid="casework.share_exit_rating"
        )

        # D-073 (revised): once a youth is placed, "open for opportunities" starts off; the youth
        # turns it back on themselves.
        placements.work_started.connect(
            services.close_availability_on_placement,
            dispatch_uid="casework.close_availability_on_placement",
        )

        from apps.api import digest

        from . import digest_lines

        digest.register(digest_lines.lines)
