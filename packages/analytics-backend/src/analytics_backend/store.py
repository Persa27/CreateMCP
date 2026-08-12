"""SQLite storage for bounded analytics ingestion."""

import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from analytics_backend.models import AnalyticsEvent


class AnalyticsStore:
    def __init__(self, db_path: str | Path, clock: Callable[[], datetime]) -> None:
        self._db_path = Path(db_path)
        self._clock = clock
        with sqlite3.connect(self._db_path) as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS events (event TEXT, occurred_at TEXT, payload TEXT)")
            connection.execute("CREATE TABLE IF NOT EXISTS day_28 (day TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS daily (day TEXT PRIMARY KEY, payload TEXT NOT NULL)")

    def ingest(self, event: AnalyticsEvent) -> bool:
        now = self._clock().astimezone(UTC)
        if now - event.occurred_at.astimezone(UTC) > timedelta(hours=48):
            return False
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                "INSERT INTO events VALUES (?, ?, ?)",
                (event.event, event.occurred_at.astimezone(UTC).isoformat(), json.dumps(event.payload, sort_keys=True)),
            )
        return True

    def events_for_day(self, day: str) -> list[str]:
        with sqlite3.connect(self._db_path) as connection:
            rows = connection.execute(
                "SELECT event FROM events WHERE substr(occurred_at, 1, 10) = ?", (day,)
            ).fetchall()
        return [str(row[0]) for row in rows]

    def prune_raw(self, months: int = 13) -> None:
        cutoff = self._clock().astimezone(UTC) - timedelta(days=months * 30)
        with sqlite3.connect(self._db_path) as connection:
            connection.execute("DELETE FROM events WHERE occurred_at < ?", (cutoff.isoformat(),))

    def save_day_28(self, day: str, payload: dict[str, int]) -> bool:
        with sqlite3.connect(self._db_path) as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO day_28 (day, payload) VALUES (?, ?)",
                (day, json.dumps(payload, sort_keys=True)),
            )
        return cursor.rowcount == 1

    def save_daily(self, day: str, payload: dict[str, int]) -> None:
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO daily (day, payload) VALUES (?, ?)", (day, json.dumps(payload, sort_keys=True))
            )

    def aggregate_eligible_day(self, day: str) -> dict[str, int] | None:
        target = datetime.fromisoformat(day).replace(tzinfo=UTC)
        ready_at = target + timedelta(days=1, minutes=15)
        now = self._clock().astimezone(UTC)
        if now < ready_at or now > ready_at + timedelta(hours=48):
            return None
        counts: dict[str, int] = {}
        for event in self.events_for_day(day):
            counts[event] = counts.get(event, 0) + 1
        self.save_daily(day, counts)
        return counts

    def prune_daily(self, months: int = 24) -> None:
        self._prune_table("daily", months)

    def prune_day_28(self, months: int = 36) -> None:
        self._prune_table("day_28", months)

    def _prune_table(self, table: str, months: int) -> None:
        cutoff = (self._clock().astimezone(UTC) - timedelta(days=months * 30)).date().isoformat()
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(f"DELETE FROM {table} WHERE day < ?", (cutoff,))
