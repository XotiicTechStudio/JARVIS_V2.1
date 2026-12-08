from datetime import UTC, datetime


def utcnow() -> datetime:
    """Naive UTC timestamp (what SQLite stores and returns)."""
    return datetime.now(UTC).replace(tzinfo=None)
