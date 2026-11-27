"""Read an administrator-set value (a rule setting) without importing apps.intelligence.

Domain modules may not depend on intelligence (AI-A3), so intelligence registers a reader at
start-up, the same way identity registers access. Until one is registered, ``get`` returns the
caller's fallback, which should be the cautious value."""

from __future__ import annotations

from collections.abc import Callable

_reader: Callable[[str], int] | None = None


def register(reader: Callable[[str], int]) -> None:
    global _reader
    _reader = reader


def get(key: str, fallback: int) -> int:
    return _reader(key) if _reader else fallback
