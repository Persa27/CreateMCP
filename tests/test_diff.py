"""Behavioural tests for product-independent snapshot comparisons."""

from datetime import UTC, datetime

from guard_core.models import NormalizedResource
from guard_core.snapshot import Snapshot, capture


def _snapshot(resources: list[NormalizedResource], label: str) -> Snapshot:
    return capture(resources, label, datetime(2026, 8, 10, tzinfo=UTC), "complete")


def test_compare_detects_added_removed_and_changed_resource_ids() -> None:
    """A comparison reports each resource-id state transition exactly once."""
    from guard_core.diff import compare

    before = _snapshot(
        [
            NormalizedResource(resource_id="a", resource_kind="scheduled_job", payload={"schedule": "0 * * * *"}),
            NormalizedResource(resource_id="b", resource_kind="scheduled_job", payload={"schedule": "30 * * * *"}),
        ],
        "before",
    )
    after = _snapshot(
        [
            NormalizedResource(resource_id="b", resource_kind="scheduled_job", payload={"schedule": "45 * * * *"}),
            NormalizedResource(
                resource_id="c", resource_kind="scheduled_job", payload={"schedule": "Mon *-*-* 00:00:00"}
            ),
        ],
        "after",
    )

    diff = compare(before, after)

    assert diff.from_snapshot_id == before.id
    assert diff.to_snapshot_id == after.id
    assert diff.added == ["c"]
    assert diff.removed == ["a"]
    assert diff.changed == ["b"]


def test_compare_distinguishes_resources_with_the_same_id_but_different_kinds() -> None:
    """A Healthchecks check must not overwrite a job merely because their IDs coincide."""
    from guard_core.diff import compare

    before = _snapshot(
        [NormalizedResource(resource_id="shared", resource_kind="scheduled_job", payload={"schedule": "hourly"})],
        "before",
    )
    after = _snapshot(
        [NormalizedResource(resource_id="shared", resource_kind="healthcheck", payload={"schedule": "hourly"})],
        "after",
    )

    diff = compare(before, after)

    assert diff.added == ["shared"]
    assert diff.removed == ["shared"]
    assert diff.changed == []


def test_compare_uses_resource_content_not_snapshot_metadata_to_detect_changes() -> None:
    """Different capture IDs and labels alone do not represent configuration drift."""
    from guard_core.diff import compare

    resources = [NormalizedResource(resource_id="backup", resource_kind="scheduled_job", payload={"schedule": "daily"})]

    diff = compare(_snapshot(resources, "before"), _snapshot(resources, "after"))

    assert diff.added == []
    assert diff.removed == []
    assert diff.changed == []


def test_compare_details_do_not_expose_unredacted_credentials() -> None:
    """Diff details remain safe to render even when source payloads contain a credential."""
    from guard_core.diff import compare

    secret = "super-secret-token"
    before = _snapshot(
        [
            NormalizedResource(
                resource_id="backup", resource_kind="scheduled_job", payload={"command": f"run --token={secret}"}
            )
        ],
        "before",
    )
    after = _snapshot(
        [
            NormalizedResource(
                resource_id="backup", resource_kind="scheduled_job", payload={"command": "run --token=[REDACTED]"}
            )
        ],
        "after",
    )

    diff = compare(before, after)

    assert secret not in str(diff.details_before)
    assert secret not in str(diff.details_after)
