from abc import ABC, abstractmethod
from datetime import datetime


class ClockPort(ABC):
    """Source of 'now'. Injected so time-dependent logic (token expiry,
    rotation) is deterministic under test (see FakeClock)."""

    @abstractmethod
    def now(self) -> datetime:
        """Return the current timezone-aware UTC time."""
        pass
