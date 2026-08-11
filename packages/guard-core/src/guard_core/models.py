"""Product-independent response and finding models."""

from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

DataT = TypeVar("DataT")


class NormalizedResource(BaseModel):
    """A product-neutral resource passed into guard-core services."""

    model_config = ConfigDict(frozen=True)

    resource_id: str
    resource_kind: str
    payload: dict[str, Any]


class Finding(BaseModel):
    """A policy-relevant observation with stable matching evidence."""

    model_config = ConfigDict(frozen=True)

    finding_key: str
    occurrence_id: str
    type: Literal[
        "unmonitored",
        "orphaned",
        "schedule_drift",
        "grace",
        "unknown_schedule",
        "ambiguous_match",
    ]
    severity: Literal["low", "medium", "high"]
    resource_id: str
    stable_evidence: dict[str, Any]
    remediation: str


class RunResult(BaseModel, Generic[DataT]):  # noqa: UP046 - public contract names DataT explicitly.
    """A shallowly frozen envelope returned by every product-facing command."""

    model_config = ConfigDict(frozen=True)

    schema_version: str
    run_id: UUID
    status: Literal["complete", "policy_violation", "incomplete", "error"]
    incomplete_reasons: list[str]
    data: DataT
    findings: list[Finding]
    exit_code: int
