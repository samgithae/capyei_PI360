from apps.api import access

from .models import Participant


def lines(user):
    if not access.has_permission(user, "participants.edit"):
        return []
    n = Participant.objects.visible_to(user).filter(review_state=Participant.REVIEW_NEEDED).count()
    return [("{n} youth needs review", "{n} youth need review", n)]
