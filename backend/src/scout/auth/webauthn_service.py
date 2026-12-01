"""Thin wrapper around the ``webauthn`` library (py_webauthn 3.x)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from scout.auth.errors import InvalidCredential
from scout.config import Settings

BackupStatus = Literal["device_bound", "backup_eligible_not_backed_up", "backed_up"]

# Wording shown to the user. It describes the authenticator's WebAuthn flags and
# deliberately does not claim that a passkey is synchronized to other devices.
BACKUP_DESCRIPTIONS: dict[BackupStatus, str] = {
    "device_bound": (
        "Not backup-eligible: the authenticator reports this passkey cannot be backed up. "
        "If you lose this authenticator, this passkey is lost."
    ),
    "backup_eligible_not_backed_up": (
        "Backup-eligible, but the authenticator reported it was not backed up at the "
        "last sign-in. Do not rely on it surviving the loss of this device."
    ),
    "backed_up": (
        "The authenticator reported this passkey as backed up (for example by a passkey "
        "provider). Scout cannot confirm whether it is available on any of your other "
        "devices; keep a second passkey and your recovery codes."
    ),
}


def backup_status(backup_eligible: bool, backup_state: bool) -> BackupStatus:
    if not backup_eligible:
        return "device_bound"
    return "backed_up" if backup_state else "backup_eligible_not_backed_up"


@dataclass(frozen=True)
class RegisteredCredential:
    credential_id: bytes
    public_key: bytes
    sign_count: int
    aaguid: str
    backup_eligible: bool
    backup_state: bool
    user_verified: bool
    transports: list[str]


@dataclass(frozen=True)
class AuthenticatedCredential:
    new_sign_count: int
    backup_eligible: bool
    backup_state: bool
    user_verified: bool


def _uv(settings: Settings) -> UserVerificationRequirement:
    return (
        UserVerificationRequirement.REQUIRED
        if settings.webauthn_require_user_verification
        else UserVerificationRequirement.PREFERRED
    )


def registration_options(
    settings: Settings,
    *,
    user_handle: bytes,
    user_name: str,
    exclude_credential_ids: list[bytes],
) -> tuple[dict[str, Any], bytes]:
    options = generate_registration_options(
        rp_id=settings.webauthn_rp_id,
        rp_name=settings.webauthn_rp_name,
        user_id=user_handle,
        user_name=user_name,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=_uv(settings),
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c) for c in exclude_credential_ids],
    )
    return json.loads(options_to_json(options)), options.challenge


def authentication_options(settings: Settings) -> tuple[dict[str, Any], bytes]:
    # Discoverable credentials: no allowCredentials list (single-user account).
    options = generate_authentication_options(
        rp_id=settings.webauthn_rp_id, user_verification=_uv(settings)
    )
    return json.loads(options_to_json(options)), options.challenge


def credential_id_of(credential: dict[str, Any]) -> bytes:
    raw = credential.get("rawId") or credential.get("id")
    if not isinstance(raw, str):
        raise InvalidCredential()
    try:
        return base64url_to_bytes(raw)
    except ValueError as exc:
        raise InvalidCredential() from exc


def _transports(credential: dict[str, Any]) -> list[str]:
    response = credential.get("response")
    raw = response.get("transports") if isinstance(response, dict) else None
    allowed = {t.value for t in AuthenticatorTransport}
    return [t for t in raw if isinstance(t, str) and t in allowed] if isinstance(raw, list) else []


def verify_registration(
    settings: Settings, *, credential: dict[str, Any], challenge: bytes
) -> RegisteredCredential:
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origins,
            require_user_verification=settings.webauthn_require_user_verification,
        )
    except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
        raise InvalidCredential() from exc
    return RegisteredCredential(
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        aaguid=verified.aaguid,
        backup_eligible=verified.credential_device_type == CredentialDeviceType.MULTI_DEVICE,
        backup_state=verified.credential_backed_up,
        user_verified=verified.user_verified,
        transports=_transports(credential),
    )


def verify_authentication(
    settings: Settings,
    *,
    credential: dict[str, Any],
    challenge: bytes,
    public_key: bytes,
    sign_count: int,
) -> AuthenticatedCredential:
    try:
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=settings.webauthn_rp_id,
            expected_origin=settings.webauthn_origins,
            credential_public_key=public_key,
            credential_current_sign_count=sign_count,
            require_user_verification=settings.webauthn_require_user_verification,
        )
    except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
        raise InvalidCredential() from exc
    return AuthenticatedCredential(
        new_sign_count=verified.new_sign_count,
        backup_eligible=verified.credential_device_type == CredentialDeviceType.MULTI_DEVICE,
        backup_state=verified.credential_backed_up,
        user_verified=verified.user_verified,
    )
