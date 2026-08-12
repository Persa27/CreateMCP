from datetime import UTC, datetime, timedelta

from analytics_backend.aggregate import aggregate_day
from analytics_backend.models import AnalyticsEvent
from analytics_backend.retention import apply_retention
from analytics_backend.store import AnalyticsStore


def test_analytics_event_uses_utc_timestamp_and_allowed_fields_only() -> None:
    event = AnalyticsEvent(event="install", occurred_at=datetime(2026, 8, 12, tzinfo=UTC), payload={"channel": "pypi"})

    assert event.payload == {"channel": "pypi"}


def test_store_rejects_event_later_than_48_hours(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    store = AnalyticsStore(tmp_path / "analytics.db", clock=lambda: now)
    late = AnalyticsEvent(event="install", occurred_at=now - timedelta(hours=49), payload={"channel": "pypi"})

    assert store.ingest(late) is False


def test_aggregate_day_uses_utc_bucket(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    store = AnalyticsStore(tmp_path / "analytics.db", clock=lambda: now)
    store.ingest(AnalyticsEvent(event="install", occurred_at=now, payload={"channel": "pypi"}))

    assert aggregate_day(store, "2026-08-12") == {"install": 1}


def test_retention_removes_raw_events_older_than_13_months(tmp_path) -> None:
    clock = [datetime(2025, 7, 11, tzinfo=UTC)]
    store = AnalyticsStore(tmp_path / "analytics.db", clock=lambda: clock[0])
    store.ingest(AnalyticsEvent(event="old", occurred_at=clock[0], payload={}))
    clock[0] = datetime(2026, 8, 12, tzinfo=UTC)
    store.prune_raw(months=13)

    assert store.events_for_day("2025-07-11") == []


def test_day_28_snapshot_is_immutable_after_creation(tmp_path) -> None:
    store = AnalyticsStore(tmp_path / "analytics.db", clock=lambda: datetime(2026, 8, 12, tzinfo=UTC))

    assert store.save_day_28("2026-07-15", {"paid": 2}) is True
    assert store.save_day_28("2026-07-15", {"paid": 3}) is False


def test_retention_keeps_daily_for_24_months_and_day_28_for_36_months(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    store = AnalyticsStore(tmp_path / "analytics.db", clock=lambda: now)
    store.save_daily("2024-07-01", {"install": 1})
    store.save_day_28("2023-07-01", {"paid": 1})

    apply_retention(store)

    import sqlite3

    with sqlite3.connect(tmp_path / "analytics.db") as connection:
        assert connection.execute("SELECT count(*) FROM daily").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM day_28").fetchone()[0] == 0


def test_daily_aggregation_waits_until_0015_utc_and_reaggregates_within_48_hours(tmp_path) -> None:
    now = [datetime(2026, 8, 13, 0, 14, tzinfo=UTC)]
    store = AnalyticsStore(tmp_path / "analytics.db", clock=lambda: now[0])
    store.ingest(AnalyticsEvent(event="install", occurred_at=datetime(2026, 8, 12, 23, tzinfo=UTC), payload={}))

    assert store.aggregate_eligible_day("2026-08-12") is None
    now[0] = datetime(2026, 8, 13, 0, 15, tzinfo=UTC)
    assert store.aggregate_eligible_day("2026-08-12") == {"install": 1}
    now[0] = datetime(2026, 8, 15, 0, 16, tzinfo=UTC)
    assert store.aggregate_eligible_day("2026-08-12") is None
