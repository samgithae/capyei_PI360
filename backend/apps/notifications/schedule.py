"""When the daily jobs run (Africa/Nairobi). 05:30 housekeeping, 06:00 the digest. A job runs
once the clock has passed its time and it has not yet run that day; every job is idempotent, so
a restart that repeats one is harmless. The digest command itself skips Saturday and Sunday."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Africa/Nairobi")

JOBS = [  # (time of day, management command, arguments)
    (time(5, 30), "expire_opportunities", []),
    (time(5, 30), "check_employer_reviews", []),
    (time(5, 30), "purge_notifications", []),
    (time(5, 30), "verify_audit_chain", []),
    (time(6, 0), "send_daily_digest", []),
]


def due(now: datetime, done: set[tuple[date, str]]) -> list[tuple[str, list]]:
    """Jobs whose time has passed today and that are not in ``done``."""
    local = now.astimezone(TZ)
    return [
        (name, args)
        for at, name, args in JOBS
        if local.time() >= at and (local.date(), name) not in done
    ]
