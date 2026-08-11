"""Local, signature-verified license entitlement cache."""

import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from guard_core.entitlement import EntitlementPayload
from guard_core.license import is_unexpired_pro

from monitor_guard.license_crypto import verify_entitlement_signature


class ProEntitlementRequiredError(RuntimeError):
    """Raised when an operation requires an active Pro entitlement."""


ProEntitlementRequired = ProEntitlementRequiredError


class LicenseService:
    """Persist only verified signed entitlements and their validation time."""

    def __init__(
        self,
        db_path: str | Path,
        public_key_pem: bytes,
        *,
        verification_available: bool = True,
        offline_days: int = 7,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._public_key_pem = public_key_pem
        self._verification_available = verification_available
        self._offline_days = offline_days
        self._clock = clock or (lambda: datetime.now(UTC))
        self._initialize_database()

    def cache_verified_entitlement(self, payload: EntitlementPayload) -> None:
        """Verify and persist a signed payload, never accepting raw license material."""
        if not verify_entitlement_signature(payload, self._public_key_pem):
            raise ValueError("entitlement signature is invalid")
        serialized = json.dumps(payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        with sqlite3.connect(self._db_path) as connection:
            connection.execute("DELETE FROM entitlement_cache")
            connection.execute(
                "INSERT INTO entitlement_cache (payload, cached_at) VALUES (?, ?)",
                (serialized, self._clock().isoformat()),
            )

    def is_pro(self) -> bool:
        """Return whether the locally verified entitlement currently grants Pro."""
        cached = self._cached_entitlement()
        if cached is None:
            return False
        payload, cached_at = cached
        valid_signature = verify_entitlement_signature(payload, self._public_key_pem)
        now = self._clock()
        active_entitlement = is_unexpired_pro(payload, now)
        if not valid_signature or not active_entitlement:
            return False
        if self._verification_available:
            return True
        cache_age = now - cached_at
        return timedelta() <= cache_age <= timedelta(days=self._offline_days)

    def require_pro(self) -> None:
        """Raise a stable exception unless the current state grants Pro."""
        if not self.is_pro():
            raise ProEntitlementRequiredError("an active Pro entitlement is required")

    def _initialize_database(self) -> None:
        with sqlite3.connect(self._db_path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS entitlement_cache (payload TEXT NOT NULL, cached_at TEXT NOT NULL)"
            )

    def _cached_entitlement(self) -> tuple[EntitlementPayload, datetime] | None:
        with sqlite3.connect(self._db_path) as connection:
            row = connection.execute("SELECT payload, cached_at FROM entitlement_cache LIMIT 1").fetchone()
        if row is None:
            return None
        try:
            payload = EntitlementPayload.model_validate_json(str(row[0]))
            cached_at = datetime.fromisoformat(str(row[1]))
        except (TypeError, ValueError):
            return None
        return payload, cached_at
