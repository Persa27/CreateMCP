"""Contracts for product-independent policy, severity, history and rendering."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from guard_core.history import HistoryEvent, record
from guard_core.models import Finding, NormalizedResource, RunResult
from guard_core.policy import Policy, evaluate
from guard_core.report import render
from guard_core.severity import rank


def _finding(*, severity: str = "medium") -> Finding:
    return Finding(
        finding_key="finding-key",
        occurrence_id="occurrence-id",
        type="unmonitored",
        severity=severity,  # type: ignore[arg-type]
        resource_id="job-1",
        stable_evidence={"job_id": "job-1"},
        remediation="Create a check",
    )


def test_evaluate_returns_findings_emitted_by_real_policy_rule() -> None:
    resource = NormalizedResource(resource_id="job-1", resource_kind="job", payload={})
    policy = Policy(rules=(lambda candidate: [_finding()] if candidate.resource_id == "job-1" else [],))

    assert evaluate([resource], policy) == [_finding()]


def test_rank_applies_type_specific_severity_override() -> None:
    assert rank(_finding(), Policy(severity_overrides={"unmonitored": "high"})) == "high"


def test_record_returns_deep_copy_of_history_event() -> None:
    event = HistoryEvent(
        id=uuid4(),
        occurred_at=datetime(2026, 8, 11, tzinfo=UTC),
        event_type="policy_evaluated",
        run_id=uuid4(),
        result="success",
    )

    stored = record(event)

    assert stored == event
    assert stored is not event


def test_render_sarif_includes_a_result_for_each_finding() -> None:
    result = RunResult(
        schema_version="1.0.0",
        run_id=uuid4(),
        status="policy_violation",
        incomplete_reasons=[],
        data={"kind": "empty"},
        findings=[_finding(severity="high")],
        exit_code=1,
    )

    report = json.loads(render(result, "sarif"))

    assert report["version"] == "2.1.0"
    assert report["runs"][0]["results"] == [
        {
            "level": "error",
            "message": {"text": "Create a check"},
            "partialFingerprints": {"monitorGuardFindingKey": "finding-key"},
            "properties": {"occurrence_id": "occurrence-id", "resource_id": "job-1", "severity": "high"},
            "ruleId": "unmonitored",
        }
    ]
