from datetime import date

from apps.api import access

from . import services


def lines(user):
    if not access.has_permission(user, "placements.view"):
        return []
    c = services.queue(user, mine=True, today=date.today())["counts"]
    return [
        ("{n} follow-up overdue", "{n} follow-ups overdue", c.get("followups_overdue", 0)),
        (
            "{n} referral waiting on you",
            "{n} referrals waiting on you",
            c.get("referrals_waiting", 0),
        ),
    ]
