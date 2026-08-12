"""Application service shared by the CLI and MCP adapters."""

import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from guard_core.diff import compare
from guard_core.models import Finding, RunResult

from monitor_guard.analysis import find_orphaned as analyse_orphaned
from monitor_guard.analysis import find_unmonitored as analyse_unmonitored
from monitor_guard.discovery import DiscoveryResult, discover_jobs
from monitor_guard.healthchecks import HealthchecksAdapter, HealthchecksAuthenticationError, HealthchecksTransportError
from monitor_guard.license_service import ProEntitlementRequiredError
from monitor_guard.models import (
    ApplyData,
    ChecksData,
    DiffData,
    EmptyData,
    GraceData,
    HistoryData,
    JobsData,
    PlanData,
    PlanItem,
    SnapshotData,
    StatusData,
)
from monitor_guard.snapshot_adapter import capture_monitor_snapshot

RunIdFactory = Callable[[], UUID]
DiscoveryAdapter = Callable[..., DiscoveryResult]
ChecksAdapter = Callable[..., list[Any]]
CreateCheckAdapter = Callable[..., Any]
_LOGGER = logging.getLogger(__name__)


class MonitorGuardService:
    """Coordinate local discovery, Healthchecks and stable response envelopes."""

    def __init__(
        self,
        discovery_adapter: DiscoveryAdapter = discover_jobs,
        healthchecks_adapter: ChecksAdapter | None = None,
        healthchecks_create_adapter: CreateCheckAdapter | None = None,
        license_service: Any | None = None,
        db_path: str | Path | None = None,
        config: dict[str, Any] | None = None,
        run_id_factory: RunIdFactory = uuid4,
        history_service: Any | None = None,
        grace_service: Any | None = None,
        apply_service: Any | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._discover = discovery_adapter
        self._list_checks_adapter = healthchecks_adapter
        self._create_check = healthchecks_create_adapter
        self._license_service = license_service
        self._db_path = Path(db_path) if db_path is not None else None
        self._config = config or {}
        self._run_id_factory = run_id_factory
        self._history_service = history_service
        self._grace_service = grace_service
        self._apply_service = apply_service
        self._clock = clock or (lambda: datetime.now(UTC))
        self._snapshots: dict[str, Any] = {}

    def discover_jobs(self, scope: str | None = None, source_filters: list[str] | None = None) -> RunResult[Any]:
        try:
            discovered = self._discover(scope=scope, source_filters=source_filters)
            return self._result(
                data=JobsData(jobs=discovered.jobs),
                incomplete_reasons=discovered.incomplete_reasons,
            )
        except Exception as error:
            return self._error_result(error)

    def list_checks(self, project_filters: list[str] | None = None) -> RunResult[Any]:
        try:
            checks = self._checks(project_filters=project_filters)
            return self._result(data=ChecksData(checks=checks))
        except Exception as error:
            return self._error_result(error)

    def find_unmonitored(self, policy: dict[str, Any]) -> RunResult[Any]:
        try:
            discovered = self._discover(scope=None, source_filters=None)
            checks = self._checks(project_filters=None)
            findings = analyse_unmonitored(discovered.jobs, checks, policy, snapshot_id=str(self._run_id_factory()))
            return self._result(
                data=self._plan_data(discovered.jobs, findings),
                findings=findings,
                incomplete_reasons=discovered.incomplete_reasons,
            )
        except Exception as error:
            return self._error_result(error)

    def status(self, scope: str | None = None) -> RunResult[Any]:
        try:
            discovered = self._discover(scope=scope, source_filters=None)
            checks = self._checks(project_filters=None)
            findings = analyse_unmonitored(discovered.jobs, checks, {}, snapshot_id=str(self._run_id_factory()))
            unknown = sum(job.parse_status == "unknown" for job in discovered.jobs)
            return self._result(
                data=StatusData(
                    discovered=len(discovered.jobs),
                    monitored=len(discovered.jobs) - len(findings),
                    unmonitored=sum(finding.type == "unmonitored" for finding in findings),
                    unknown=unknown,
                    incomplete=len(discovered.incomplete_reasons),
                ),
                findings=findings,
                incomplete_reasons=discovered.incomplete_reasons,
            )
        except Exception as error:
            return self._error_result(error)

    def snapshot(self, label: str) -> RunResult[Any]:
        try:
            self._require_pro()
            if self._history_service is None:
                raise RuntimeError("history service is not configured")
            discovered = self._discover(scope=None, source_filters=None)
            checks = self._checks(project_filters=None)
            snapshot = capture_monitor_snapshot(
                jobs=discovered.jobs,
                checks=checks,
                label=label,
                captured_at=self._clock(),
                completeness="incomplete" if discovered.incomplete_reasons else "complete",
            )
            run_id = self._run_id_factory()
            self._history_service.cleanup_old(90)
            self._history_service.save_snapshot(snapshot, str(run_id))
            self._history_service.save_event(
                "snapshot",
                {"snapshot_id": snapshot.id, "content_hash": snapshot.content_hash},
                occurred_at=self._clock(),
            )
            return self._result(
                data=SnapshotData(snapshot_id=snapshot.id, content_hash=snapshot.content_hash),
                incomplete_reasons=discovered.incomplete_reasons,
            )
        except Exception as error:
            return self._error_result(error)

    def diff(self, from_id: str, to_id: str) -> RunResult[Any]:
        try:
            self._require_pro()
            if self._history_service is None:
                raise RuntimeError("history service is not configured")
            before = self._history_service.get_snapshot(from_id)
            after = self._history_service.get_snapshot(to_id)
            difference = compare(before, after)
            return self._result(
                data=DiffData(
                    from_snapshot_id=difference.from_snapshot_id,
                    to_snapshot_id=difference.to_snapshot_id,
                    added=difference.added,
                    changed=difference.changed,
                    removed=difference.removed,
                )
            )
        except Exception as error:
            return self._error_result(error)

    def find_orphaned(self, policy: dict[str, Any]) -> RunResult[Any]:
        try:
            self._require_pro()
            discovered = self._discover(scope=None, source_filters=None)
            findings = analyse_orphaned(
                discovered.jobs, self._checks(project_filters=None), policy, snapshot_id=str(self._run_id_factory())
            )
            return self._result(
                data=EmptyData(), findings=findings, incomplete_reasons=discovered.incomplete_reasons
            )
        except Exception as error:
            return self._error_result(error)

    def create_missing_check(self, job_ids: list[str], apply: bool = False) -> RunResult[Any]:
        try:
            discovered = self._discover(scope=None, source_filters=None)
            jobs = {job.id: job for job in discovered.jobs}
            unknown_ids = sorted(set(job_ids) - set(jobs))
            if unknown_ids:
                raise ValueError(f"unknown job ids: {unknown_ids}")
            selected_ids = list(dict.fromkeys(job_ids))
            plan = self._plan_data([jobs[job_id] for job_id in selected_ids], [])
            if apply:
                if discovered.incomplete_reasons:
                    raise RuntimeError("apply requires a complete discovery result")
                if any(jobs[job_id].parse_status != "ok" for job_id in selected_ids):
                    raise RuntimeError("apply requires parseable schedules")
                self._require_pro()
                if self._apply_service is not None:
                    outcome = self._apply_service.create_missing_check(
                        [jobs[job_id] for job_id in selected_ids], apply=True, grace_seconds=3600
                    )
                    data = ApplyData(
                        apply=True,
                        planned=len(selected_ids),
                        created=int(outcome["created"]),
                        skipped=len(outcome["skipped"]),
                    )
                    result = self._result(data=data)
                    if self._history_service is not None:
                        self._history_service.save_event(
                            "apply", result.model_dump(mode="json"), occurred_at=self._clock()
                        )
                    return result
                if self._create_check is None:
                    raise RuntimeError("healthchecks_create_adapter is required for apply")
                existing_tags = {tag for check in self._checks(project_filters=None) for tag in check.tags}
                for job_id in selected_ids:
                    if f"monitorguard:{job_id}" not in existing_tags:
                        self._create_check(jobs[job_id], grace_seconds=3600)
            return self._result(data=plan, incomplete_reasons=discovered.incomplete_reasons)
        except Exception as error:
            return self._error_result(error)

    def history(self, since: str | None = None, limit: int = 100) -> RunResult[Any]:
        try:
            if self._history_service is None:
                raise RuntimeError("history service is not configured")
            return self._result(data=HistoryData(events=self._history_service.list(since=since, limit=limit)))
        except Exception as error:
            return self._error_result(error)

    def suggest_grace(self, job_id: str, multiplier: float) -> RunResult[Any]:
        try:
            self._require_pro()
            if self._grace_service is None:
                raise RuntimeError("grace service is not configured")
            jobs = {job.id: job for job in self._discover(scope=None, source_filters=None).jobs}
            job = jobs[job_id]
            proposal = self._grace_service.suggest(job, multiplier=multiplier, after=self._clock())
            return self._result(
                data=GraceData(
                    job_id=job_id,
                    interval_seconds=proposal["interval_seconds"],
                    grace_seconds=proposal["grace_seconds"],
                    rationale="next two UTC occurrences × multiplier",
                )
            )
        except Exception as error:
            return self._error_result(error)

    def ci_gate(self, policy: dict[str, Any], report_format: str | None = None) -> RunResult[Any]:
        try:
            self._require_pro()
            result = self.find_unmonitored(policy)
            return result if result.status != "complete" else result.model_copy(update={"exit_code": 0})
        except Exception as error:
            return self._error_result(error)

    def _checks(self, project_filters: list[str] | None) -> list[Any]:
        if self._list_checks_adapter is not None:
            return self._list_checks_adapter(project_filters=project_filters)
        healthchecks = cast(dict[str, Any], self._config.get("healthchecks", {}))
        api_key_env = str(healthchecks.get("api_key_env", "HEALTHCHECKS_API_KEY"))
        api_key = os.environ[api_key_env]
        return HealthchecksAdapter(
            str(healthchecks.get("api_url", "https://healthchecks.io")), api_key, api_key_env=api_key_env
        ).list_checks()

    def _plan_data(self, jobs: list[Any], findings: list[Finding]) -> PlanData:
        by_id = {job.id: job for job in jobs}
        selected_ids = [finding.resource_id for finding in findings if finding.type == "unmonitored"]
        if not findings:
            selected_ids = [job.id for job in jobs]
        return PlanData(
            items=[
                PlanItem(
                    job_id=job_id,
                    operation="create_check",
                    schedule=by_id[job_id].schedule,
                    grace_seconds=3600,
                ).model_dump(mode="json")
                for job_id in selected_ids
            ]
        )

    def _delegate(self, method: str, **arguments: Any) -> RunResult[Any]:
        service = self._history_service if method == "history" else self._grace_service
        if service is None:
            return self._error_result(RuntimeError(f"{method} service is not configured"))
        try:
            result = service(**arguments)
            if not isinstance(result, RunResult):
                raise TypeError(f"{method} service returned an invalid result")
            return result
        except Exception as error:
            return self._error_result(error)

    def _require_pro(self) -> None:
        if self._license_service is None:
            raise ProEntitlementRequiredError("an active Pro entitlement is required")
        require_pro = getattr(self._license_service, "require_pro", None)
        if require_pro is None:
            raise RuntimeError("license service does not support Pro entitlement checks")
        require_pro()

    def _result(
        self, data: Any, findings: list[Finding] | None = None, incomplete_reasons: list[str] | None = None
    ) -> RunResult[Any]:
        reasons = incomplete_reasons or []
        result_findings = findings or []
        if reasons:
            status: Literal["complete", "policy_violation", "incomplete"] = "incomplete"
            exit_code = 3
        elif result_findings:
            status = "policy_violation"
            exit_code = 1
        else:
            status = "complete"
            exit_code = 0
        return RunResult(
            schema_version="1.0.0",
            run_id=self._run_id_factory(),
            status=status,
            incomplete_reasons=reasons,
            data=data,
            findings=result_findings,
            exit_code=exit_code,
        )

    def _error_result(self, error: Exception) -> RunResult[Any]:
        _LOGGER.debug("MonitorGuard operation failed: %s", type(error).__name__)
        return RunResult(
            schema_version="1.0.0",
            run_id=self._run_id_factory(),
            status="error",
            incomplete_reasons=[self._public_error_reason(error)],
            data=EmptyData(),
            findings=[],
            exit_code=2,
        )

    @staticmethod
    def _public_error_reason(error: Exception) -> str:
        """Map internal errors to a small public allow-list without message text."""
        if isinstance(error, HealthchecksAuthenticationError):
            return "Healthchecks authentication failed"
        if isinstance(error, HealthchecksTransportError):
            return "Healthchecks service is unavailable"
        if isinstance(error, (KeyError, ValueError)):
            return "MonitorGuard input or configuration is invalid"
        return "MonitorGuard operation failed"
