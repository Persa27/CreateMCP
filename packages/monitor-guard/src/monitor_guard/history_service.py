"""Local, bounded history storage for Pro monitoring operations."""

import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from guard_core.snapshot import Snapshot


class HistoryService:
    """Persist sanitized operation events and enforce a fixed retention window."""

    def __init__(self, db_path: str | Path, clock: Callable[[], datetime] | None = None) -> None:
        self._db_path = Path(db_path)
        self._clock = clock or (lambda: datetime.now(UTC))
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS history_events "
                "(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL, occurred_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS snapshots "
                "(snapshot_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, payload TEXT NOT NULL, captured_at TEXT NOT NULL)"
            )

    def save_event(self, kind: str, payload: dict[str, Any], *, occurred_at: datetime | None = None) -> None:
        timestamp = (occurred_at or self._clock()).astimezone(UTC).isoformat()
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                "INSERT INTO history_events (kind, payload, occurred_at) VALUES (?, ?, ?)",
                (kind, serialized, timestamp),
            )

    def list(self, since: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        query = "SELECT kind, payload, occurred_at FROM history_events"
        parameters: tuple[Any, ...] = ()
        if since is not None:
            query += " WHERE occurred_at >= ?"
            parameters = (since,)
        query += " ORDER BY occurred_at ASC, id ASC LIMIT ?"
        parameters += (limit,)
        with sqlite3.connect(self._db_path) as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [
            {"kind": str(kind), "payload": json.loads(str(payload)), "occurred_at": str(occurred_at)}
            for kind, payload, occurred_at in rows
        ]

    def cleanup_old(self, days: int) -> None:
        cutoff = self._clock().astimezone(UTC) - timedelta(days=days)
        with sqlite3.connect(self._db_path) as connection:
            connection.execute("DELETE FROM history_events WHERE occurred_at < ?", (cutoff.isoformat(),))
            connection.execute("DELETE FROM snapshots WHERE captured_at < ?", (cutoff.isoformat(),))

    def save_snapshot(self, snapshot: Snapshot, run_id: str) -> None:
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                "INSERT OR REPLACE INTO snapshots (snapshot_id, run_id, payload, captured_at) VALUES (?, ?, ?, ?)",
                (
                    snapshot.id,
                    run_id,
                    snapshot.model_dump_json(),
                    snapshot.captured_at.astimezone(UTC).isoformat(),
                ),
            )

    def get_snapshot(self, snapshot_id: str) -> Snapshot:
        with sqlite3.connect(self._db_path) as connection:
            row = connection.execute("SELECT payload FROM snapshots WHERE snapshot_id = ?", (snapshot_id,)).fetchone()
        if row is None:
            raise KeyError(snapshot_id)
        return Snapshot.model_validate_json(str(row[0]))
