from uuid import uuid4

import pytest
from guard_core.diff import ResourceRef
from guard_core.models import Finding, NormalizedResource, RunResult
from monitor_guard.models import (
    ApplyData,
    Check,
    ChecksData,
    DiffData,
    EmptyData,
    GraceData,
    HistoryData,
    Job,
    JobsData,
    PlanData,
    PlanItem,
    SnapshotData,
    StatusData,
)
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


def test_run_result_rejects_field_reassignment() -> None:
    """Changing a result's envelope after evaluation could desynchronise reports."""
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


def test_monitor_guard_response_payloads_round_trip_with_discriminating_kinds() -> None:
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
    plan_item = PlanItem(job_id=job.id, operation="create_check", schedule=job.schedule, grace_seconds=3600)
    payloads = [
        JobsData(jobs=[job]),
        ChecksData(checks=[check]),
        StatusData(discovered=1, monitored=0, unmonitored=1, unknown=0, incomplete=0),
        PlanData(items=[plan_item.model_dump(mode="json")]),
        EmptyData(),
        SnapshotData(snapshot_id="snapshot-1", content_hash="a" * 64),
        DiffData(
            from_snapshot_id="snapshot-1",
            to_snapshot_id="snapshot-2",
            added=[ResourceRef(resource_kind="scheduled_job", resource_id="new")],
            changed=[ResourceRef(resource_kind="scheduled_job", resource_id="changed")],
            removed=[ResourceRef(resource_kind="scheduled_job", resource_id="removed")],
        ),
        HistoryData(events=[{"event": "snapshot"}]),
        GraceData(job_id=job.id, interval_seconds=86400, grace_seconds=3600, rationale="daily schedule"),
        ApplyData(apply=True, planned=1, created=1, skipped=0),
    ]

    for payload in payloads:
        dumped = payload.model_dump(mode="json")
        assert dumped["kind"] == payload.kind
        assert type(payload).model_validate(dumped) == payload

    plan = PlanData(items=[plan_item.model_dump(mode="json")])
    assert plan.items == [
        {
            "job_id": "cron:daily-backup",
            "operation": "create_check",
            "schedule": "0 2 * * *",
            "grace_seconds": 3600,
        }
    ]
