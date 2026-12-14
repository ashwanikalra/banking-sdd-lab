"""The current time, in one place so that tests can control it (standard E3)."""

from datetime import UTC, datetime


def utc_now() -> datetime:
    return datetime.now(UTC)
