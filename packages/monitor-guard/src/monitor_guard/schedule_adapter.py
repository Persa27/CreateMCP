"""Parse schedules without executing the jobs they describe."""

import os
import re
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
    environment = dict(os.environ)
    environment["TZ"] = "UTC"
    completed = subprocess.run(argv, check=False, capture_output=True, text=True, env=environment)
    return completed.returncode, completed.stdout, completed.stderr


def _systemd_command(expr: str, count: int = 2, base: datetime | None = None) -> list[str]:
    command = ["systemd-analyze", "calendar"]
    if base is not None:
        base_utc = base.astimezone(UTC)
        command.append(f"--base-time={base_utc.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    return [*command, f"--iterations={count}", expr]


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
    returncode, stdout, _ = systemd_runner(_systemd_command(expr, count, base))
    if returncode != 0:
        raise ValueError("invalid systemd calendar expression")
    occurrences = [occurrence for occurrence in _parse_systemd_occurrences(stdout) if occurrence > base.astimezone(UTC)]
    if len(occurrences) < count:
        raise ValueError("systemd-analyze output did not include requested occurrences")
    return occurrences[:count]


def _parse_systemd_occurrences(output: str) -> list[datetime]:
    occurrences: list[datetime] = []
    pattern = re.compile(
        r"^(?:Next elapse:|Iter\. #\d+:)\s+(?:[A-Za-z]{3}\s+)?"
        r"(?P<stamp>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})"
        r"\s*(?P<zone>Z|UTC|[+-]\d{2}:\d{2})?\s*$"
    )
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not (line.startswith("Next elapse:") or line.startswith("Iter. #")):
            continue
        match = pattern.match(line)
        if match is None:
            raise ValueError("systemd-analyze must emit UTC, Z, or numeric-offset timestamps")
        zone = match.group("zone")
        timestamp = match.group("stamp").replace(" ", "T")
        if zone is None:
            occurrence = datetime.fromisoformat(timestamp).replace(tzinfo=UTC)
        else:
            occurrence = datetime.fromisoformat(f"{timestamp}{'+00:00' if zone in {'Z', 'UTC'} else zone}")
        occurrences.append(occurrence.astimezone(UTC))
    return occurrences
