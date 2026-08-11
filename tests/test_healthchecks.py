"""Contracts for the read-only Healthchecks API adapter."""

import httpx
import pytest
from monitor_guard.healthchecks import (
    HealthchecksAdapter,
    HealthchecksAuthenticationError,
    HealthchecksTransportError,
)


def test_list_checks_collects_all_pages_and_maps_provider_fields(httpx_mock: object) -> None:
    mock = httpx_mock  # typed as object to avoid leaking pytest-httpx implementation into production.
    mock.add_response(  # type: ignore[attr-defined]
        url="https://healthchecks.example/api/v3/checks/",
        json={
            "checks": [
                {
                    "uuid": "first",
                    "name": "backup",
                    "schedule": "0 * * * *",
                    "grace": 3600,
                    "status": "up",
                    "tags": "monitorguard:backup ops",
                }
            ],
            "next": "https://healthchecks.example/api/v3/checks/?page=2",
        },
    )
    mock.add_response(  # type: ignore[attr-defined]
        url="https://healthchecks.example/api/v3/checks/?page=2",
        json={
            "checks": [
                {
                    "uuid": "second",
                    "name": "cleanup",
                    "schedule": "0 2 * * *",
                    "grace": 120,
                    "status": "new",
                    "last_ping": "2026-08-11T00:00:00Z",
                    "tags": ["ops"],
                }
            ],
            "next": None,
        },
    )

    checks = HealthchecksAdapter("https://healthchecks.example", "not-for-output").list_checks()

    assert [(check.id, check.tags, check.last_ping_at) for check in checks] == [
        ("first", ["monitorguard:backup", "ops"], None),
        ("second", ["ops"], "2026-08-11T00:00:00Z"),
    ]


def test_unauthorized_error_names_environment_variable_without_leaking_key(httpx_mock: object) -> None:
    mock = httpx_mock
    mock.add_response(url="https://healthchecks.example/api/v3/checks/", status_code=401)  # type: ignore[attr-defined]

    with pytest.raises(HealthchecksAuthenticationError, match="HEALTHCHECKS_API_KEY") as raised:
        HealthchecksAdapter("https://healthchecks.example", "very-secret-key").list_checks()

    assert "very-secret-key" not in str(raised.value)


def test_transient_response_retries_twice_with_one_then_two_second_backoff(httpx_mock: object) -> None:
    mock = httpx_mock
    mock.add_response(url="https://healthchecks.example/api/v3/checks/", status_code=503)  # type: ignore[attr-defined]
    mock.add_response(url="https://healthchecks.example/api/v3/checks/", status_code=429)  # type: ignore[attr-defined]
    mock.add_response(url="https://healthchecks.example/api/v3/checks/", json={"checks": [], "next": None})  # type: ignore[attr-defined]
    waits: list[float] = []

    checks = HealthchecksAdapter("https://healthchecks.example", "key", sleeper=waits.append).list_checks()

    assert checks == []
    assert waits == [1.0, 2.0]


def test_self_referential_next_page_fails_without_repeating_the_request(httpx_mock: object) -> None:
    mock = httpx_mock
    page = "https://healthchecks.example/api/v3/checks/"
    mock.add_response(url=page, json={"checks": [], "next": page})  # type: ignore[attr-defined]

    with pytest.raises(HealthchecksTransportError, match="pagination cycle"):
        HealthchecksAdapter("https://healthchecks.example", "key").list_checks()


def test_rejects_non_https_endpoint_before_sending_secret() -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        HealthchecksAdapter("http://healthchecks.example", "key")


def test_network_failure_after_retry_budget_is_a_sanitized_transport_error(httpx_mock: object) -> None:
    mock = httpx_mock
    mock.add_exception(httpx.ReadTimeout("timed out", request=httpx.Request("GET", "https://healthchecks.example/api/v3/checks/")))  # type: ignore[attr-defined]
    mock.add_exception(httpx.ReadTimeout("timed out", request=httpx.Request("GET", "https://healthchecks.example/api/v3/checks/")))  # type: ignore[attr-defined]
    mock.add_exception(httpx.ReadTimeout("timed out", request=httpx.Request("GET", "https://healthchecks.example/api/v3/checks/")))  # type: ignore[attr-defined]

    with pytest.raises(HealthchecksTransportError, match="unavailable") as raised:
        HealthchecksAdapter("https://healthchecks.example", "top-secret", sleeper=lambda _: None).list_checks()

    assert "top-secret" not in str(raised.value)
