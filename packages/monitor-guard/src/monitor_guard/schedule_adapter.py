"""Parse schedules without executing the jobs they describe."""

import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from croniter import croniter  # type: ignore[import-untyped]

SystemdCommandRunner = Callable[[list[str]], tuple[int, str, str]]


def parse_cron_expression(expr: str) -> dict[str, Any]:
    """Return a stable parse status for a cron expression.

    ``@reboot`` deliberately remains unknown because it has no recurring next
    occurrence and must be surfaced to the product as ``unknown_schedule``.
    """

    status = "ok" if expr != "@reboot" and croniter.is_valid(expr) else "unknown"
    return {"status": status, "expression": expr}


def _systemd_analyze_runner(argv: list[str]) -> tuple[int, str, str]:
    completed = subprocess.run(argv, check=False, capture_output=True, text=True)
    return completed.returncode, completed.stdout, completed.stderr


def _systemd_command(expr: str, count: int = 2) -> list[str]:
    return ["systemd-analyze", "calendar", f"--iterations={count}", expr]


def parse_systemd_calendar(
    expr: str, runner: SystemdCommandRunner = _systemd_analyze_runner
) -> dict[str, Any]:
    """Validate a systemd calendar using systemd's production parser."""

    returncode, stdout, _ = runner(_systemd_command(expr))
    status = "ok" if returncode == 0 and "Normalized form:" in stdout else "unknown"
    return {"status": status, "expression": expr}


def next_occurrences(
    expr: str,
    schedule_type: Literal["cron", "systemd"],
    count: int,
    after: datetime | None = None,
    systemd_runner: SystemdCommandRunner = _systemd_analyze_runner,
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
    returncode, stdout, _ = systemd_runner(_systemd_command(expr, count))
    if returncode != 0:
        raise ValueError("invalid systemd calendar expression")
    occurrences = _parse_systemd_occurrences(stdout)
    if len(occurrences) < count:
        raise ValueError("systemd-analyze output did not include requested occurrences")
    return occurrences[:count]


def _parse_systemd_occurrences(output: str) -> list[datetime]:
    occurrences: list[datetime] = []
    for line in output.splitlines():
        if not (line.startswith("Next elapse:") or line.startswith("Iter. #")):
            continue
        value = line.split(":", maxsplit=1)[1].strip()
        occurrences.append(datetime.strptime(value, "%a %Y-%m-%d %H:%M:%S %Z").replace(tzinfo=UTC))
    return occurrences
