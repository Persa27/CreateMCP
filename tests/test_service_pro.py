from datetime import UTC, datetime, timedelta

import pytest
from monitor_guard.apply_service import ApplyService
from monitor_guard.discovery import DiscoveryResult
from monitor_guard.grace_service import GraceService
from monitor_guard.history_service import HistoryService
from monitor_guard.models import Check, Job
from monitor_guard.service import MonitorGuardService


class AllowPro:
    def require_pro(self) -> None:
        return None


def _job() -> Job:
    return Job(
        id="daily-backup", kind="cron", scope="user", owner="alice", source="crontab",
        schedule="0 2 * * *", command_redacted="[redacted]", enabled=True, parse_status="ok",
    )


def test_pro_snapshot_is_saved_and_history_remains_readable(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    history = HistoryService(tmp_path / "history.db", clock=lambda: now)
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [],
        license_service=AllowPro(),
        history_service=history,
        db_path=tmp_path / "guard.db",
        clock=lambda: now,
    )

    captured = service.snapshot("daily")
    listed = service.history()

    assert captured.status == "complete"
    assert listed.data.kind == "history"
    assert listed.data.events[0]["kind"] == "snapshot"


def test_pro_grace_uses_next_two_occurrences(tmp_path) -> None:
    now = datetime(2026, 8, 12, tzinfo=UTC)
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [],
        license_service=AllowPro(),
        grace_service=GraceService(lambda *_args, **_kwargs: [now + timedelta(days=1), now + timedelta(days=2)]),
        db_path=tmp_path / "guard.db",
        clock=lambda: now,
    )

    result = service.suggest_grace("daily-backup", 1.5)

    assert result.data.grace_seconds == 129_600


def test_pro_apply_uses_refetched_idempotent_service_and_records_history(tmp_path) -> None:
    class Healthchecks:
        def __init__(self) -> None:
            self.checks: list[Check] = []

        def list_checks(self) -> list[Check]:
            return list(self.checks)

        def create_check(self, *, job: Job, grace_seconds: int, tags: list[str]) -> Check:
            check = Check(
                id="check-1", name=job.id, schedule=job.schedule, grace_seconds=grace_seconds,
                status="new", last_ping_at=None, tags=tags,
            )
            self.checks.append(check)
            return check

    now = datetime(2026, 8, 12, tzinfo=UTC)
    history = HistoryService(tmp_path / "history.db", clock=lambda: now)
    checks = Healthchecks()
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: checks.list_checks(),
        license_service=AllowPro(),
        history_service=history,
        apply_service=ApplyService(checks),
        db_path=tmp_path / "guard.db",
        clock=lambda: now,
    )

    first = service.create_missing_check(["daily-backup"], apply=True)
    second = service.create_missing_check(["daily-backup"], apply=True)

    assert (first.data.kind, first.data.created) == ("apply", 1)
    assert (second.data.kind, second.data.created) == ("apply", 0)
    events = history.list()
    assert [event["kind"] for event in events] == ["apply", "apply"]
    assert events[0]["payload"]["schema_version"] == "1.0.0"
    assert events[0]["payload"]["data"]["kind"] == "apply"


def test_free_service_rejects_pro_only_orphan_and_ci_operations(tmp_path) -> None:
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [],
        db_path=tmp_path / "guard.db",
    )

    orphaned = service.find_orphaned({})
    ci = service.ci_gate({})

    assert (orphaned.status, ci.status) == ("error", "error")


@pytest.mark.parametrize(
    ("state", "allowed"),
    [
        ("absent", False),
        ("valid", True),
        ("expired", False),
        ("offline_day_7", True),
        ("offline_day_8", False),
    ],
)
def test_snapshot_pro_gate_covers_all_license_states(tmp_path, state: str, allowed: bool) -> None:
    class StateLicense:
        def require_pro(self) -> None:
            if not allowed:
                raise RuntimeError(state)

    now = datetime(2026, 8, 12, tzinfo=UTC)
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([_job()], []),
        healthchecks_adapter=lambda **_: [],
        license_service=StateLicense(),
        history_service=HistoryService(tmp_path / f"{state}.db", clock=lambda: now),
        db_path=tmp_path / "guard.db",
        clock=lambda: now,
    )

    result = service.snapshot("daily")

    assert result.status == ("complete" if allowed else "error")


def test_expired_license_can_read_existing_history(tmp_path) -> None:
    class ExpiredLicense:
        def require_pro(self) -> None:
            raise RuntimeError("expired")

    now = datetime(2026, 8, 12, tzinfo=UTC)
    history = HistoryService(tmp_path / "history.db", clock=lambda: now)
    history.save_event("apply", {"created": 1})
    service = MonitorGuardService(
        license_service=ExpiredLicense(),
        history_service=history,
        db_path=tmp_path / "guard.db",
    )

    result = service.history()

    assert result.status == "complete"
    assert result.data.events[0]["kind"] == "apply"
