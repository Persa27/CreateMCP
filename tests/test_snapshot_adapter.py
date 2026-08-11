"""Behavioural tests for the MonitorGuard snapshot adapter."""

from datetime import UTC, datetime

from monitor_guard.models import Check, Job


def test_capture_monitor_snapshot_preserves_completeness_and_normalizes_resources() -> None:
    """The product adapter passes jobs and checks to Core without losing completeness."""
    from monitor_guard.snapshot_adapter import capture_monitor_snapshot

    job = Job(
        id="daily-backup",
        kind="cron",
        scope="user",
        owner="alice",
        source="crontab",
        schedule="0 1 * * *",
        command_redacted="backup --token=[REDACTED]",
        enabled=True,
        parse_status="ok",
    )
    check = Check(
        id="check-1",
        name="daily-backup",
        schedule="0 1 * * *",
        grace_seconds=3600,
        status="up",
        last_ping_at=None,
        tags=["monitorguard:daily-backup"],
    )

    snapshot = capture_monitor_snapshot(
        jobs=[job],
        checks=[check],
        label="baseline",
        captured_at=datetime(2026, 8, 10, tzinfo=UTC),
        completeness="incomplete",
    )

    assert snapshot.completeness == "incomplete"
    assert snapshot.content_hash.startswith("sha256:")
    assert {(resource.resource_kind, resource.resource_id) for resource in snapshot.resources} == {
        ("scheduled_job", "daily-backup"),
        ("healthcheck", "check-1"),
    }
    assert "[REDACTED]" in str(snapshot.resources)
