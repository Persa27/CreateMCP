"""Read Linux scheduler metadata through injectable command runners."""

import hashlib
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

from monitor_guard.models import Job
from monitor_guard.schedule_adapter import parse_cron_expression


@dataclass(frozen=True)
class CommandResult:
    """The minimum process result required by scheduler sources."""

    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class SourceReadResult:
    """Jobs read from one source plus non-fatal coverage gaps."""

    jobs: list[Job]
    incomplete_reasons: list[str]


class JobSource(Protocol):
    """A read-only job source."""

    def read(self, scope: str | None) -> SourceReadResult:
        """Read jobs in an optional scope."""


Runner = Callable[[list[str]], CommandResult]


def subprocess_runner(argv: list[str]) -> CommandResult:
    """Run a read-only scheduler inspection command."""

    completed = subprocess.run(argv, check=False, capture_output=True, text=True)
    return CommandResult(completed.returncode, completed.stdout, completed.stderr)


def _job_id(kind: str, scope: str, owner: str, source: str, logical_key: str) -> str:
    material = f"{kind}|{scope}|{owner}|{source}|{logical_key}".encode()
    return hashlib.sha256(material).hexdigest()


def parse_cron_text(text: str, *, scope: Literal["user", "system"], owner: str, source: str) -> list[Job]:
    """Convert user crontab lines to opaque, redacted job records."""

    jobs: list[Job] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        first_token = line.split(maxsplit=1)[0]
        if "=" in first_token:
            continue
        if first_token.startswith("@"):
            fields = line.split(maxsplit=1)
            if len(fields) < 2:
                continue
            schedule, command = fields
        else:
            fields = line.split(maxsplit=5)
            if len(fields) < 6:
                continue
            schedule, command = " ".join(fields[:5]), fields[5]
        logical_key = hashlib.sha256(command.encode()).hexdigest()
        jobs.append(
            Job(
                id=_job_id("cron", scope, owner, source, logical_key),
                kind="cron",
                scope=scope,
                owner=owner,
                source=source,
                schedule=schedule,
                command_redacted="[REDACTED_COMMAND]",
                enabled=True,
                parse_status=parse_cron_expression(schedule)["status"],
            )
        )
    return jobs


class CronJobSource:
    """Discover the invoking user's crontab without executing its commands."""

    def __init__(self, runner: Runner, owner: str = "current-user") -> None:
        self._runner = runner
        self._owner = owner

    def read(self, scope: str | None) -> SourceReadResult:
        results: list[SourceReadResult] = []
        if scope in (None, "user"):
            results.append(self._read_user())
        if scope in (None, "system"):
            results.extend((self._read_system_file("/etc/crontab"), self._read_system_directory()))
        return _combine_reads(results)

    def _read_user(self) -> SourceReadResult:
        result = self._runner(["crontab", "-l"])
        if result.returncode == 0:
            jobs = parse_cron_text(result.stdout, scope="user", owner=self._owner, source="user_crontab")
            return SourceReadResult(jobs, [])
        if result.returncode == 1 and "no crontab" in result.stderr.lower():
            return SourceReadResult([], [])
        return SourceReadResult([], [f"user_crontab: {result.stderr.strip() or 'read failed'}"])

    def _read_system_file(self, path: str) -> SourceReadResult:
        result = self._runner(["cat", path])
        if result.returncode != 0:
            return SourceReadResult([], [f"system_cron:{path}: {result.stderr.strip() or 'read failed'}"])
        return SourceReadResult(parse_system_cron_text(result.stdout, source=path), [])

    def _read_system_directory(self) -> SourceReadResult:
        result = self._runner(["find", "/etc/cron.d", "-maxdepth", "1", "-type", "f", "-exec", "cat", "{}", "+"])
        if result.returncode != 0:
            return SourceReadResult([], [f"system_cron:/etc/cron.d: {result.stderr.strip() or 'read failed'}"])
        return SourceReadResult(parse_system_cron_text(result.stdout, source="/etc/cron.d"), [])


