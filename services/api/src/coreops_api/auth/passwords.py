"""Password hashing with argon2id (argon2-cffi defaults; the hash string stores its parameters)."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

# Verified against when the email is unknown, so an unknown email and a wrong password take
# the same time and give the same answer.
_DUMMY_HASH = _hasher.hash("coreops-dummy-password-never-matches")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """True if `password` matches. With no hash (unknown user) it does the same work, then False."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with older parameters than the current defaults."""
    return _hasher.check_needs_rehash(password_hash)
