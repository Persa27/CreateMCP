"""Consistent severity ranking for findings."""

from typing import Literal, cast

from guard_core.models import Finding

Severity = Literal["low", "medium", "high"]


def rank(finding: Finding, policy: object) -> Severity:
    """Return the type-specific override when it is a valid severity."""
    overrides = getattr(policy, "severity_overrides", {})
    override = overrides.get(finding.type)
    if override in {"low", "medium", "high"}:
        return cast(Severity, override)
    return finding.severity
