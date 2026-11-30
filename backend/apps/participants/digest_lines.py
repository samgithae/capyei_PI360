from apps.api import access

from .models import DuplicateCandidate, Participant, ParticipantCorrection


def lines(user):
    out = []
    if access.has_permission(user, "participants.edit"):
        n = (
            Participant.objects.visible_to(user)
            .filter(review_state=Participant.REVIEW_NEEDED)
            .count()
        )
        out.append(("{n} youth needs review", "{n} youth need review", n))
    if access.has_permission(user, "duplicates.review"):
        mine = Participant.objects.visible_to(user)
        n = (
            DuplicateCandidate.objects.filter(
                status__in=[DuplicateCandidate.OPEN, DuplicateCandidate.PENDING],
                participant_a__in=mine,
            ).count()
        )
        out.append(("{n} possible duplicate to review", "{n} possible duplicates to review", n))
    if access.has_permission(user, "dataquality.review"):
        n = ParticipantCorrection.objects.filter(
            state=ParticipantCorrection.OPEN,
            participant__in=Participant.objects.visible_to(user, archived=None),
        ).count()
        out.append(("{n} MIS fix waiting", "{n} MIS fixes waiting", n))
    return out
