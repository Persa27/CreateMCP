"""Behavioural tests for product-independent snapshot comparisons."""

from datetime import UTC, datetime

import pytest
from guard_core.diff import ResourceRef
from guard_core.models import NormalizedResource
from guard_core.snapshot import Snapshot, capture


def _snapshot(resources: list[NormalizedResource], label: str) -> Snapshot:
    return capture(resources, label, datetime(2026, 8, 10, tzinfo=UTC), "complete")


def _references(items: list[ResourceRef]) -> list[tuple[str, str]]:
    return [(item.resource_kind, item.resource_id) for item in items]


def test_compare_detects_added_removed_and_changed_resource_ids() -> None:
    """A comparison reports each resource identity transition exactly once."""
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
    assert _references(diff.added) == [("scheduled_job", "c")]
    assert _references(diff.removed) == [("scheduled_job", "a")]
    assert _references(diff.changed) == [("scheduled_job", "b")]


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

    assert _references(diff.added) == [("healthcheck", "shared")]
    assert _references(diff.removed) == [("scheduled_job", "shared")]
    assert diff.changed == []


def test_compare_uses_a_verified_equal_content_hash_fast_path() -> None:
    """Valid snapshots with equal canonical resource hashes have no configuration drift."""
    from guard_core.diff import compare

    resources = [NormalizedResource(resource_id="backup", resource_kind="scheduled_job", payload={"schedule": "daily"})]

    before = _snapshot(resources, "before")
    after = _snapshot(resources, "after")
    diff = compare(before, after)

    assert before.content_hash == after.content_hash
    assert diff.added == []
    assert diff.removed == []
    assert diff.changed == []


@pytest.mark.parametrize(
    "payload",
    [
        {"command": "run --token leak-987654"},
        {"command": "run --api-key=leak-987654"},
        {"endpoint": "https://alice:leak-987654@example.test/run"},
        {"authorization": "Bearer leak-987654"},
        {"env": {"DEPLOY_KEY": "leak-987654"}},
        {"command_redacted": "DEPLOY_KEY=leak-987654 run"},
    ],
)
def test_compare_details_do_not_expose_secret_canaries(payload: dict[str, object]) -> None:
    """Public details remove commands, URL userinfo, auth values, and environment values."""
    from guard_core.diff import compare

    before = _snapshot(
        [NormalizedResource(resource_id="backup", resource_kind="scheduled_job", payload=payload)],
        "before",
    )
    after = _snapshot(
        [NormalizedResource(resource_id="backup", resource_kind="scheduled_job", payload={"schedule": "daily"})],
        "after",
    )

    diff = compare(before, after)

    assert "leak-987654" not in str(diff.details_before)
    assert "leak-987654" not in str(diff.details_after)
    assert "command" not in str(diff.details_before)
    assert "env" not in str(diff.details_before)


def test_compare_retains_distinct_cross_kind_references_with_the_same_id() -> None:
    """Two added resources sharing a display ID remain unambiguous in public output."""
    from guard_core.diff import compare

    before = _snapshot([], "before")
    after = _snapshot(
        [
            NormalizedResource(resource_id="shared", resource_kind="scheduled_job", payload={"schedule": "daily"}),
            NormalizedResource(resource_id="shared", resource_kind="healthcheck", payload={"schedule": "daily"}),
        ],
        "after",
    )

    assert _references(compare(before, after).added) == [
        ("healthcheck", "shared"),
        ("scheduled_job", "shared"),
    ]


def test_compare_omits_an_arbitrary_user_controlled_snapshot_label() -> None:
    """A label is never public, even when its value has no credential-like syntax."""
    from guard_core.diff import compare

    canary = "s3cr3tvalueonly"
    before = _snapshot([], canary)
    after = _snapshot(
        [
            NormalizedResource(
                resource_id="job-safe-id",
                resource_kind="scheduled_job",
                payload={"schedule": "daily"},
            )
        ],
        "another-safe-label",
    )

    diff = compare(before, after)

    assert canary not in str(diff.details_before)
    assert diff.details_before["label"] == "[redacted]"
    assert diff.details_after["label"] == "[redacted]"


def test_capture_rejects_duplicate_composite_resource_identities() -> None:
    """Capture refuses an ambiguous snapshot instead of letting diff silently overwrite it."""
    duplicate = NormalizedResource(resource_id="shared", resource_kind="scheduled_job", payload={"schedule": "daily"})

    with pytest.raises(ValueError, match="duplicate resource identity"):
        _snapshot([duplicate, duplicate], "invalid")


def test_direct_snapshot_construction_rejects_duplicate_composite_resource_identities() -> None:
    """Public Snapshot construction preserves the same uniqueness invariant as capture."""
    from guard_core.snapshot import Snapshot

    resources = (
        NormalizedResource(resource_id="same", resource_kind="scheduled_job", payload={"schedule": "daily"}),
        NormalizedResource(resource_id="same", resource_kind="scheduled_job", payload={"schedule": "hourly"}),
    )

    with pytest.raises(ValueError, match="duplicate resource identity"):
        Snapshot(
            id="invalid",
            captured_at=datetime(2026, 8, 10, tzinfo=UTC),
            schema_version="1.0.0",
            label="test",
            resources=resources,
            content_hash="sha256:" + "0" * 64,
            completeness="complete",
        )


def test_compare_rejects_a_snapshot_with_resources_that_do_not_match_its_content_hash() -> None:
    """A caller cannot forge an equal hash to suppress resource-level drift."""
    from guard_core.diff import compare

    before = _snapshot(
        [NormalizedResource(resource_id="backup", resource_kind="scheduled_job", payload={"schedule": "daily"})],
        "before",
    )
    inconsistent_after = before.model_copy(
        update={
            "id": "later",
            "resources": (
                NormalizedResource(resource_id="backup", resource_kind="scheduled_job", payload={"schedule": "hourly"}),
            ),
        }
    )

    with pytest.raises(ValueError, match="content_hash does not match resources"):
        compare(before, inconsistent_after)
