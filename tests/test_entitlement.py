from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from guard_core.entitlement import EntitlementPayload
from monitor_guard.license_crypto import sign_entitlement, verify_entitlement_signature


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


def _pro_payload(*, expires_at: datetime | None = None) -> EntitlementPayload:
    return EntitlementPayload(
        tier="pro",
        license_id_hash="license-hash",
        expires_at=expires_at or datetime(2030, 1, 1, tzinfo=UTC),
        validated_at=datetime(2026, 8, 1, tzinfo=UTC),
        offline_grace_until=None,
        signature=None,
    )


def test_signature_rejects_a_tampered_entitlement(key_pair: tuple[bytes, bytes]) -> None:
    """Removing signature coverage of the tier or license hash must fail this test."""
    private_pem, public_pem = key_pair
    signed = sign_entitlement(_pro_payload(), private_pem)

    assert not verify_entitlement_signature(signed.model_copy(update={"tier": "free"}), public_pem)


def test_signature_accepts_the_original_signed_entitlement(key_pair: tuple[bytes, bytes]) -> None:
    """Breaking RSA verification of a matching payload must fail this test."""
    private_pem, public_pem = key_pair

    assert verify_entitlement_signature(sign_entitlement(_pro_payload(), private_pem), public_pem)


def test_signature_rejects_a_different_public_key(key_pair: tuple[bytes, bytes]) -> None:
    """Accepting signatures from an unrelated private key must fail this test."""
    private_pem, _ = key_pair
    other_private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_public_pem = other_private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    assert not verify_entitlement_signature(sign_entitlement(_pro_payload(), private_pem), other_public_pem)
