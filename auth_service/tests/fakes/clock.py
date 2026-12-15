from datetime import UTC, datetime, timedelta

from auth_service.src.domain.ports.clock_port import ClockPort


class FakeClock(ClockPort):
    """Deterministic clock for tests. Time only advances when told to."""

    def __init__(self, start: datetime | None = None):
        self._now = start or datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: int) -> None:
        self._now = self._now + timedelta(seconds=seconds)
