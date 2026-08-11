"""Product-neutral rule evaluation."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from guard_core.models import Finding, NormalizedResource
from guard_core.severity import rank

PolicyRule = Callable[[NormalizedResource], list[Finding]]


@dataclass(frozen=True)
class Policy:
    """Rules and optional finding-type severity overrides."""

    rules: tuple[PolicyRule, ...] = ()
    severity_overrides: Mapping[str, str] = field(default_factory=dict)

    def rules_for(self, resource: NormalizedResource) -> list[Finding]:
        """Evaluate every rule for one product-neutral resource."""
        return [finding for rule in self.rules for finding in rule(resource)]


def evaluate(resources: list[NormalizedResource], policy: Policy) -> list[Finding]:
    """Return all findings and apply the policy's severity overrides."""
    findings = [finding for resource in resources for finding in policy.rules_for(resource)]
    return [finding.model_copy(update={"severity": rank(finding, policy)}) for finding in findings]
