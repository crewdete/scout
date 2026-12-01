"""Phase 04.2 unit tests that need no database."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from scout.auth.secrets import (
    RECOVERY_ALPHABET,
    RecoveryCodeHasher,
    generate_recovery_code,
    hash_token,
    new_token,
    normalize_recovery_code,
    token_matches,
)
from scout.auth.throttle import POLICIES
from scout.auth.webauthn_service import BACKUP_DESCRIPTIONS, backup_status
from scout.config import Environment
from tests.conftest import auth_settings_for, make_settings

URL = "postgresql://u:p@h/d"
PROD = {
    "environment": Environment.PRODUCTION,
    "webauthn_rp_id": "scout.example",
    "webauthn_origins": ["https://scout.example"],
}


def test_recovery_throttle_schedule_matches_approved_policy() -> None:
    policy = POLICIES["recovery"]
    assert [policy.delay_after(n) for n in range(1, 5)] == [None] * 4
    assert policy.delay_after(5) == timedelta(minutes=1)
    assert policy.delay_after(6) == timedelta(minutes=2)
    assert policy.delay_after(7) == timedelta(minutes=4)
    assert policy.delay_after(15) == timedelta(minutes=1024)
    assert policy.delay_after(16) == timedelta(hours=24)  # 2048 min capped
    assert policy.delay_after(500) == timedelta(hours=24)
    assert POLICIES["operator_recovery"] == policy


def test_login_throttle_policy() -> None:
    policy = POLICIES["login"]
    assert policy.delay_after(9) is None
    assert policy.delay_after(10) == timedelta(minutes=1)
    assert policy.delay_after(100) == timedelta(hours=1)


def test_recovery_codes_are_20_crockford_characters() -> None:
    for _ in range(50):
        code = generate_recovery_code()
        raw = code.replace("-", "")
        assert len(raw) == 20 and all(c in RECOVERY_ALPHABET for c in raw)
        assert code.count("-") == 3
        assert normalize_recovery_code(code) == raw


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("abcde-fghjk-mnpqr-stvwx", "ABCDEFGHJKMNPQRSTVWX"),
        ("ABCDE FGHJK MNPQR STVWX", "ABCDEFGHJKMNPQRSTVWX"),
        ("OOOOO-IIIII-LLLLL-00000", "00000111111111100000"),
        ("too-short", None),
        ("ABCDE-FGHJK-MNPQR-STVWU", None),  # U is not in the alphabet
    ],
)
def test_recovery_code_normalization(given: str, expected: str | None) -> None:
    assert normalize_recovery_code(given) == expected


def test_recovery_code_hasher_uses_argon2id() -> None:
    hasher = RecoveryCodeHasher(auth_settings_for(URL))
    encoded = hasher.hash("ABCDEFGHJKMNPQRSTVWX")
    assert encoded.startswith("$argon2id$")
    assert hasher.verify(encoded, "ABCDEFGHJKMNPQRSTVWX")
    assert not hasher.verify(encoded, "ABCDEFGHJKMNPQRSTVWY")
    assert not hasher.verify("not-a-hash", "ABCDEFGHJKMNPQRSTVWX")


def test_tokens_are_random_and_compared_by_hash() -> None:
    a, b = new_token(), new_token()
    assert a != b and len(a) >= 43
    assert len(hash_token(a)) == 32
    assert token_matches(a, hash_token(a)) and not token_matches(b, hash_token(a))


def test_backup_status_never_claims_syncing() -> None:
    assert backup_status(False, False) == "device_bound"
    assert backup_status(True, False) == "backup_eligible_not_backed_up"
    assert backup_status(True, True) == "backed_up"
    for text in BACKUP_DESCRIPTIONS.values():
        assert "is synced" not in text and "synchronized" not in text
    assert "cannot confirm" in BACKUP_DESCRIPTIONS["backed_up"]


def test_production_rejects_development_sign_in_shortcut() -> None:
    with pytest.raises(ValidationError, match="DEV_AUTH_TOKEN"):
        make_settings(URL, dev_auth_token="d" * 40, **PROD)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"session_cookie_secure": False}, "COOKIE_SECURE"),
        ({"webauthn_rp_id": "localhost"}, "RP_ID"),
        ({"webauthn_origins": ["http://scout.example"]}, "ORIGINS"),
        ({"argon2_time_cost": 1}, "Argon2"),
    ],
)
def test_production_auth_configuration_rules(overrides: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        make_settings(URL, **{**PROD, **overrides})


def test_valid_production_auth_configuration() -> None:
    settings = make_settings(URL, **PROD)
    assert settings.dev_auth_token is None and settings.session_cookie_secure


def test_dev_token_must_be_long() -> None:
    with pytest.raises(ValidationError, match="32 characters"):
        make_settings(URL, dev_auth_token="short")  # noqa: S106 - fake value
