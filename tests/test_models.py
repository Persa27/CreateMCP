from uuid import uuid4

import pytest
from guard_core.models import Finding, NormalizedResource, RunResult
from monitor_guard.models import Check, EmptyData, Job, JobsData, PlanData, PlanItem, StatusData
from pydantic import ValidationError


def test_run_result_retains_complete_response_data() -> None:
    """A completed response must preserve the product-facing envelope fields."""
    run = RunResult(
        schema_version="1.0.0",
        run_id=uuid4(),
        status="complete",
        incomplete_reasons=[],
        data=EmptyData(),
        findings=[],
        exit_code=0,
    )

    assert run.status == "complete"
    assert run.data.kind == "empty"


def test_finding_rejects_an_unknown_severity() -> None:
    """An unsupported severity would make policy outputs incompatible with clients."""
    with pytest.raises(ValidationError):
        Finding(
            finding_key="job:daily-backup",
            occurrence_id="snapshot-1",
            type="unmonitored",
            severity="critical",
            resource_id="daily-backup",
            stable_evidence={"schedule": "0 2 * * *"},
            remediation="Create a check.",
        )


def test_run_result_is_immutable() -> None:
    """Changing a result after evaluation could desynchronise its rendered reports."""
    result = RunResult(
        schema_version="1.0.0",
        run_id=uuid4(),
        status="complete",
        incomplete_reasons=[],
        data=EmptyData(),
        findings=[],
        exit_code=0,
    )

    with pytest.raises(ValidationError):
        result.status = "error"


def test_normalized_resource_preserves_product_agnostic_payload() -> None:
    resource = NormalizedResource(
        resource_id="timer:daily-backup",
        resource_kind="job",
        payload={"schedule": "daily"},
    )

    assert resource.payload == {"schedule": "daily"}


def test_monitor_guard_response_models_have_discriminating_kinds() -> None:
    job = Job(
        id="cron:daily-backup",
        kind="cron",
        scope="user",
        owner="alice",
        source="crontab",
        schedule="0 2 * * *",
        command_redacted="/usr/local/bin/backup",
        enabled=True,
        parse_status="ok",
    )
    check = Check(
        id="check-1",
        name="daily-backup",
        schedule="0 2 * * *",
        grace_seconds=3600,
        status="up",
        last_ping_at=None,
        tags=[],
    )
    plan = PlanData(
        items=[PlanItem(job_id=job.id, operation="create_check", schedule=job.schedule, grace_seconds=3600)]
    )

    assert JobsData(jobs=[job]).kind == "jobs"
    assert check.name == "daily-backup"
    assert StatusData(discovered=1, monitored=0, unmonitored=1, unknown=0, incomplete=0).kind == "status"
    assert plan.kind == "plan"
