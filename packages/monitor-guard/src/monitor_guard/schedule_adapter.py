"""Parse schedules without executing the jobs they describe."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from croniter import croniter  # type: ignore[import-untyped]

SystemdOccurrenceRunner = Callable[[str, int, datetime], list[datetime]]


def parse_cron_expression(expr: str) -> dict[str, Any]:
    """Return a stable parse status for a cron expression.

    ``@reboot`` deliberately remains unknown because it has no recurring next
    occurrence and must be surfaced to the product as ``unknown_schedule``.
    """

    status = "ok" if not expr.startswith("@") and croniter.is_valid(expr) else "unknown"
    return {"status": status, "expression": expr}


def parse_systemd_calendar(expr: str) -> dict[str, Any]:
    """Return a conservative parse status for a systemd calendar expression."""

    fields = expr.split()
    has_time = any(":" in field and any(character.isdigit() for character in field) for field in fields)
    has_date_or_day = any("*" in field or "-" in field or field[:3].isalpha() for field in fields)
    status = "ok" if bool(expr.strip()) and has_time and has_date_or_day else "unknown"
    return {"status": status, "expression": expr}


def next_occurrences(
    expr: str,
    schedule_type: Literal["cron", "systemd"],
    count: int,
    after: datetime | None = None,
    systemd_runner: SystemdOccurrenceRunner | None = None,
) -> list[datetime]:
    """Return future UTC occurrences using croniter or an injected systemd adapter."""

    base = after or datetime.now(UTC)
    if base.tzinfo is None:
        raise ValueError("after must be timezone-aware")
    if count < 1:
        raise ValueError("count must be positive")
    if schedule_type == "cron":
        if parse_cron_expression(expr)["status"] != "ok":
            raise ValueError("invalid cron expression")
        iterator = croniter(expr, base)
        return [iterator.get_next(datetime).astimezone(UTC) for _ in range(count)]
    if systemd_runner is None:
        raise ValueError("systemd_runner is required for systemd schedules")
    return [occurrence.astimezone(UTC) for occurrence in systemd_runner(expr, count, base)]
