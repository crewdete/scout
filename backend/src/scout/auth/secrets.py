"""Token and recovery-code generation, hashing and comparison.

- Session, CSRF and setup tokens: 256-bit random values (URL-safe), stored only as
  SHA-256 digests. A fast hash is appropriate because the inputs are high-entropy.
- Recovery codes: 20 characters from Crockford's base32 alphabet (100 bits), shown
  once, stored only as Argon2id hashes (approved decision 4).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from scout.config import Settings

# Crockford base32: no I, L, O, U (avoids confusion when typed by hand).
RECOVERY_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
RECOVERY_CODE_LENGTH = 20
RECOVERY_CODE_GROUP = 5
RECOVERY_CODES_PER_BATCH = 10
_CONFUSABLE = str.maketrans({"O": "0", "I": "1", "L": "1"})


def new_token() -> str:
    """A new 256-bit random token, URL-safe."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


def token_matches(token: str, expected_hash: bytes) -> bool:
    return hmac.compare_digest(hash_token(token), expected_hash)


def generate_recovery_code() -> str:
    """A new recovery code in display form, e.g. ``ABCDE-FGHJK-MNPQR-STVWX``."""
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_CODE_LENGTH))
    return format_recovery_code(raw)


def format_recovery_code(raw: str) -> str:
    return "-".join(
        raw[i : i + RECOVERY_CODE_GROUP] for i in range(0, len(raw), RECOVERY_CODE_GROUP)
    )


def normalize_recovery_code(code: str) -> str | None:
    """Canonical form for hashing, or ``None`` if the input cannot be a recovery code.

    Accepts lower case, spaces and hyphens, and maps the confusable letters O, I and L.
    """
    cleaned = code.upper().replace("-", "").replace(" ", "").translate(_CONFUSABLE)
    if len(cleaned) != RECOVERY_CODE_LENGTH or any(c not in RECOVERY_ALPHABET for c in cleaned):
        return None
    return cleaned


class RecoveryCodeHasher:
    def __init__(self, settings: Settings) -> None:
        self._hasher = PasswordHasher(
            time_cost=settings.argon2_time_cost,
            memory_cost=settings.argon2_memory_kib,
            parallelism=settings.argon2_parallelism,
            type=Type.ID,
        )

    def hash(self, normalized_code: str) -> str:
        return self._hasher.hash(normalized_code)

    def verify(self, encoded_hash: str, normalized_code: str) -> bool:
        try:
            return self._hasher.verify(encoded_hash, normalized_code)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
