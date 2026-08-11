"""Behavioural tests for product-independent snapshot capture."""

import inspect
from datetime import UTC, datetime
from pathlib import Path

from guard_core.models import NormalizedResource
from guard_core.snapshot import capture


def test_capture_creates_a_complete_snapshot_with_canonical_content_hash() -> None:
    """Changing the canonical resource content must change a persisted snapshot hash."""
    resources = [
        NormalizedResource(
            resource_id="abc",
            resource_kind="scheduled_job",
            payload={"schedule": "0 * * * *"},
        )
    ]
    captured_at = datetime(2026, 8, 10, tzinfo=UTC)

    snapshot = capture(resources, "test", captured_at, "complete")

    assert snapshot.schema_version == "1.0.0"
    assert snapshot.captured_at == captured_at
    assert snapshot.label == "test"
    assert snapshot.resources == resources
    assert snapshot.content_hash == "sha256:6bbbddb44762d8fd38ea38be0e31b31a2b6beaa96d99e1c7021744fb35873ad6"
    assert snapshot.completeness == "complete"


def test_snapshot_capture_has_no_monitor_guard_runtime_dependency() -> None:
    """Adding a product import would prevent LockGuard from reusing the core service."""
    source = Path(inspect.getsourcefile(capture)).read_text(encoding="utf-8")

    assert "monitor_guard" not in source
    assert capture.__annotations__["resources"] == list[NormalizedResource]
