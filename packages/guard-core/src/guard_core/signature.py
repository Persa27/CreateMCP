"""Content-signature helpers."""

import hashlib


def compute_sha256(data: bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()
