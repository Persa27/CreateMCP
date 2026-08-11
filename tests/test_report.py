"""Public report rendering contracts."""

from uuid import UUID

import jsonschema
from guard_core.models import Finding, RunResult
from monitor_guard.models import EmptyData
from monitor_guard.report import render_markdown, render_sarif


def _result() -> RunResult[EmptyData]:
    return RunResult(
        schema_version="1.0.0",
        run_id=UUID("00000000-0000-4000-8000-000000000001"),
        status="policy_violation",
        incomplete_reasons=[],
        data=EmptyData(),
        findings=[
            Finding(
                finding_key="key",
                occurrence_id="occurrence",
                type="unmonitored",
                severity="high",
                resource_id="backup",
                stable_evidence={},
                remediation="Create a Healthchecks check",
            )
        ],
        exit_code=1,
    )


def test_markdown_includes_finding_summary() -> None:
    """Removing the finding line from Markdown must fail this test."""
    report = render_markdown(_result())

    assert "# MonitorGuard Report" in report
    assert "**unmonitored** (high): backup" in report


def test_sarif_is_schema_valid_and_contains_sanitized_finding() -> None:
    """Changing SARIF version or dropping remediation must fail this test."""
    report = render_sarif(_result())

    jsonschema.validate(report, {"type": "object", "required": ["$schema", "version", "runs"]})
    assert report["version"] == "2.1.0"
    assert report["runs"][0]["results"] == [
        {"ruleId": "unmonitored", "level": "error", "message": {"text": "Create a Healthchecks check"}}
    ]
