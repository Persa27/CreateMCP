"""Read-only, retry-bounded Healthchecks Management API adapter."""

from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from monitor_guard.models import Check


class HealthchecksError(RuntimeError):
    """Base class for a sanitized Healthchecks adapter failure."""


class HealthchecksAuthenticationError(HealthchecksError):
    """The configured credential was rejected without exposing its value."""


class HealthchecksTransportError(HealthchecksError):
    """A transient API failure exhausted the bounded retry budget."""


class HealthchecksAdapter:
    """Fetch every Healthchecks check page over HTTPS with bounded retries."""

    def __init__(
        self,
        api_url: str,
        api_key: str,
        *,
        api_key_env: str = "HEALTHCHECKS_API_KEY",
        client: httpx.Client | None = None,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        parsed = urlparse(api_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Healthchecks API endpoint must use HTTPS")
        self._base_url = api_url.rstrip("/")
        self._api_key = api_key
        self._api_key_env = api_key_env
        self._client = client
        self._sleeper = sleeper if sleeper is not None else __import__("time").sleep

    def list_checks(self) -> list[Check]:
        """Fetch and map every page of the v3 checks endpoint."""
        client = self._client or httpx.Client(timeout=10.0, headers={"X-Api-Key": self._api_key})
        try:
            url = f"{self._base_url}/api/v3/checks/"
            checks: list[Check] = []
            visited_urls: set[str] = set()
            while url:
                if url in visited_urls:
                    raise HealthchecksTransportError("Healthchecks API pagination cycle detected")
                visited_urls.add(url)
                payload = self._get_page(client, url)
                raw_checks = payload.get("checks", [])
                if not isinstance(raw_checks, list):
                    raise HealthchecksTransportError("Healthchecks API response is unavailable or malformed")
                checks.extend(self._to_check(item) for item in raw_checks if isinstance(item, Mapping))
                next_url = payload.get("next")
                if next_url is None:
                    break
                if not isinstance(next_url, str):
                    raise HealthchecksTransportError("Healthchecks API response is unavailable or malformed")
                url = self._safe_next_url(next_url)
            return checks
        finally:
            if self._client is None:
                client.close()

    def _get_page(self, client: httpx.Client, url: str) -> Mapping[str, Any]:
        for attempt in range(3):
            try:
                response = client.get(url, timeout=10.0)
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt == 2:
                    raise HealthchecksTransportError("Healthchecks API is unavailable") from None
                self._sleeper(float(2**attempt))
                continue
            if response.status_code in {401, 403}:
                raise HealthchecksAuthenticationError(
                    f"Healthchecks authentication failed; check environment variable {self._api_key_env}"
                )
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 2:
                    raise HealthchecksTransportError("Healthchecks API is unavailable")
                self._sleeper(float(2**attempt))
                continue
            try:
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPStatusError, ValueError):
                raise HealthchecksTransportError("Healthchecks API is unavailable or returned invalid data") from None
            if not isinstance(payload, Mapping):
                raise HealthchecksTransportError("Healthchecks API response is unavailable or malformed")
            return payload
        raise AssertionError("retry loop must return or raise")

    def _safe_next_url(self, next_url: str) -> str:
        resolved = urljoin(f"{self._base_url}/api/v3/checks/", next_url)
        base = urlparse(self._base_url)
        candidate = urlparse(resolved)
        if candidate.scheme != "https" or candidate.netloc != base.netloc:
            raise HealthchecksTransportError("Healthchecks API response contained an unsafe next page")
        return resolved

    @staticmethod
    def _to_check(raw: Mapping[str, Any]) -> Check:
        tags_raw = raw.get("tags", [])
        if isinstance(tags_raw, str):
            tags = tags_raw.split()
        elif isinstance(tags_raw, list):
            tags = [str(tag) for tag in tags_raw]
        else:
            tags = []
        return Check(
            id=str(raw.get("uuid", raw.get("id", ""))),
            name=str(raw.get("name", "")),
            schedule=str(raw.get("schedule", "")),
            grace_seconds=int(raw.get("grace", raw.get("grace_seconds", 0))),
            status=str(raw.get("status", "")),
            last_ping_at=raw.get("last_ping") if isinstance(raw.get("last_ping"), str) else None,
            tags=tags,
        )
