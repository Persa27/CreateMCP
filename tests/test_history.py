from datetime import UTC, datetime, timedelta

from monitor_guard.history_service import HistoryService
from monitor_guard.models import Job
from monitor_guard.snapshot_adapter import capture_monitor_snapshot


def test_cleanup_old_removes_events_older_than_90_days(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    history = HistoryService(tmp_path / "history.db", clock=lambda: now)
    history.save_event("old", {"created": 1}, occurred_at=now - timedelta(days=91))
    history.save_event("kept", {"created": 1}, occurred_at=now - timedelta(days=90))

    history.cleanup_old(days=90)

    assert [event["kind"] for event in history.list()] == ["kept"]


def test_snapshot_round_trip_preserves_canonical_content(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    history = HistoryService(tmp_path / "history.db", clock=lambda: now)
    job = Job(
        id="daily-backup", kind="cron", scope="user", owner="alice", source="crontab",
        schedule="0 2 * * *", command_redacted="[redacted]", enabled=True, parse_status="ok",
    )
    snapshot = capture_monitor_snapshot(
        jobs=[job], checks=[], label="daily", captured_at=now, completeness="complete"
    )

    history.save_snapshot(snapshot, run_id="run-1")

    restored = history.get_snapshot(snapshot.id)
    assert restored.content_hash == snapshot.content_hash
    assert restored.resources == snapshot.resources
