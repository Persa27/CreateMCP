from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from guard_core.entitlement import EntitlementPayload
from monitor_guard.discovery import DiscoveryResult
from monitor_guard.license_crypto import sign_entitlement
from monitor_guard.license_service import LicenseService, ProEntitlementRequired
from monitor_guard.models import Job
from monitor_guard.service import MonitorGuardService


@pytest.fixture
def key_pair() -> tuple[bytes, bytes]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def _signed_pro(private_key_pem: bytes, *, expires_at: datetime) -> EntitlementPayload:
    return sign_entitlement(
        EntitlementPayload(
            tier="pro",
            license_id_hash="hashed-license-id",
            expires_at=expires_at,
            validated_at=datetime(2026, 8, 1, tzinfo=UTC),
            offline_grace_until=None,
            signature=None,
        ),
        private_key_pem,
    )


def test_absent_license_is_free(key_pair: tuple[bytes, bytes], tmp_path: object) -> None:
    """Returning Pro when the cache is empty must fail this test."""
    _, public_key_pem = key_pair
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: datetime(2026, 8, 1, tzinfo=UTC))  # type: ignore[operator]

    assert service.is_pro() is False
    with pytest.raises(ProEntitlementRequired):
        service.require_pro()


def test_valid_unexpired_signed_entitlement_allows_pro(key_pair: tuple[bytes, bytes], tmp_path: object) -> None:
    """Rejecting a valid signed, future-dated Pro payload must fail this test."""
    private_key_pem, public_key_pem = key_pair
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: datetime(2026, 8, 1, tzinfo=UTC))  # type: ignore[operator]

    service.cache_verified_entitlement(_signed_pro(private_key_pem, expires_at=datetime(2026, 9, 1, tzinfo=UTC)))

    assert service.is_pro() is True
    service.require_pro()


def test_expired_entitlement_rejects_pro(key_pair: tuple[bytes, bytes], tmp_path: object) -> None:
    """Ignoring the expiry timestamp must fail this test."""
    private_key_pem, public_key_pem = key_pair
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: datetime(2026, 8, 9, tzinfo=UTC))  # type: ignore[operator]

    service.cache_verified_entitlement(_signed_pro(private_key_pem, expires_at=datetime(2026, 8, 8, tzinfo=UTC)))

    assert service.is_pro() is False


def test_tampered_entitlement_is_not_cached(key_pair: tuple[bytes, bytes], tmp_path: object) -> None:
    """Persisting an entitlement that fails public-key verification must fail this test."""
    private_key_pem, public_key_pem = key_pair
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: datetime(2026, 8, 1, tzinfo=UTC))  # type: ignore[operator]
    tampered = _signed_pro(private_key_pem, expires_at=datetime(2026, 9, 1, tzinfo=UTC)).model_copy(
        update={"tier": "free"}
    )

    with pytest.raises(ValueError, match="signature"):
        service.cache_verified_entitlement(tampered)
    assert service.is_pro() is False


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 8, 8, tzinfo=UTC), True),
        (datetime(2026, 8, 9, tzinfo=UTC), False),
    ],
)
def test_offline_grace_permits_days_one_through_seven_only(
    key_pair: tuple[bytes, bytes], tmp_path: object, now: datetime, expected: bool
) -> None:
    """Extending offline access through day eight must fail this test."""
    private_key_pem, public_key_pem = key_pair
    cached_at = datetime(2026, 8, 1, tzinfo=UTC)
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: cached_at)  # type: ignore[operator]
    service.cache_verified_entitlement(_signed_pro(private_key_pem, expires_at=datetime(2026, 9, 1, tzinfo=UTC)))
    offline = LicenseService(
        tmp_path / "license.db", public_key_pem, verification_available=False, clock=lambda: now  # type: ignore[operator]
    )

    assert offline.is_pro() is expected


def test_offline_grace_never_overrides_an_expired_entitlement(key_pair: tuple[bytes, bytes], tmp_path: object) -> None:
    """Letting grace bypass entitlement expiry must fail this test."""
    private_key_pem, public_key_pem = key_pair
    cached_at = datetime(2026, 8, 1, tzinfo=UTC)
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: cached_at)  # type: ignore[operator]
    service.cache_verified_entitlement(_signed_pro(private_key_pem, expires_at=datetime(2026, 8, 2, tzinfo=UTC)))
    offline = LicenseService(
        tmp_path / "license.db",  # type: ignore[operator]
        public_key_pem,
        verification_available=False,
        clock=lambda: datetime(2026, 8, 3, tzinfo=UTC),
    )

    assert offline.is_pro() is False


def test_offline_grace_fails_closed_after_a_clock_rollback(key_pair: tuple[bytes, bytes], tmp_path: object) -> None:
    """Treating a negative cache age as grace eligibility must fail this test."""
    private_key_pem, public_key_pem = key_pair
    cached_at = datetime(2026, 8, 8, tzinfo=UTC)
    service = LicenseService(tmp_path / "license.db", public_key_pem, clock=lambda: cached_at)  # type: ignore[operator]
    service.cache_verified_entitlement(_signed_pro(private_key_pem, expires_at=datetime(2026, 9, 1, tzinfo=UTC)))
    offline = LicenseService(
        tmp_path / "license.db",  # type: ignore[operator]
        public_key_pem,
        verification_available=False,
        clock=lambda: datetime(2026, 8, 1, tzinfo=UTC),
    )

    assert offline.is_pro() is False


def test_default_service_apply_cannot_bypass_the_pro_gate(tmp_path: object) -> None:
    """Returning from the absent-license branch must fail this test."""
    writes: list[str] = []
    job = Job(
        id="backup",
        kind="cron",
        scope="user",
        owner="alice",
        source="crontab",
        schedule="0 * * * *",
        command_redacted="[REDACTED_COMMAND]",
        enabled=True,
        parse_status="ok",
    )
    service = MonitorGuardService(
        discovery_adapter=lambda **_: DiscoveryResult([job], []),
        healthchecks_adapter=lambda **_: [],
        healthchecks_create_adapter=lambda candidate, **_kwargs: writes.append(candidate.id),
        db_path=tmp_path / "license.db",  # type: ignore[operator]
    )

    result = service.create_missing_check([job.id], apply=True)

    assert result.status == "error"
    assert writes == []


def test_sqlite_cache_never_contains_raw_license_or_private_key(
    key_pair: tuple[bytes, bytes], tmp_path: object
) -> None:
    """Persisting caller-supplied secret material must fail this test."""
    private_key_pem, public_key_pem = key_pair
    database = tmp_path / "license.db"  # type: ignore[operator]
    service = LicenseService(database, public_key_pem, clock=lambda: datetime(2026, 8, 1, tzinfo=UTC))
    service.cache_verified_entitlement(_signed_pro(private_key_pem, expires_at=datetime(2026, 9, 1, tzinfo=UTC)))

    raw_database = database.read_bytes()
    assert b"raw-license-key" not in raw_database
    assert private_key_pem not in raw_database


def test_require_pro_delegates_to_the_injected_license_service() -> None:
    """Bypassing the injected entitlement boundary must fail this test."""
    calls: list[str] = []

    class LicenseBoundary:
        def require_pro(self) -> None:
            calls.append("required")

    service = MonitorGuardService(license_service=LicenseBoundary())
    service._require_pro()

    assert calls == ["required"]
