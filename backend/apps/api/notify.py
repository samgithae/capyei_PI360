"""One way for any module to say "someone should know about this", without importing the
notifications module. The notifications module registers the handlers at start-up; until then (and
in tests that do not load it) a call does nothing."""

_handler = None
_resolver = None


def register(handler, resolver=None) -> None:
    global _handler, _resolver
    _handler, _resolver = handler, resolver


def notify(kind: str, *, title: str, link: str, permission: str = "", project_ids=(),
           group_key: str = "", urgent: bool = False, user_ids=(),
           admins: bool = True) -> None:  # fmt: skip
    """``permission`` picks who is told (everyone holding it whose scope covers one of the
    projects, and always the Administrators). ``user_ids`` tells those people instead of everyone
    holding the permission (for example the officer a referral is assigned to).
    ``title`` must hold no more than the youth's name and what happened.
    ``group_key`` keeps one unread item for the same thing. ``admins=False`` leaves the
    Administrators out, for a notice only its recipients can open (an employer portal page)."""
    if _handler is not None:
        _handler(kind, title=title, link=link, permission=permission,
                 project_ids=tuple(project_ids), group_key=group_key, urgent=urgent,
                 user_ids=tuple(user_ids), admins=admins)  # fmt: skip


def resolve(group_key: str) -> None:
    """The work behind a notification is done: it stops showing as unread."""
    if _resolver is not None and group_key:
        _resolver(group_key)
