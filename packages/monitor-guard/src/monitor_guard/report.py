"""Public Markdown and SARIF renderers for MonitorGuard results."""

from typing import Any

from guard_core.models import RunResult


def render_markdown(result: RunResult[Any]) -> str:
    """Render a small, stable Markdown result summary."""
    lines = ["# MonitorGuard Report", "", f"Run ID: {result.run_id}", f"Status: {result.status}", ""]
    lines.extend(
        f"- **{finding.type}** ({finding.severity}): {finding.resource_id}" for finding in result.findings
    )
    return "\n".join(lines)


def render_sarif(result: RunResult[Any]) -> dict[str, Any]:
    """Render findings as the SARIF 2.1.0 subset consumed by CI systems."""
    levels = {"high": "error", "medium": "warning", "low": "note"}
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "results": [
                    {
                        "ruleId": finding.type,
                        "level": levels[finding.severity],
                        "message": {"text": finding.remediation},
                    }
                    for finding in result.findings
                ]
            }
        ],
    }