class SystemdTimerSource:
    """Discover systemd timer units for user or system scope."""

    def __init__(self, runner: Runner) -> None:
        self._runner = runner

    def read(self, scope: str | None) -> SourceReadResult:
        if scope is None:
            selected_scopes: list[Literal["user", "system"]] = ["user", "system"]
        else:
            selected_scopes = ["user"] if scope == "user" else ["system"]
        return _combine_reads([self._read_selected(selected) for selected in selected_scopes])

    def _read_selected(self, selected: Literal["user", "system"]) -> SourceReadResult:
        argv = ["systemctl", "list-timers", "--all", "--no-legend", "--plain"]
        if selected == "user":
            argv.insert(1, "--user")
        result = self._runner(argv)
        if result.returncode != 0:
            reason = result.stderr.strip() or "read failed"
            return SourceReadResult([], [f"systemd_{selected}: {reason}"])

        jobs: list[Job] = []
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) < 2:
                continue
            unit = fields[-2]
            enablement = self._runner(["systemctl", *( ["--user"] if selected == "user" else []), "is-enabled", unit])
            if enablement.returncode != 0 and enablement.stderr.strip():
                return SourceReadResult([], [f"systemd_{selected}: {unit} enablement: {enablement.stderr.strip()}"])
            jobs.append(
                Job(
                    id=_job_id("systemd", selected, selected, unit, unit),
                    kind="systemd",
                    scope=selected,
                    owner=selected,
                    source=unit,
                    schedule="unknown",
                    command_redacted="[REDACTED_COMMAND]",
                    enabled=enablement.returncode == 0 and enablement.stdout.strip().startswith("enabled"),
                    parse_status="unknown",
                )
            )
        return SourceReadResult(jobs, [])


@dataclass(frozen=True)
class DiscoveryResult:
    """The combined, stable result of reading selected job sources."""

    jobs: list[Job]
    incomplete_reasons: list[str]


def build_default_sources(runner: Runner = subprocess_runner) -> dict[str, JobSource]:
    """Construct the production source set, retaining runner injection for tests."""

    return {"cron": CronJobSource(runner), "systemd": SystemdTimerSource(runner)}


def discover_jobs(
    *,
    scope: str | None = None,
    source_filters: list[str] | None = None,
    sources: Mapping[str, JobSource] | None = None,
) -> DiscoveryResult:
    """Aggregate requested sources and preserve incomplete-scan diagnostics."""

    resolved_sources = dict(sources or build_default_sources())
    selected = source_filters or ["cron", "systemd"]
    unknown = set(selected) - set(resolved_sources)
    if unknown:
        raise ValueError(f"unknown sources: {sorted(unknown)}")
    reads = [resolved_sources[name].read(scope) for name in selected]
    jobs = sorted((job for read in reads for job in read.jobs), key=lambda job: (job.kind, job.id))
    incomplete_reasons = [reason for read in reads for reason in read.incomplete_reasons]
    return DiscoveryResult(jobs, incomplete_reasons)


def parse_system_cron_text(text: str, *, source: str) -> list[Job]:
    jobs: list[Job] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" in line.split(maxsplit=1)[0]:
            continue
        fields = line.split(maxsplit=6)
        if len(fields) < 7:
            continue
        schedule, owner, command = " ".join(fields[:5]), fields[5], fields[6]
        logical_key = hashlib.sha256(command.encode()).hexdigest()
        jobs.append(
            Job(
                id=_job_id("cron", "system", owner, source, logical_key),
                kind="cron",
                scope="system",
                owner=owner,
                source=source,
                schedule=schedule,
                command_redacted="[REDACTED_COMMAND]",
                enabled=True,
                parse_status=parse_cron_expression(schedule)["status"],
            )
        )
    return jobs


def _combine_reads(reads: list[SourceReadResult]) -> SourceReadResult:
    return SourceReadResult(
        [job for read in reads for job in read.jobs],
        [reason for read in reads for reason in read.incomplete_reasons],
    )
