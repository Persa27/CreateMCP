from analytics_backend.client import AnalyticsClient


def test_analytics_is_disabled_by_default_and_never_sends() -> None:
    sent: list[dict[str, object]] = []
    client = AnalyticsClient(sender=lambda payload: sent.append(payload))

    client.record({"event": "run", "job_id": "backup"})

    assert sent == []


def test_opted_in_analytics_sends_only_allowed_event_and_is_nonblocking() -> None:
    sent: list[dict[str, object]] = []
    client = AnalyticsClient(sender=lambda payload: sent.append(payload), enabled=True)

    client.record({"event": "run", "job_id": "backup", "command": "secret"})

    assert sent == [{"event": "run"}]

    failing = AnalyticsClient(sender=lambda _payload: (_ for _ in ()).throw(RuntimeError("offline")), enabled=True)
    failing.record({"event": "run"})
