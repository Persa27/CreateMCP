from datetime import UTC, datetime, timedelta

from monitor_guard.grace_service import GraceService
from monitor_guard.models import Job


def test_suggest_uses_interval_between_next_two_utc_occurrences() -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    job = Job(
        id="daily-backup", kind="cron", scope="user", owner="alice", source="crontab",
        schedule="0 2 * * *", command_redacted="[redacted]", enabled=True, parse_status="ok",
    )

    service = GraceService(
        lambda *_args, **_kwargs: [now + timedelta(days=1), now + timedelta(days=2)]
    )

    assert service.suggest(job, multiplier=1.5, after=now) == {
        "interval_seconds": 86_400,
        "grace_seconds": 129_600,
    }
