"""Tell the staff who look after a youth that something needs them (notifications plan)."""

from apps.api import notify

from .models import Participant


def _name(p: Participant) -> str:
    return (
        " ".join(x for x in (p.given_name, p.family_name) if x) or p.full_name_source or "A youth"
    )


def tell(p: Participant, kind: str, what: str, permission: str, *, once: bool = True) -> None:
    """``what`` completes "<name> ...". The title holds the name and that only."""
    projects = [str(i) for i in p.enrollments.values_list("project_id", flat=True).distinct()]
    notify.notify(
        kind, title=f"{_name(p)} {what}", link=f"/youth/{p.pk}", permission=permission,
        project_ids=projects, group_key=f"{kind}:{p.pk}" if once else "",
    )  # fmt: skip


def clear(participant_ids, kinds) -> None:
    for pid in participant_ids:
        for kind in kinds:
            notify.resolve(f"{kind}:{pid}")
