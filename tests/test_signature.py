from guard_core.signature import compute_sha256


def test_sha256_known_value() -> None:
    """Content signatures must follow the standard SHA-256 hexadecimal contract."""
    assert compute_sha256(b"hello") == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
