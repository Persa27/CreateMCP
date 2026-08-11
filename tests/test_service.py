"""Contracts for the MonitorGuard application service."""

from uuid import UUID

import pytest
from monitor_guard.cli import run_cli_command
from monitor_guard.discovery import DiscoveryResult
from monitor_guard.mcp_server import run_mcp_tool
from monitor_guard.models import Check, Job, JobsData, PlanData
from monitor_guard.service import MonitorGuardService


def _job(job_id: str = "backup") -> Job:
    return Job(
        id=job_id,
        kind="cron",
        scope="user",
        owner="alice",
        source="crontab",
        schedule="0 * * * *",
        command_redacted="[REDACTED_COMMAND]",
        enabled=True,
        parse_status="ok",
    )


@pytest.fixture
def service(tmp_path: object) -> MonitorGuardService:
    return MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([], []),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "test.db",  # type: ignore[operator]
        config={"healthchecks": {"api_url": "https://healthchecks.io", "api_key_env": "TEST_KEY"}},
        run_id_factory=lambda: UUID("00000000-0000-4000-8000-000000000001"),
    )


def test_discover_jobs_returns_free_jobs_payload(service: MonitorGuardService) -> None:
    """Removing the discovery-to-JobsData mapping must fail this test."""
    result = service.discover_jobs(scope="user")

    assert result.status == "complete"
    assert result.exit_code == 0
    assert isinstance(result.data, JobsData)
    assert result.data.kind == "jobs"


def test_discover_jobs_marks_partial_scan_incomplete(tmp_path: object) -> None:
    """Removing the incomplete diagnostic branch must fail this test."""
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([], ["systemd unavailable"]),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = service.discover_jobs()

    assert (result.status, result.exit_code, result.incomplete_reasons) == (
        "incomplete",
        3,
        ["systemd unavailable"],
    )


def test_find_unmonitored_returns_action_plan_and_policy_exit_code(tmp_path: object) -> None:
    """Removing analysis findings or policy exit code must fail this test."""
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = service.find_unmonitored(policy={})

    assert result.status == "policy_violation"
    assert result.exit_code == 1
    assert isinstance(result.data, PlanData)
    assert result.data.items == [
        {"job_id": "backup", "operation": "create_check", "schedule": "0 * * * *", "grace_seconds": 3600}
    ]


def test_create_missing_check_dry_run_never_calls_write_adapter(tmp_path: object) -> None:
    """Adding an HTTP write to the dry-run branch must fail this test."""
    writes: list[str] = []
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [],
        healthchecks_create_adapter=lambda *_args, **_kwargs: writes.append("write"),
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = service.create_missing_check(job_ids=["backup"], apply=False)

    assert result.status == "complete"
    assert result.exit_code == 0
    assert result.data.items == [
        {"job_id": "backup", "operation": "create_check", "schedule": "0 * * * *", "grace_seconds": 3600}
    ]
    assert writes == []


def test_status_prioritizes_incomplete_over_policy_violation(tmp_path: object) -> None:
    """Changing exit-code priority from 3 over 1 must fail this test."""
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], ["cron unavailable"]),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = service.status()

    assert result.status == "incomplete"
    assert result.exit_code == 3


def test_list_checks_returns_checks_payload(service: MonitorGuardService) -> None:
    """Removing the checks response adapter must fail this test."""
    result = service.list_checks()

    assert result.status == "complete"
    assert result.exit_code == 0
    assert result.data.kind == "checks"


def test_cli_and_mcp_dispatch_the_same_service_result(service: MonitorGuardService) -> None:
    """Replacing either injected service with a new instance must fail this test."""
    cli_result = run_cli_command(service, "discover_jobs", scope="user")
    mcp_result = run_mcp_tool(service, "discover_jobs", scope="user")

    assert cli_result == mcp_result


def test_apply_executes_write_only_for_requested_unmonitored_job(tmp_path: object) -> None:
    """Removing the explicit apply branch or its tag guard must fail this test."""
    writes: list[str] = []

    class ProLicense:
        def require_pro(self) -> None:
            return None

    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [
            Check(
                id="already-monitored",
                name="backup",
                schedule="0 * * * *",
                grace_seconds=3600,
                status="up",
                last_ping_at=None,
                tags=["monitorguard:other"],
            )
        ],
        healthchecks_create_adapter=lambda job, **_kwargs: writes.append(job.id),
        license_service=ProLicense(),
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = service.create_missing_check(job_ids=["backup"], apply=True)

    assert result.status == "complete"
    assert writes == ["backup"]


@pytest.mark.parametrize("adapter", [run_cli_command, run_mcp_tool])
def test_public_adapters_never_return_exception_text(
    tmp_path: object, adapter: object
) -> None:
    """Replacing the public error diagnostic with raw exception text must fail this test."""
    secret = "review-secret-should-not-be-output"
    service = MonitorGuardService(
        discovery_adapter=lambda **_: (_ for _ in ()).throw(RuntimeError(secret)),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = adapter(service, "discover_jobs")  # type: ignore[operator]

    assert result.status == "error"
    assert result.exit_code == 2
    assert result.incomplete_reasons == ["MonitorGuard operation failed"]
    assert secret not in result.model_dump_json()


@pytest.mark.parametrize(
    ("discovered", "job_id"),
    [
        (DiscoveryResult([_job()], ["system cron unavailable"]), "backup"),
        (DiscoveryResult([_job("unknown").model_copy(update={"parse_status": "unknown"})], []), "unknown"),
    ],
)
def test_apply_blocks_unreliable_discovery_without_writes(
    tmp_path: object, discovered: DiscoveryResult, job_id: str
) -> None:
    """Removing either apply safety gate must fail this test."""
    writes: list[str] = []
    service = MonitorGuardService(
        discovery_adapter=lambda **_: discovered,
        healthchecks_adapter=lambda **_: [],
        healthchecks_create_adapter=lambda job, **_kwargs: writes.append(job.id),
        db_path=tmp_path / "test.db",  # type: ignore[operator]
    )

    result = service.create_missing_check(job_ids=[job_id], apply=True)

    assert result.status == "error"
    assert result.exit_code == 2
    assert writes == []
