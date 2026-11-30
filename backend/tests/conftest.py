import pytest
from django.contrib.auth.models import User

from apps.identity import services


@pytest.fixture
def make_user(db):
    """make_user("amina", "Placement officer") -> a user holding that shipped role."""
    services.ensure_default_roles()

    def _make(username, role=None, **kw):
        user = User.objects.create_user(
            username, f"{username}@example.org", "a-long-test-password", **kw
        )
        if role:
            from apps.identity.models import Role

            services.assign_role(actor=None, user=user, role=Role.objects.get(name=role))
        return user

    return _make


@pytest.fixture(autouse=True)
def _production_mfa_rule(settings):
    """Dev runs (DJANGO_DEBUG=1) switch MFA off for convenience; tests check the real rule."""
    settings.AUTH_MFA_ROLES = ["Administrator"]


@pytest.fixture(autouse=True)
def _fresh_throttle_counters():
    """Throttle counts live in the cache, and user ids repeat from test to test, so without this a
    long run slowly spends one user's 600-a-minute allowance and later tests get 429."""
    from django.core.cache import cache

    cache.clear()


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "audit_truncate: the test switches the audit TRUNCATE trigger off for its flush"
    )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item, nextitem):
    """Turn the audit TRUNCATE trigger back on after a test that had to switch it off."""
    yield
    if item.get_closest_marker("audit_truncate"):
        from django.db import connection

        with item.funcargs["django_db_blocker"].unblock(), connection.cursor() as c:
            c.execute("ALTER TABLE audit_auditevent ENABLE TRIGGER audit_no_truncate")
