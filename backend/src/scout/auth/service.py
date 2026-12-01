"""Authentication and account-recovery flows (Phase 04.2).

Every public method runs one database transaction and commits it. Failure events are
recorded in their own commit after the main work is rolled back, so failed attempts
are always logged.

Lock-out guards (architecture §9.1.1, approved decisions 3-5):
- A passkey revocation is refused if it would leave no active passkey registered
  under the *current* relying-party ID ("usable" passkey).
- Recovery sessions can register a replacement passkey and regenerate recovery codes.
- Regenerating codes invalidates the previous set in the same transaction.
- Throttling never locks recovery for more than 24 hours; operator recovery remains.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from scout.auth import throttle, webauthn_service
from scout.auth.errors import (
    Conflict,
    Forbidden,
    InvalidCredential,
    InvalidOrExpired,
    NotFound,
    Throttled,
)
from scout.auth.events import record_audit, record_security_event
from scout.auth.secrets import (
    RECOVERY_CODES_PER_BATCH,
    RecoveryCodeHasher,
    generate_recovery_code,
    hash_token,
    new_token,
    normalize_recovery_code,
)
from scout.auth.sessions import IssuedSession, create_session
from scout.clock import Clock
from scout.config import Settings
from scout.models import Passkey, RecoveryCode, Session, SetupToken, User, WebAuthnChallenge

CHALLENGE_LIFETIME = timedelta(minutes=5)
SETUP_TOKEN_MAX_LIFETIME = timedelta(minutes=30)
SETUP_TOKEN_PURPOSES = ("bootstrap", "operator_recovery")
NICKNAME_MAX = 60


@dataclass(frozen=True)
class AuthContext:
    """Who is making the request. ``session_id`` is None only for the dev shortcut."""

    user_id: uuid.UUID
    kind: str  # "full" | "recovery"
    session_id: uuid.UUID | None
    via_dev_token: bool = False


@dataclass(frozen=True)
class CeremonyOptions:
    challenge_id: uuid.UUID
    public_key: dict[str, Any]


@dataclass(frozen=True)
class IssuedSetupToken:
    token: str
    setup_token_id: uuid.UUID
    purpose: str
    expires_at: datetime


@dataclass(frozen=True)
class IssuedRecoveryCodes:
    codes: list[str]
    batch_id: uuid.UUID
    created_at: datetime


@dataclass(frozen=True)
class RecoveryCodesStatus:
    active_codes: int
    batch_created_at: datetime | None


def _clean_nickname(nickname: str | None, default: str) -> str:
    value = (nickname or "").strip() or default
    if len(value) > NICKNAME_MAX:
        raise Conflict(f"Passkey names can be at most {NICKNAME_MAX} characters.")
    return value


class AuthService:
    def __init__(
        self, db: AsyncSession, settings: Settings, clock: Clock, hasher: RecoveryCodeHasher
    ) -> None:
        self.db = db
        self.settings = settings
        self.clock = clock
        self.hasher = hasher

    # ------------------------------------------------------------------ helpers
    @property
    def rp_id(self) -> str:
        return self.settings.webauthn_rp_id

    async def get_user(self) -> User | None:
        return (await self.db.execute(select(User).limit(1))).scalar_one_or_none()

    async def _require_user(self) -> User:
        user = await self.get_user()
        if user is None:
            raise Forbidden("The account has not been set up yet.")
        return user

    async def any_passkey_exists(self) -> bool:
        return bool((await self.db.execute(select(func.count(Passkey.id)))).scalar_one())

    async def _fail_and_commit(self, error: Exception, **event: Any) -> None:
        """Roll back the attempted work, record the failure event, commit, re-raise."""
        await self.db.rollback()
        record_security_event(self.db, occurred_at=self.clock.now(), **event)
        await self.db.commit()
        raise error

    async def _new_challenge(
        self,
        purpose: str,
        challenge: bytes,
        *,
        session_id: uuid.UUID | None = None,
        setup_token_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        now = self.clock.now()
        row = WebAuthnChallenge(
            id=uuid.uuid4(),
            purpose=purpose,
            challenge=challenge,
            rp_id=self.rp_id,
            session_id=session_id,
            setup_token_id=setup_token_id,
            created_at=now,
            expires_at=now + CHALLENGE_LIFETIME,
        )
        self.db.add(row)
        return row.id

    async def _take_challenge(
        self, challenge_id: uuid.UUID, purpose: str, *, session_id: uuid.UUID | None = None
    ) -> WebAuthnChallenge:
        """Lock and return a usable challenge; it is marked used by the caller's commit."""
        now = self.clock.now()
        row = (
            await self.db.execute(
                select(WebAuthnChallenge)
                .where(WebAuthnChallenge.id == challenge_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if (
            row is None
            or row.purpose != purpose
            or row.used_at is not None
            or row.expires_at <= now
            or row.rp_id != self.rp_id
            or (purpose == "register" and row.session_id != session_id)
        ):
            raise InvalidOrExpired()
        row.used_at = now
        return row

    async def _active_setup_token(
        self, token: str, purpose: str, *, lock: bool = False
    ) -> SetupToken | None:
        query = select(SetupToken).where(SetupToken.token_hash == hash_token(token))
        if lock:
            query = query.with_for_update()
        row = (await self.db.execute(query)).scalar_one_or_none()
        now = self.clock.now()
        if (
            row is None
            or row.purpose != purpose
            or row.used_at is not None
            or row.revoked_at is not None
            or row.expires_at <= now
        ):
            return None
        return row

    async def _usable_passkey_count(self, user_id: uuid.UUID, *, excluding: uuid.UUID) -> int:
        return int(
            (
                await self.db.execute(
                    select(func.count(Passkey.id)).where(
                        Passkey.user_id == user_id,
                        Passkey.revoked_at.is_(None),
                        Passkey.rp_id == self.rp_id,
                        Passkey.id != excluding,
                    )
                )
            ).scalar_one()
        )

    def _new_passkey(
        self,
        user_id: uuid.UUID,
        registered: webauthn_service.RegisteredCredential,
        nickname: str,
        session_id: uuid.UUID | None,
    ) -> Passkey:
        now = self.clock.now()
        return Passkey(
            id=uuid.uuid4(),
            user_id=user_id,
            credential_id=registered.credential_id,
            public_key=registered.public_key,
            sign_count=registered.sign_count,
            rp_id=self.rp_id,
            transports=registered.transports,
            aaguid=registered.aaguid,
            backup_eligible=registered.backup_eligible,
            backup_state=registered.backup_state,
            flags_reported_at=now,
            user_verified=registered.user_verified,
            nickname=nickname,
            created_in_session_id=session_id,
            created_at=now,
        )

    # ------------------------------------------------------------ setup tokens
    async def issue_setup_token(
        self, *, purpose: str, issued_by: str, ttl: timedelta = SETUP_TOKEN_MAX_LIFETIME
    ) -> IssuedSetupToken:
        if purpose not in SETUP_TOKEN_PURPOSES:
            raise ValueError(f"unknown setup-token purpose {purpose!r}")
        if not timedelta(0) < ttl <= SETUP_TOKEN_MAX_LIFETIME:
            raise ValueError("setup tokens must expire within 30 minutes")
        if purpose == "bootstrap" and await self.any_passkey_exists():
            raise Conflict("Bootstrap is disabled because a passkey already exists.")
        if purpose == "operator_recovery" and await self.get_user() is None:
            raise Conflict("Operator recovery needs an existing account; use bootstrap.")
        now = self.clock.now()
        revoked = await self.db.execute(
            update(SetupToken)
            .where(
                SetupToken.purpose == purpose,
                SetupToken.used_at.is_(None),
                SetupToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        token = new_token()
        row = SetupToken(
            id=uuid.uuid4(),
            purpose=purpose,
            token_hash=hash_token(token),
            issued_by=issued_by,
            created_at=now,
            expires_at=now + ttl,
        )
        self.db.add(row)
        user = await self.get_user()
        record_security_event(
            self.db,
            occurred_at=now,
            type="setup_token_issued",
            user_id=user.id if user else None,
            purpose=purpose,
            setup_token_id=row.id,
            issued_by=issued_by,
            expires_at=row.expires_at,
            revoked_previous_tokens=int(getattr(revoked, "rowcount", 0) or 0),
        )
        record_audit(
            self.db,
            occurred_at=now,
            actor="operator",
            action="setup_token_issued",
            entity="setup_token",
            entity_id=row.id,
            purpose=purpose,
            issued_by=issued_by,
        )
        await self.db.commit()
        return IssuedSetupToken(token, row.id, purpose, row.expires_at)

    # ----------------------------------------------------------------- bootstrap
    async def bootstrap_options(self, setup_token: str) -> CeremonyOptions:
        if await self.any_passkey_exists():
            raise Conflict("Bootstrap is disabled because a passkey already exists.")
        token_row = await self._active_setup_token(setup_token, "bootstrap")
        if token_row is None:
            await self._fail_and_commit(
                InvalidOrExpired(),
                type="setup_token_rejected",
                purpose="bootstrap",
                reason="invalid_or_expired",
            )
        assert token_row is not None
        user = await self.get_user()
        if user is None:
            user = User(id=uuid.uuid4(), webauthn_user_handle=os.urandom(64))
            self.db.add(user)
            await self.db.flush()
        options, challenge = webauthn_service.registration_options(
            self.settings,
            user_handle=user.webauthn_user_handle,
            user_name="scout",
            exclude_credential_ids=[],
        )
        challenge_id = await self._new_challenge(
            "bootstrap", challenge, setup_token_id=token_row.id
        )
        await self.db.commit()
        return CeremonyOptions(challenge_id, options)

    async def bootstrap_verify(
        self, *, challenge_id: uuid.UUID, credential: dict[str, Any], nickname: str | None
    ) -> IssuedSession:
        name = _clean_nickname(nickname, "First passkey")
        challenge = await self._take_challenge(challenge_id, "bootstrap")
        token_row = (
            await self.db.execute(
                select(SetupToken)
                .where(SetupToken.id == challenge.setup_token_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        now = self.clock.now()
        if (
            token_row is None
            or token_row.used_at is not None
            or token_row.revoked_at is not None
            or token_row.expires_at <= now
        ):
            raise InvalidOrExpired()
        if await self.any_passkey_exists():
            raise Conflict("Bootstrap is disabled because a passkey already exists.")
        user = await self._require_user()
        try:
            registered = webauthn_service.verify_registration(
                self.settings, credential=credential, challenge=challenge.challenge
            )
        except InvalidCredential as exc:
            await self._fail_and_commit(
                exc, type="passkey_registration_failed", reason="bootstrap_verification_failed"
            )
            raise
        token_row.used_at = now
        issued = await create_session(
            self.db, user_id=user.id, kind="full", created_via="bootstrap", now=now
        )
        passkey = self._new_passkey(user.id, registered, name, issued.session.id)
        self.db.add(passkey)
        record_security_event(
            self.db,
            occurred_at=now,
            type="setup_token_consumed",
            user_id=user.id,
            session_id=issued.session.id,
            purpose="bootstrap",
            setup_token_id=token_row.id,
        )
        self._passkey_added_records(user.id, issued.session.id, passkey, now)
        await self.db.commit()
        return issued

    def _passkey_added_records(
        self, user_id: uuid.UUID, session_id: uuid.UUID | None, passkey: Passkey, now: datetime
    ) -> None:
        record_security_event(
            self.db,
            occurred_at=now,
            type="passkey_added",
            user_id=user_id,
            session_id=session_id,
            passkey_id=passkey.id,
            nickname=passkey.nickname,
            rp_id=passkey.rp_id,
            backup_eligible=passkey.backup_eligible,
            backup_state=passkey.backup_state,
        )
        record_audit(
            self.db,
            occurred_at=now,
            actor="user",
            action="passkey_added",
            entity="passkey",
            entity_id=passkey.id,
            rp_id=passkey.rp_id,
        )

    # --------------------------------------------------------------------- login
    async def login_options(self) -> CeremonyOptions:
        options, challenge = webauthn_service.authentication_options(self.settings)
        challenge_id = await self._new_challenge("login", challenge)
        await self.db.commit()
        return CeremonyOptions(challenge_id, options)

    async def login_verify(
        self, *, challenge_id: uuid.UUID, credential: dict[str, Any]
    ) -> IssuedSession:
        now = self.clock.now()
        locked = await throttle.locked_until(self.db, "login", now)
        if locked is not None:
            record_security_event(self.db, occurred_at=now, type="login_throttled")
            await self.db.commit()
            raise Throttled(locked)
        challenge = await self._take_challenge(challenge_id, "login")
        reason: str | None = None
        try:
            credential_id: bytes | None = webauthn_service.credential_id_of(credential)
        except InvalidCredential:
            credential_id = None
        passkey = None
        if credential_id is not None:
            passkey = (
                await self.db.execute(
                    select(Passkey).where(
                        Passkey.credential_id == credential_id, Passkey.revoked_at.is_(None)
                    )
                )
            ).scalar_one_or_none()
        verified: webauthn_service.AuthenticatedCredential | None = None
        if credential_id is None:
            reason = "malformed_credential"
        elif passkey is None:
            reason = "unknown_credential"
        elif passkey.rp_id != self.rp_id:
            reason = "passkey_registered_for_other_site"
        else:
            try:
                verified = webauthn_service.verify_authentication(
                    self.settings,
                    credential=credential,
                    challenge=challenge.challenge,
                    public_key=passkey.public_key,
                    sign_count=passkey.sign_count,
                )
            except InvalidCredential:
                reason = "verification_failed"
        if verified is None or passkey is None:
            state = await throttle.record_failure(self.db, "login", now)
            record_security_event(
                self.db,
                occurred_at=now,
                type="login_failed",
                reason=reason,
                failures=state.failures,
                locked_until=state.locked_until,
            )
            await self.db.commit()  # keeps the challenge consumed
            raise InvalidCredential()
        passkey.sign_count = verified.new_sign_count
        passkey.backup_eligible = verified.backup_eligible
        passkey.backup_state = verified.backup_state
        passkey.flags_reported_at = now
        passkey.user_verified = verified.user_verified
        passkey.last_used_at = now
        await throttle.reset(self.db, "login", now)
        issued = await create_session(
            self.db, user_id=passkey.user_id, kind="full", created_via="passkey", now=now
        )
        record_security_event(
            self.db,
            occurred_at=now,
            type="login_succeeded",
            user_id=passkey.user_id,
            session_id=issued.session.id,
            passkey_id=passkey.id,
            backup_eligible=passkey.backup_eligible,
            backup_state=passkey.backup_state,
        )
        await self.db.commit()
        return issued

    # ------------------------------------------------------------------ recovery
    async def recovery_code_verify(self, code: str) -> IssuedSession:
        now = self.clock.now()
        locked = await throttle.locked_until(self.db, "recovery", now)
        if locked is not None:
            record_security_event(
                self.db, occurred_at=now, type="recovery_throttled", purpose="recovery_code"
            )
            await self.db.commit()
            raise Throttled(locked)
        user = await self.get_user()
        normalized = normalize_recovery_code(code)
        match: RecoveryCode | None = None
        candidates: list[RecoveryCode] = []
        if user is not None and normalized is not None:
            candidates = list(
                (
                    await self.db.execute(
                        select(RecoveryCode)
                        .where(
                            RecoveryCode.user_id == user.id,
                            RecoveryCode.used_at.is_(None),
                            RecoveryCode.invalidated_at.is_(None),
                        )
                        .with_for_update()
                    )
                ).scalars()
            )
            for candidate in candidates:
                if await asyncio.to_thread(self.hasher.verify, candidate.code_hash, normalized):
                    match = candidate
                    break
        if match is None or user is None:
            state = await throttle.record_failure(self.db, "recovery", now)
            record_security_event(
                self.db,
                occurred_at=now,
                type="recovery_code_failed",
                user_id=user.id if user else None,
                failures=state.failures,
                locked_until=state.locked_until,
            )
            await self.db.commit()
            raise InvalidCredential("The recovery code is not valid.")
        match.used_at = now
        await throttle.reset(self.db, "recovery", now)
        issued = await create_session(
            self.db, user_id=user.id, kind="recovery", created_via="recovery_code", now=now
        )
        record_security_event(
            self.db,
            occurred_at=now,
            type="recovery_code_used",
            user_id=user.id,
            session_id=issued.session.id,
            batch_id=match.batch_id,
            remaining_codes=len(candidates) - 1,
        )
        record_audit(
            self.db,
            occurred_at=now,
            actor="user",
            action="recovery_code_used",
            entity="recovery_code",
            entity_id=match.id,
            remaining_codes=len(candidates) - 1,
        )
        await self.db.commit()
        return issued

    async def operator_recovery_verify(self, token: str) -> IssuedSession:
        now = self.clock.now()
        locked = await throttle.locked_until(self.db, "operator_recovery", now)
        if locked is not None:
            record_security_event(
                self.db, occurred_at=now, type="recovery_throttled", purpose="operator_recovery"
            )
            await self.db.commit()
            raise Throttled(locked)
        token_row = await self._active_setup_token(token, "operator_recovery", lock=True)
        user = await self.get_user()
        if token_row is None or user is None:
            state = await throttle.record_failure(self.db, "operator_recovery", now)
            record_security_event(
                self.db,
                occurred_at=now,
                type="setup_token_rejected",
                purpose="operator_recovery",
                reason="invalid_or_expired",
                failures=state.failures,
                locked_until=state.locked_until,
            )
            await self.db.commit()
            raise InvalidOrExpired()
        token_row.used_at = now
        await throttle.reset(self.db, "operator_recovery", now)
        issued = await create_session(
            self.db, user_id=user.id, kind="recovery", created_via="operator_recovery", now=now
        )
        record_security_event(
            self.db,
            occurred_at=now,
            type="setup_token_consumed",
            user_id=user.id,
            session_id=issued.session.id,
            purpose="operator_recovery",
            setup_token_id=token_row.id,
        )
        await self.db.commit()
        return issued

    # ------------------------------------------------------------------ passkeys
    async def list_passkeys(self, ctx: AuthContext) -> list[Passkey]:
        rows = await self.db.execute(
            select(Passkey)
            .where(Passkey.user_id == ctx.user_id, Passkey.revoked_at.is_(None))
            .order_by(Passkey.created_at)
        )
        return list(rows.scalars())

    async def passkey_options(self, ctx: AuthContext) -> CeremonyOptions:
        user = await self._require_user()
        existing = [p.credential_id for p in await self.list_passkeys(ctx) if p.rp_id == self.rp_id]
        options, challenge = webauthn_service.registration_options(
            self.settings,
            user_handle=user.webauthn_user_handle,
            user_name="scout",
            exclude_credential_ids=existing,
        )
        challenge_id = await self._new_challenge("register", challenge, session_id=ctx.session_id)
        await self.db.commit()
        return CeremonyOptions(challenge_id, options)

    async def passkey_verify(
        self,
        ctx: AuthContext,
        *,
        challenge_id: uuid.UUID,
        credential: dict[str, Any],
        nickname: str | None,
    ) -> Passkey:
        name = _clean_nickname(nickname, "Passkey")
        challenge = await self._take_challenge(challenge_id, "register", session_id=ctx.session_id)
        try:
            registered = webauthn_service.verify_registration(
                self.settings, credential=credential, challenge=challenge.challenge
            )
        except InvalidCredential as exc:
            await self._fail_and_commit(
                exc,
                type="passkey_registration_failed",
                user_id=ctx.user_id,
                session_id=ctx.session_id,
                reason="verification_failed",
            )
            raise
        duplicate = (
            await self.db.execute(
                select(Passkey.id).where(Passkey.credential_id == registered.credential_id)
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise Conflict("This passkey is already registered.")
        now = self.clock.now()
        passkey = self._new_passkey(ctx.user_id, registered, name, ctx.session_id)
        self.db.add(passkey)
        self._passkey_added_records(ctx.user_id, ctx.session_id, passkey, now)
        await self.db.commit()
        return passkey

    async def rename_passkey(
        self, ctx: AuthContext, passkey_id: uuid.UUID, nickname: str
    ) -> Passkey:
        passkey = await self.db.get(Passkey, passkey_id)
        if passkey is None or passkey.user_id != ctx.user_id or passkey.revoked_at is not None:
            raise NotFound()
        passkey.nickname = _clean_nickname(nickname, passkey.nickname)
        record_security_event(
            self.db,
            occurred_at=self.clock.now(),
            type="passkey_renamed",
            user_id=ctx.user_id,
            session_id=ctx.session_id,
            passkey_id=passkey.id,
            nickname=passkey.nickname,
        )
        await self.db.commit()
        return passkey

    async def revoke_passkey(self, ctx: AuthContext, passkey_id: uuid.UUID) -> None:
        # Lock the user's passkeys so concurrent revocations can't both pass the guard.
        rows = list(
            (
                await self.db.execute(
                    select(Passkey)
                    .where(Passkey.user_id == ctx.user_id, Passkey.revoked_at.is_(None))
                    .with_for_update()
                )
            ).scalars()
        )
        target = next((p for p in rows if p.id == passkey_id), None)
        if target is None:
            raise NotFound()
        if await self._usable_passkey_count(ctx.user_id, excluding=target.id) == 0:
            raise Conflict(
                "You can't revoke your last usable passkey. Register a replacement passkey "
                "first, then revoke this one."
            )
        now = self.clock.now()
        target.revoked_at = now
        record_security_event(
            self.db,
            occurred_at=now,
            type="passkey_revoked",
            user_id=ctx.user_id,
            session_id=ctx.session_id,
            passkey_id=target.id,
            rp_id=target.rp_id,
            session_kind=ctx.kind,
        )
        record_audit(
            self.db,
            occurred_at=now,
            actor="user",
            action="passkey_revoked",
            entity="passkey",
            entity_id=target.id,
            session_kind=ctx.kind,
        )
        await self.db.commit()

    # ------------------------------------------------------------ recovery codes
    async def recovery_codes_status(self, ctx: AuthContext) -> RecoveryCodesStatus:
        active = (
            await self.db.execute(
                select(func.count(RecoveryCode.id), func.max(RecoveryCode.created_at)).where(
                    RecoveryCode.user_id == ctx.user_id,
                    RecoveryCode.used_at.is_(None),
                    RecoveryCode.invalidated_at.is_(None),
                )
            )
        ).one()
        return RecoveryCodesStatus(int(active[0]), active[1])

    async def regenerate_recovery_codes(self, ctx: AuthContext) -> IssuedRecoveryCodes:
        # Serialize regeneration on the (single) user row.
        await self.db.execute(select(User.id).where(User.id == ctx.user_id).with_for_update())
        now = self.clock.now()
        invalidated = await self.db.execute(
            update(RecoveryCode)
            .where(
                RecoveryCode.user_id == ctx.user_id,
                RecoveryCode.used_at.is_(None),
                RecoveryCode.invalidated_at.is_(None),
            )
            .values(invalidated_at=now)
        )
        batch_id = uuid.uuid4()
        codes = [generate_recovery_code() for _ in range(RECOVERY_CODES_PER_BATCH)]
        for code in codes:
            normalized = normalize_recovery_code(code)
            assert normalized is not None
            code_hash = await asyncio.to_thread(self.hasher.hash, normalized)
            self.db.add(
                RecoveryCode(
                    id=uuid.uuid4(),
                    user_id=ctx.user_id,
                    batch_id=batch_id,
                    code_hash=code_hash,
                    created_at=now,
                )
            )
        invalidated_count = int(getattr(invalidated, "rowcount", 0) or 0)
        record_security_event(
            self.db,
            occurred_at=now,
            type="recovery_codes_generated",
            user_id=ctx.user_id,
            session_id=ctx.session_id,
            batch_id=batch_id,
            codes_generated=len(codes),
            codes_invalidated=invalidated_count,
            session_kind=ctx.kind,
        )
        record_audit(
            self.db,
            occurred_at=now,
            actor="user",
            action="recovery_codes_generated",
            entity="recovery_code_batch",
            entity_id=batch_id,
            codes_invalidated=invalidated_count,
        )
        await self.db.commit()
        return IssuedRecoveryCodes(codes, batch_id, now)

    # ------------------------------------------------------------------ sessions
    async def list_sessions(self, ctx: AuthContext) -> list[Session]:
        now = self.clock.now()
        rows = await self.db.execute(
            select(Session)
            .where(
                Session.user_id == ctx.user_id,
                Session.revoked_at.is_(None),
                Session.idle_expires_at > now,
                Session.absolute_expires_at > now,
            )
            .order_by(Session.created_at)
        )
        return list(rows.scalars())

    async def revoke_session(
        self, ctx: AuthContext, session_id: uuid.UUID, *, reason: str = "revoked_by_user"
    ) -> None:
        target = await self.db.get(Session, session_id, with_for_update=True)
        if target is None or target.user_id != ctx.user_id or target.revoked_at is not None:
            raise NotFound()
        now = self.clock.now()
        target.revoked_at = now
        target.revoked_reason = reason
        record_security_event(
            self.db,
            occurred_at=now,
            type="logout" if reason == "logout" else "session_revoked",
            user_id=ctx.user_id,
            session_id=ctx.session_id,
            target_session_id=target.id,
            session_kind=target.kind,
        )
        await self.db.commit()
