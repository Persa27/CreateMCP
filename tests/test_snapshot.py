"""Behavioural tests for product-independent snapshot capture."""

import inspect
from datetime import UTC, datetime
from pathlib import Path

import pytest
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
    assert snapshot.resources == tuple(resources)
    assert snapshot.content_hash == "sha256:6bbbddb44762d8fd38ea38be0e31b31a2b6beaa96d99e1c7021744fb35873ad6"
    assert snapshot.completeness == "complete"


def test_snapshot_capture_has_no_monitor_guard_runtime_dependency() -> None:
    """Adding a product import would prevent LockGuard from reusing the core service."""
    source = Path(inspect.getsourcefile(capture)).read_text(encoding="utf-8")

    assert "monitor_guard" not in source
    assert capture.__annotations__["resources"] == list[NormalizedResource]


def test_capture_defensively_freezes_resources_and_nested_payloads() -> None:
    """Mutating discovery data after capture must not rewrite historical state."""
    resources = [
        NormalizedResource(
            resource_id="daily-backup",
            resource_kind="scheduled_job",
            payload={"schedule": {"minute": "0"}},
        )
    ]
    snapshot = capture(resources, "baseline", datetime(2026, 8, 10, tzinfo=UTC), "complete")
    original_hash = snapshot.content_hash

    resources.append(
        NormalizedResource(resource_id="weekly-backup", resource_kind="scheduled_job", payload={"schedule": "weekly"})
    )
    resources[0].payload["schedule"]["minute"] = "30"

    assert len(snapshot.resources) == 1
    assert snapshot.resources[0].payload == {"schedule": {"minute": "0"}}
    assert snapshot.content_hash == original_hash
    with pytest.raises((AttributeError, TypeError)):
        snapshot.resources.append(resources[0])
    with pytest.raises(TypeError):
        snapshot.resources[0].payload["schedule"]["minute"] = "30"


def test_capture_canonicalizes_equivalent_resource_collection_order() -> None:
    """Discovery enumeration order must not create a spurious history change."""
    first = NormalizedResource(resource_id="a", resource_kind="scheduled_job", payload={"schedule": "hourly"})
    second = NormalizedResource(resource_id="b", resource_kind="healthcheck", payload={"schedule": "daily"})
    captured_at = datetime(2026, 8, 10, tzinfo=UTC)

    left = capture([first, second], "baseline", captured_at, "complete")
    right = capture([second, first], "baseline", captured_at, "complete")

    assert left.content_hash == right.content_hash
    assert left.resources == right.resources
    assert left.model_dump(mode="json")["resources"] == right.model_dump(mode="json")["resources"]
