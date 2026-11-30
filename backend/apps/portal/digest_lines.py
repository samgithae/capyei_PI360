from apps.api import access

from .models import RegistrationRequest


def lines(user):
    if not access.has_permission(user, "participants.invite"):
        return []
    n = RegistrationRequest.objects.filter(status=RegistrationRequest.REVIEW).count()
    return [("{n} sign-up waiting for review", "{n} sign-ups waiting for review", n)]
