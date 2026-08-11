"""Deterministic monitoring analysis over locally discovered jobs and checks."""

import hashlib
from collections.abc import Mapping
from typing import Any, Literal, cast

from guard_core.canonical import canonical_json
from guard_core.models import Finding, NormalizedResource
from guard_core.policy import Policy, evaluate
from guard_core.severity import Severity, rank

from monitor_guard.models import Check, Job


def _finding_key(finding_type: str, resource_id: str, evidence: dict[str, Any]) -> str:
    encoded = f"{finding_type}|{resource_id}|{canonical_json(evidence)}".encode()
    return hashlib.sha256(encoded).hexdigest()


def _occurrence_id(finding_key: str, snapshot_id: str) -> str:
    return hashlib.sha256(f"{finding_key}|{snapshot_id}".encode()).hexdigest()


def _job_resource(job: Job) -> NormalizedResource:
    return NormalizedResource(
        resource_id=job.id,
        resource_kind="monitor_job",
        payload={"kind": job.kind, "schedule": job.schedule, "parse_status": job.parse_status},
    )


def _check_resource(check: Check) -> NormalizedResource:
    return NormalizedResource(
        resource_id=check.id,
        resource_kind="monitor_check",
        payload={"name": check.name, "schedule": check.schedule, "tags": sorted(check.tags)},
    )


def _candidate_checks(job: Job, checks: list[Check]) -> tuple[list[Check], list[Check]]:
    tag = f"monitorguard:{job.id}"
    tagged = [check for check in checks if tag in check.tags]
    fallback = [
        check
        for check in checks
        if not any(candidate_tag.startswith("monitorguard:") for candidate_tag in check.tags)
        and check.name.strip() == job.id.strip()
        and check.schedule == job.schedule
    ]
    return tagged, fallback


def _selected_check(job: Job, checks: list[Check]) -> Check | None:
    tagged, fallback = _candidate_checks(job, checks)
    if tagged:
        return tagged[0] if len(tagged) == 1 else None
    return fallback[0] if len(fallback) == 1 else None


def match_by_tag(jobs: list[Job], checks: list[Check]) -> dict[str, str]:
    """Map jobs only when their explicit MonitorGuard tag has one candidate."""
    result: dict[str, str] = {}
    for job in jobs:
        tagged, _ = _candidate_checks(job, checks)
        if len(tagged) == 1:
            result[job.id] = tagged[0].id
    return result


def match_by_name_schedule(jobs: list[Job], checks: list[Check]) -> dict[str, str]:
    """Map jobs by a unique normalised name and exact schedule fallback."""
    result: dict[str, str] = {}
    for job in jobs:
        tagged, fallback = _candidate_checks(job, checks)
        if not tagged and len(fallback) == 1:
            result[job.id] = fallback[0].id
    return result


def _valid_severity(value: object, default: Severity) -> Severity:
    return cast(Severity, value) if value in {"low", "medium", "high"} else default


def _policy(policy: Mapping[str, object]) -> Policy:
    return Policy(
        severity_overrides={
            "unmonitored": _valid_severity(policy.get("unmonitored_severity"), "medium"),
            "orphaned": _valid_severity(policy.get("orphaned_severity"), "medium"),
            "unknown_schedule": _valid_severity(policy.get("unknown_schedule_severity"), "medium"),
            "ambiguous_match": _valid_severity(policy.get("ambiguous_match_severity"), "medium"),
        }
    )


def _create_finding(
    *,
    resource: NormalizedResource,
    finding_type: Literal["unmonitored", "orphaned", "unknown_schedule", "ambiguous_match"],
    evidence: dict[str, Any],
    remediation: str,
    policy: Policy,
    snapshot_id: str,
) -> Finding:
    key = _finding_key(finding_type, resource.resource_id, evidence)
    base = Finding(
        finding_key=key,
        occurrence_id=_occurrence_id(key, snapshot_id),
        type=finding_type,
        severity="medium",
        resource_id=resource.resource_id,
        stable_evidence=evidence,
        remediation=remediation,
    )
    evaluated = evaluate([resource], Policy(rules=(lambda _: [base],), severity_overrides=policy.severity_overrides))[0]
    return evaluated.model_copy(update={"severity": rank(evaluated, policy)})


def find_unmonitored(
    jobs: list[Job], checks: list[Check], policy: Mapping[str, object], snapshot_id: str = "current"
) -> list[Finding]:
    """Return unknown, ambiguous, and unmonitored job findings without mutation."""
    core_policy = _policy(policy)
    findings: list[Finding] = []
    for job in jobs:
        resource = _job_resource(job)
        if job.parse_status == "unknown":
            findings.append(
                _create_finding(
                    resource=resource,
                    finding_type="unknown_schedule",
                    evidence={"job_id": job.id, "schedule": job.schedule},
                    remediation="Review the schedule syntax; automatic apply is disabled",
                    policy=core_policy,
                    snapshot_id=snapshot_id,
                )
            )
            continue
        tagged, fallback = _candidate_checks(job, checks)
        candidates = tagged if tagged else fallback
        if len(candidates) > 1:
            findings.append(
                _create_finding(
                    resource=resource,
                    finding_type="ambiguous_match",
                    evidence={"candidate_ids": sorted(check.id for check in candidates)},
                    remediation="Choose one Healthchecks mapping before apply",
                    policy=core_policy,
                    snapshot_id=snapshot_id,
                )
            )
        elif _selected_check(job, checks) is None:
            findings.append(
                _create_finding(
                    resource=resource,
                    finding_type="unmonitored",
                    evidence={"job_id": job.id, "schedule": job.schedule},
                    remediation=f"Create Healthchecks check for job {job.id}",
                    policy=core_policy,
                    snapshot_id=snapshot_id,
                )
            )
    return findings


def find_orphaned(
    jobs: list[Job], checks: list[Check], policy: Mapping[str, object], snapshot_id: str = "current"
) -> list[Finding]:
    """Return checks that have no unique local job mapping."""
    core_policy = _policy(policy)
    mapped = {match.id for job in jobs if (match := _selected_check(job, checks)) is not None}
    findings: list[Finding] = []
    for check in checks:
        if check.id in mapped:
            continue
        resource = _check_resource(check)
        findings.append(
            _create_finding(
                resource=resource,
                finding_type="orphaned",
                evidence={"check_id": check.id, "name": check.name},
                remediation=f"Remove or map Healthchecks check {check.id}",
                policy=core_policy,
                snapshot_id=snapshot_id,
            )
        )
    return findings
