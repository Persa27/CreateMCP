from pathlib import Path

from guard_core.redactor import redact_secrets


def test_privacy_canary_is_removed_from_serialized_output() -> None:
    assert "hc_sk_canary" not in redact_secrets("token=hc_sk_canary", ["hc_sk_canary"])


def test_task_10_required_artifacts_exist() -> None:
    required = [
        "tests/test_integration.py", "tests/test_performance.py", "tests/test_analytics_off.py",
        "tests/test_analytics_backend.py", "docs/manual-kpi-handoff.md",
        "packages/analytics-backend/src/analytics_backend/store.py",
    ]
    assert all(Path(path).is_file() for path in required)
