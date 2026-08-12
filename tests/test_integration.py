from uuid import UUID

import jsonschema
from guard_core.models import Finding, RunResult
from monitor_guard.cli import run_cli_command
from monitor_guard.discovery import DiscoveryResult
from monitor_guard.mcp_server import run_mcp_tool
from monitor_guard.report import render_markdown, render_sarif
from monitor_guard.service import MonitorGuardService


def test_cli_and_mcp_have_deeply_equal_unmonitored_result() -> None:
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([], []),
        healthchecks_adapter=lambda **_: [],
        run_id_factory=lambda: UUID("00000000-0000-4000-8000-000000000001"),
    )

    cli = run_cli_command(service, "find_unmonitored", policy={})
    mcp = run_mcp_tool(service, "find_unmonitored", policy={})

    assert cli.model_dump(mode="json") == mcp.model_dump(mode="json")


def test_report_media_never_contains_secret_canary() -> None:
    secret = "hc_sk_canary_123456"
    result = RunResult(
        schema_version="1.0.0", run_id=UUID("00000000-0000-4000-8000-000000000001"), status="policy_violation",
        incomplete_reasons=[], data={"secret": secret}, exit_code=1,
        findings=[Finding(
            finding_key="f", occurrence_id="o", type="unmonitored", severity="high", resource_id="backup",
            remediation="create monitoring check", stable_evidence={},
        )],
    )

    assert secret not in render_markdown(result)
    assert secret not in str(render_sarif(result))


def test_sarif_report_has_required_2_1_structure() -> None:
    result = RunResult(
        schema_version="1.0.0", run_id=UUID("00000000-0000-4000-8000-000000000001"), status="complete",
        incomplete_reasons=[], data={}, findings=[], exit_code=0,
    )
    report = render_sarif(result)

    jsonschema.validate(report, {"type": "object", "required": ["$schema", "version", "runs"]})
    assert report["version"] == "2.1.0"
