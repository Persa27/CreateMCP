from time import monotonic

from monitor_guard.analysis import find_unmonitored
from monitor_guard.models import Check, Job


def test_analysis_of_1000_jobs_and_checks_finishes_within_60_seconds() -> None:
    jobs = [
        Job(
            id=f"job-{index}", kind="cron", scope="user", owner="u", source="cron",
            schedule="0 * * * *", command_redacted="[r]", enabled=True, parse_status="ok",
        )
        for index in range(1000)
    ]
    checks = [
        Check(
            id=f"check-{index}", name=f"job-{index}", schedule="0 * * * *", grace_seconds=3600,
            status="up", last_ping_at=None, tags=[f"monitorguard:job-{index}"],
        )
        for index in range(1000)
    ]
    started = monotonic()
    findings = find_unmonitored(jobs, checks, {}, snapshot_id="performance")

    assert findings == []
    assert monotonic() - started < 60
