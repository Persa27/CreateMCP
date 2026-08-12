"""Grace-period proposals derived from future scheduler occurrences."""

from collections.abc import Callable
from datetime import datetime

from monitor_guard.models import Job

Occurrences = Callable[[str, str, int, datetime], list[datetime]]


class GraceService:
    """Calculate grace from the interval between the next two UTC occurrences."""

    def __init__(self, occurrences: Occurrences) -> None:
        self._occurrences = occurrences

    def suggest(self, job: Job, multiplier: float, after: datetime) -> dict[str, int]:
        if job.parse_status != "ok":
            raise ValueError("job schedule is unknown")
        if multiplier <= 0:
            raise ValueError("multiplier must be positive")
        points = self._occurrences(job.schedule, job.kind, 2, after)
        if len(points) != 2:
            raise ValueError("two future occurrences are required")
        interval_seconds = int((points[1] - points[0]).total_seconds())
        if interval_seconds <= 0:
            raise ValueError("future occurrences must be increasing")
        return {
            "interval_seconds": interval_seconds,
            "grace_seconds": int(interval_seconds * multiplier),
        }
