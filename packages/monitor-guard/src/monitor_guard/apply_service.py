"""Explicit, idempotent Healthchecks check creation."""

from typing import Any

from monitor_guard.models import Job


class ApplyService:
    """Create only checks absent from a fresh Healthchecks read."""

    def __init__(self, healthchecks: Any) -> None:
        self._healthchecks = healthchecks

    def create_missing_check(self, jobs: list[Job], *, apply: bool, grace_seconds: int) -> dict[str, Any]:
        if not apply:
            return {"created": 0, "skipped": []}
        existing_tags = {
            tag
            for check in self._healthchecks.list_checks()
            for tag in check.tags
            if isinstance(tag, str)
        }
        created = 0
        skipped: list[str] = []
        for job in jobs:
            tag = f"monitorguard:{job.id}"
            if tag in existing_tags:
                skipped.append(job.id)
                continue
            self._healthchecks.create_check(job=job, grace_seconds=grace_seconds, tags=[tag])
            existing_tags.add(tag)
            created += 1
        return {"created": created, "skipped": skipped}
