"""MonitorGuard adapters for product-independent Core snapshots."""

from datetime import datetime
from typing import Literal

from guard_core.models import NormalizedResource
from guard_core.snapshot import Snapshot, capture

from monitor_guard.models import Check, Job


def capture_monitor_snapshot(
    *,
    jobs: list[Job],
    checks: list[Check],
    label: str,
    captured_at: datetime,
    completeness: Literal["complete", "incomplete"],
) -> Snapshot:
    """Normalise MonitorGuard resources and capture one immutable Core snapshot."""
    resources = [
        NormalizedResource(
            resource_id=job.id,
            resource_kind="scheduled_job",
            payload=job.model_dump(mode="json"),
        )
        for job in jobs
    ]
    resources.extend(
        NormalizedResource(
            resource_id=check.id,
            resource_kind="healthcheck",
            payload=check.model_dump(mode="json"),
        )
        for check in checks
    )
    return capture(resources, label, captured_at, completeness)
