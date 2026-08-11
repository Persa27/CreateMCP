"""MonitorGuard-specific discovery and response payloads."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Job(BaseModel):
    """A discovered cron or systemd timer job."""

    model_config = ConfigDict(frozen=True)

    id: str
    kind: Literal["cron", "systemd"]
    scope: Literal["user", "system"]
    owner: str
    source: str
    schedule: str
    command_redacted: str
    enabled: bool
    parse_status: Literal["ok", "unknown"]


class Check(BaseModel):
    """A Healthchecks monitoring check."""

    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    schedule: str
    grace_seconds: int
    status: str
    last_ping_at: str | None
    tags: list[str]


class JobsData(BaseModel):
    """Response data for discovered jobs."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["jobs"] = "jobs"
    jobs: list[Job]


class ChecksData(BaseModel):
    """Response data for Healthchecks checks."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["checks"] = "checks"
    checks: list[Check]


class StatusData(BaseModel):
    """Aggregate monitoring-status counters."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["status"] = "status"
    discovered: int
    monitored: int
    unmonitored: int
    unknown: int
    incomplete: int


class PlanItem(BaseModel):
    """A proposed, non-destructive Healthchecks operation."""

    model_config = ConfigDict(frozen=True)

    job_id: str
    operation: Literal["create_check"]
    schedule: str
    grace_seconds: int


class PlanData(BaseModel):
    """Response data for a proposed change plan."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["plan"] = "plan"
    items: list[PlanItem]


class EmptyData(BaseModel):
    """Response data used where no product payload is needed."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["empty"] = "empty"
