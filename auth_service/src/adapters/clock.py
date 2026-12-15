from datetime import UTC, datetime

from auth_service.src.domain.ports.clock_port import ClockPort


class SystemClock(ClockPort):
    def now(self) -> datetime:
        return datetime.now(UTC)
