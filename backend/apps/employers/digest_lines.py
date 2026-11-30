from datetime import date, timedelta

from apps.api import access

from .models import EmployerReview, Opportunity

SOON_DAYS = 7


def lines(user):
    out = []
    if access.has_permission(user, "employers.review"):
        n = EmployerReview.objects.filter(status=EmployerReview.OPEN).count()
        out.append(("{n} employer review waiting", "{n} employer reviews waiting", n))
    if access.has_permission(user, "employers.edit"):
        today = date.today()
        n = Opportunity.objects.filter(
            status=Opportunity.OPEN,
            closing_date__gte=today,
            closing_date__lte=today + timedelta(days=SOON_DAYS),
        ).count()
        out.append(
            (
                "{n} opportunity closes within a week",
                "{n} opportunities close within a week",
                n,
            )
        )
    return out
