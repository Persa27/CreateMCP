from monitor_guard.apply_service import ApplyService
from monitor_guard.models import Check, Job


class FakeHealthchecks:
    def __init__(self) -> None:
        self.checks: list[Check] = []
        self.list_calls = 0

    def list_checks(self) -> list[Check]:
        self.list_calls += 1
        return list(self.checks)

    def create_check(self, *, job: Job, grace_seconds: int, tags: list[str]) -> Check:
        check = Check(
            id=f"check-{job.id}", name=job.id, schedule=job.schedule, grace_seconds=grace_seconds,
            status="new", last_ping_at=None, tags=tags,
        )
        self.checks.append(check)
        return check


def test_apply_refetches_and_is_idempotent() -> None:
    job = Job(
        id="daily-backup", kind="cron", scope="user", owner="alice", source="crontab",
        schedule="0 2 * * *", command_redacted="[redacted]", enabled=True, parse_status="ok",
    )
    adapter = FakeHealthchecks()
    service = ApplyService(adapter)

    first = service.create_missing_check([job], apply=True, grace_seconds=3600)
    second = service.create_missing_check([job], apply=True, grace_seconds=3600)

    assert first == {"created": 1, "skipped": []}
    assert second == {"created": 0, "skipped": ["daily-backup"]}
    assert adapter.list_calls == 2
