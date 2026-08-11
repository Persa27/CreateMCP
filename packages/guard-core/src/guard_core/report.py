"""Safe common JSON, Markdown and SARIF renderers."""

import json
from typing import Any, Literal, cast

from guard_core.models import Finding, RunResult

ReportFormat = Literal["json", "markdown", "sarif"]


def render_json(result: RunResult[Any]) -> str:
    """Render the common response envelope as deterministic JSON."""
    return json.dumps(result.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def render_markdown(result: RunResult[Any]) -> str:
    """Render a compact human-readable list of findings."""
    lines = ["# MonitorGuard report", "", f"Status: `{result.status}`", "", "## Findings", ""]
    if not result.findings:
        lines.append("No findings.")
    else:
        lines.extend(
            f"- **{finding.severity.upper()}** `{finding.type}` ({finding.resource_id}) — {finding.remediation}"
            for finding in result.findings
        )
    return "\n".join(lines) + "\n"


def _sarif_level(finding: Finding) -> Literal["error", "warning", "note"]:
    levels = {"high": "error", "medium": "warning", "low": "note"}
    return cast(Literal["error", "warning", "note"], levels[finding.severity])


def render_sarif(result: RunResult[Any]) -> str:
    """Render SARIF 2.1.0 without serialising unredacted input data."""
    document = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "MonitorGuard", "rules": []}},
                "results": [
                    {
                        "ruleId": finding.type,
                        "level": _sarif_level(finding),
                        "message": {"text": finding.remediation},
                        "partialFingerprints": {"monitorGuardFindingKey": finding.finding_key},
                        "properties": {
                            "occurrence_id": finding.occurrence_id,
                            "resource_id": finding.resource_id,
                            "severity": finding.severity,
                        },
                    }
                    for finding in result.findings
                ],
            }
        ],
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def render(result: RunResult[Any], format: ReportFormat) -> str:
    """Render a result in one of the supported portable report formats."""
    renderers = {"json": render_json, "markdown": render_markdown, "sarif": render_sarif}
    return renderers[format](result)
