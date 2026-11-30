"""What needs a person, as counts, for the 06:00 digest. Each module registers one provider that
returns ``(singular, plural, n)`` lines for the user it is given (checking the user's own
permissions and scope); the notifications module adds them up without importing any module.
Counts only: a line never names a youth."""

_providers: list = []


def register(provider) -> None:
    if provider not in _providers:
        _providers.append(provider)


def lines_for(user) -> list[str]:
    """Words such as "6 youth need review", for the user, skipping zero counts."""
    out = []
    for provider in _providers:
        for singular, plural, n in provider(user):
            if n:
                out.append((singular if n == 1 else plural).format(n=n))
    return out
