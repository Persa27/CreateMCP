"""RSA signing helpers for entitlement payloads."""

import base64

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from guard_core.entitlement import EntitlementPayload, canonical_entitlement_bytes


def sign_entitlement(payload: EntitlementPayload, private_key_pem: bytes) -> EntitlementPayload:
    """Return a copy of *payload* signed with RSA/SHA-256."""
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise ValueError("private key must be RSA")
    signature = private_key.sign(canonical_entitlement_bytes(payload), padding.PKCS1v15(), hashes.SHA256())
    return payload.model_copy(update={"signature": base64.b64encode(signature).decode("ascii")})


def verify_entitlement_signature(payload: EntitlementPayload, public_key_pem: bytes) -> bool:
    """Verify an RSA/SHA-256 signature without exposing cryptographic failures."""
    if payload.signature is None:
        return False
    try:
        signature = base64.b64decode(payload.signature, validate=True)
        public_key = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(public_key, rsa.RSAPublicKey):
            return False
        public_key.verify(signature, canonical_entitlement_bytes(payload), padding.PKCS1v15(), hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True
