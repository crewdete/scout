"""Phase 04.2: authentication and account recovery (database tests)."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from scout.auth.sessions import session_cookie_name
from scout.config import Settings
from tests.conftest import (
    ORIGIN,
    FakeClock,
    auth_settings_for,
    csrf_headers,
    issue_setup_token,
    make_client,
    sql,
)
from tests.webauthn_authenticator import SoftwareAuthenticator

pytestmark = pytest.mark.db

CODE_PATTERN = re.compile(r"^[0-9A-HJKMNP-TV-Z]{5}(-[0-9A-HJKMNP-TV-Z]{5}){3}$")


# ------------------------------------------------------------------- helpers
def new_authenticator(**kwargs: Any) -> SoftwareAuthenticator:
    kwargs.setdefault("origin", ORIGIN)
    kwargs.setdefault("rp_id", "localhost")
    return SoftwareAuthenticator(**kwargs)


def bootstrap(
    client: TestClient,
    settings: Settings,
    clock: FakeClock,
    authenticator: SoftwareAuthenticator,
    nickname: str = "Phone",
) -> dict[str, Any]:
    token = issue_setup_token(settings, clock, "bootstrap").token
    options = client.post("/v1/auth/bootstrap/options", json={"setup_token": token})
    assert options.status_code == 200, options.text
    body = options.json()
    verify = client.post(
        "/v1/auth/bootstrap/verify",
        json={
            "challenge_id": body["challenge_id"],
            "credential": authenticator.register(body["public_key"]),
            "nickname": nickname,
        },
    )
    assert verify.status_code == 200, verify.text
    result: dict[str, Any] = verify.json()
    return result


def login(client: TestClient, authenticator: SoftwareAuthenticator) -> Any:
    options = client.post("/v1/auth/login/options").json()
    return client.post(
        "/v1/auth/login/verify",
        json={
            "challenge_id": options["challenge_id"],
            "credential": authenticator.assert_(options["public_key"]),
        },
    )


def add_passkey(
    client: TestClient,
    settings: Settings,
    authenticator: SoftwareAuthenticator,
    nickname: str = "Laptop",
) -> Any:
    headers = csrf_headers(client, settings)
    options = client.post("/v1/auth/passkeys/options", headers=headers)
    assert options.status_code == 200, options.text
    body = options.json()
    return client.post(
        "/v1/auth/passkeys/verify",
        headers=headers,
        json={
            "challenge_id": body["challenge_id"],
            "credential": authenticator.register(body["public_key"]),
            "nickname": nickname,
        },
    )


def generate_codes(client: TestClient, settings: Settings) -> list[str]:
    response = client.post("/v1/auth/recovery-codes", headers=csrf_headers(client, settings))
    assert response.status_code == 201, response.text
    assert response.headers["cache-control"] == "no-store"
    codes: list[str] = response.json()["codes"]
    return codes


def event_types(settings: Settings) -> list[str]:
    return [r[0] for r in sql(settings, "SELECT type FROM security_events ORDER BY id")]


# ------------------------------------------------------------------ bootstrap
def test_account_status_before_and_after_bootstrap(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    assert auth_client.get("/v1/auth/status").json() == {"account_initialized": False}
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    assert auth_client.get("/v1/auth/status").json() == {"account_initialized": True}


def test_bootstrap_creates_full_session_with_secure_cookies(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    result = bootstrap(auth_client, auth_settings, clock, new_authenticator())
    assert result["session"]["kind"] == "full"
    assert result["session"]["created_via"] == "bootstrap"
    assert result["next_steps"] == ["generate_recovery_codes", "register_second_passkey"]
    cookies = {c.name: c for c in auth_client.cookies.jar}
    session_cookie = cookies["__Host-scout_session"]
    csrf_cookie = cookies["__Host-scout_csrf"]
    assert session_cookie.secure and session_cookie.path == "/"
    assert session_cookie.has_nonstandard_attr("HttpOnly")
    assert not csrf_cookie.has_nonstandard_attr("HttpOnly")  # frontend must read it
    assert csrf_cookie.value == result["csrf_token"]
    me = auth_client.get("/v1/auth/session")
    assert me.status_code == 200 and me.json()["kind"] == "full"
    assert event_types(auth_settings) == [
        "setup_token_issued",
        "setup_token_consumed",
        "passkey_added",
    ]


def test_bootstrap_token_is_single_use_and_disabled_after_first_passkey(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    token = issue_setup_token(auth_settings, clock, "bootstrap").token
    first = auth_client.post("/v1/auth/bootstrap/options", json={"setup_token": token}).json()
    auth_client.post(
        "/v1/auth/bootstrap/verify",
        json={
            "challenge_id": first["challenge_id"],
            "credential": new_authenticator().register(first["public_key"]),
        },
    ).raise_for_status()
    again = auth_client.post("/v1/auth/bootstrap/options", json={"setup_token": token})
    assert again.status_code == 409  # bootstrap disabled once a passkey exists
    from scout.auth.errors import Conflict

    with pytest.raises(Conflict):
        issue_setup_token(auth_settings, clock, "bootstrap")


def test_bootstrap_token_expires_and_is_superseded(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    old = issue_setup_token(auth_settings, clock, "bootstrap").token
    new = issue_setup_token(auth_settings, clock, "bootstrap").token
    assert (
        auth_client.post("/v1/auth/bootstrap/options", json={"setup_token": old}).status_code == 400
    )
    clock.advance(minutes=31)
    assert (
        auth_client.post("/v1/auth/bootstrap/options", json={"setup_token": new}).status_code == 400
    )
    assert "setup_token_rejected" in event_types(auth_settings)


def test_setup_token_cannot_exceed_30_minutes_or_cross_purposes(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    from datetime import timedelta

    with pytest.raises(ValueError, match="30 minutes"):
        issue_setup_token(auth_settings, clock, "bootstrap", ttl=timedelta(minutes=31))
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    operator = issue_setup_token(auth_settings, clock, "operator_recovery").token
    # An operator-recovery token is not a bootstrap token.
    assert (
        auth_client.post("/v1/auth/bootstrap/options", json={"setup_token": operator}).status_code
        == 409
    )


def test_setup_tokens_are_stored_only_as_hashes(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    issued = issue_setup_token(auth_settings, clock, "bootstrap")
    rows = sql(auth_settings, "SELECT token_hash FROM setup_tokens")
    assert len(rows) == 1 and len(bytes(rows[0][0])) == 32
    assert issued.token.encode() not in bytes(rows[0][0])


# ---------------------------------------------------------------------- login
def test_passkey_login_and_backup_flags(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    device = new_authenticator(backup_eligible=True, backup_state=False)
    bootstrap(auth_client, auth_settings, clock, device)
    with make_client(auth_settings, clock) as other:
        device.backup_state = True  # authenticator now reports the passkey as backed up
        response = login(other, device)
        assert response.status_code == 200, response.text
        assert response.json()["session"]["kind"] == "full"
        passkeys = other.get("/v1/auth/passkeys").json()
    assert len(passkeys) == 1
    info = passkeys[0]
    assert info["backup_eligible"] is True and info["backup_state"] is True
    assert info["backup_status"] == "backed_up"
    assert "cannot confirm" in info["backup_description"]
    assert "synced" not in info["backup_status"]
    assert sql(auth_settings, "SELECT sign_count FROM passkeys")[0][0] == device.sign_count


def test_device_bound_passkey_is_described_accurately(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(
        auth_client,
        auth_settings,
        clock,
        new_authenticator(backup_eligible=False, backup_state=False),
    )
    info = auth_client.get("/v1/auth/passkeys").json()[0]
    assert info["backup_status"] == "device_bound"
    assert "cannot be backed up" in info["backup_description"]


def test_login_failures_are_recorded_and_throttled(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    stranger = new_authenticator()  # never registered
    with make_client(auth_settings, clock) as other:
        for _ in range(10):
            assert login(other, stranger).status_code == 401
        throttled = login(other, stranger)
        assert throttled.status_code == 429
        assert int(throttled.headers["retry-after"]) > 0
    assert event_types(auth_settings).count("login_failed") == 10
    assert "login_throttled" in event_types(auth_settings)


def test_login_challenge_is_single_use(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    device = new_authenticator()
    bootstrap(auth_client, auth_settings, clock, device)
    options = auth_client.post("/v1/auth/login/options").json()
    payload = {
        "challenge_id": options["challenge_id"],
        "credential": device.assert_(options["public_key"]),
    }
    assert auth_client.post("/v1/auth/login/verify", json=payload).status_code == 200
    assert auth_client.post("/v1/auth/login/verify", json=payload).status_code == 400


# ------------------------------------------------------------------- sessions
def test_full_session_idle_and_absolute_expiry(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    # Activity every 20 days keeps the session alive...
    for _ in range(8):  # 160 days
        clock.advance(days=20)
        assert auth_client.get("/v1/auth/session").status_code == 200
    # ...but never past 180 days after creation, regardless of activity.
    clock.advance(days=20)
    assert auth_client.get("/v1/auth/session").status_code == 401


def test_full_session_expires_after_30_idle_days(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    clock.advance(days=29)
    assert auth_client.get("/v1/auth/session").status_code == 200
    clock.advance(days=30, seconds=1)
    assert auth_client.get("/v1/auth/session").status_code == 401


def test_logout_revokes_session(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    token = auth_client.cookies.get(session_cookie_name(auth_settings))
    assert (
        auth_client.post(
            "/v1/auth/logout", headers=csrf_headers(auth_client, auth_settings)
        ).status_code
        == 204
    )
    auth_client.cookies.set(session_cookie_name(auth_settings), token or "")
    assert auth_client.get("/v1/auth/session").status_code == 401
    assert "logout" in event_types(auth_settings)


def test_state_changing_requests_need_csrf_token_and_allowed_origin(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    assert auth_client.post("/v1/auth/passkeys/options").status_code == 403
    bad = {"X-CSRF-Token": "wrong"}
    assert auth_client.post("/v1/auth/passkeys/options", headers=bad).status_code == 403
    cross_site = {**csrf_headers(auth_client, auth_settings), "Origin": "https://evil.example"}
    assert auth_client.post("/v1/auth/passkeys/options", headers=cross_site).status_code == 403
    same_site = {**csrf_headers(auth_client, auth_settings), "Origin": ORIGIN}
    assert auth_client.post("/v1/auth/passkeys/options", headers=same_site).status_code == 200
    # Pre-auth endpoints are origin-checked too (login CSRF).
    assert (
        auth_client.post(
            "/v1/auth/login/options", headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )


# -------------------------------------------------------------- recovery codes
def test_recovery_codes_format_hashing_and_regeneration(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    codes = generate_codes(auth_client, auth_settings)
    assert len(codes) == 10 and len(set(codes)) == 10
    assert all(CODE_PATTERN.match(c) and len(c.replace("-", "")) == 20 for c in codes)
    hashes = [r[0] for r in sql(auth_settings, "SELECT code_hash FROM recovery_codes")]
    assert all(h.startswith("$argon2id$") for h in hashes)
    assert not any(c.replace("-", "") in h for c in codes for h in hashes)
    assert auth_client.get("/v1/auth/recovery-codes").json()["active_codes"] == 10

    new_codes = generate_codes(auth_client, auth_settings)
    assert auth_client.get("/v1/auth/recovery-codes").json()["active_codes"] == 10
    with make_client(auth_settings, clock) as other:
        # Previous set no longer works; new set does.
        assert other.post("/v1/auth/recovery/verify", json={"code": codes[0]}).status_code == 401
        assert (
            other.post("/v1/auth/recovery/verify", json={"code": new_codes[0]}).status_code == 200
        )


def test_recovery_code_is_single_use_and_input_is_normalized(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    code = generate_codes(auth_client, auth_settings)[0]
    sloppy = code.lower().replace("-", " ").replace("0", "o")
    with make_client(auth_settings, clock) as other:
        first = other.post("/v1/auth/recovery/verify", json={"code": sloppy})
        assert first.status_code == 200, first.text
        assert first.json()["session"]["kind"] == "recovery"
        assert other.post("/v1/auth/recovery/verify", json={"code": code}).status_code == 401
    assert auth_client.get("/v1/auth/recovery-codes").json()["active_codes"] == 9


def test_recovery_session_permissions(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    code = generate_codes(auth_client, auth_settings)[0]
    with make_client(auth_settings, clock) as recovery:
        recovery.post("/v1/auth/recovery/verify", json={"code": code}).raise_for_status()
        headers = csrf_headers(recovery, auth_settings)
        session = recovery.get("/v1/auth/session").json()
        assert session["kind"] == "recovery"
        assert "register_passkey" in session["permissions"]
        # Allowed: passkey list/registration, code regeneration, sessions.
        assert recovery.get("/v1/auth/passkeys").status_code == 200
        assert add_passkey(recovery, auth_settings, new_authenticator()).status_code == 201
        assert recovery.post("/v1/auth/recovery-codes", headers=headers).status_code == 201
        assert recovery.get("/v1/auth/sessions").status_code == 200
        # Not allowed: anything that needs a full session.
        passkey_id = recovery.get("/v1/auth/passkeys").json()[0]["id"]
        renamed = recovery.patch(
            f"/v1/auth/passkeys/{passkey_id}", json={"nickname": "x"}, headers=headers
        )
        assert renamed.status_code == 403 and renamed.json()["error"] == "full_session_required"
        events = recovery.get("/v1/auth/security-events")
        assert events.status_code == 403


def test_recovery_session_has_fixed_30_minute_lifetime(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    code = generate_codes(auth_client, auth_settings)[0]
    with make_client(auth_settings, clock) as recovery:
        recovery.post("/v1/auth/recovery/verify", json={"code": code}).raise_for_status()
        clock.advance(minutes=20)
        assert recovery.get("/v1/auth/session").status_code == 200  # activity doesn't extend it
        clock.advance(minutes=10, seconds=1)
        assert recovery.get("/v1/auth/session").status_code == 401


def test_last_usable_passkey_cannot_be_revoked_but_replacement_flow_works(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    code = generate_codes(auth_client, auth_settings)[0]
    old_id = auth_client.get("/v1/auth/passkeys").json()[0]["id"]
    headers = csrf_headers(auth_client, auth_settings)
    refused = auth_client.delete(f"/v1/auth/passkeys/{old_id}", headers=headers)
    assert refused.status_code == 409 and "Register a replacement" in refused.json()["message"]

    # Lost device: recover, register a replacement, then revoke the old passkey.
    replacement = new_authenticator()
    with make_client(auth_settings, clock) as recovery:
        recovery.post("/v1/auth/recovery/verify", json={"code": code}).raise_for_status()
        rh = csrf_headers(recovery, auth_settings)
        assert recovery.delete(f"/v1/auth/passkeys/{old_id}", headers=rh).status_code == 409
        assert add_passkey(recovery, auth_settings, replacement, "New phone").status_code == 201
        assert recovery.delete(f"/v1/auth/passkeys/{old_id}", headers=rh).status_code == 204
        new_id = recovery.get("/v1/auth/passkeys").json()[0]["id"]
        assert recovery.delete(f"/v1/auth/passkeys/{new_id}", headers=rh).status_code == 409
    with make_client(auth_settings, clock) as fresh:
        assert login(fresh, replacement).status_code == 200
    assert "passkey_revoked" in event_types(auth_settings)


def test_recovery_code_throttle_schedule(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    good = generate_codes(auth_client, auth_settings)[0]
    wrong = "AAAAA-AAAAA-AAAAA-AAAAA"
    with make_client(auth_settings, clock) as attacker:

        def attempt(code: str) -> int:
            return attacker.post("/v1/auth/recovery/verify", json={"code": code}).status_code

        for _ in range(4):
            assert attempt(wrong) == 401  # no delay yet
        assert attempt(wrong) == 401  # 5th failure -> 1 minute delay
        assert attempt(good) == 429  # even a correct code is not evaluated while locked
        expected_delays = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 1440, 1440]
        for minutes in expected_delays:
            clock.advance(minutes=minutes, seconds=-1)
            assert attempt(wrong) == 429
            clock.advance(seconds=1)
            assert attempt(wrong) == 401  # next failure doubles the delay (capped at 24 h)
        clock.advance(hours=24)
        assert attempt(good) == 200  # success resets the counter
    failures = sql(auth_settings, "SELECT failures FROM auth_throttles WHERE key = 'recovery'")
    assert failures[0][0] == 0
    assert "recovery_throttled" in event_types(auth_settings)


# ---------------------------------------------------------- operator recovery
def test_operator_recovery_token_flow(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    token = issue_setup_token(auth_settings, clock, "operator_recovery").token
    with make_client(auth_settings, clock) as op:
        response = op.post("/v1/auth/operator-recovery/verify", json={"token": token})
        assert response.status_code == 200, response.text
        assert response.json()["session"]["kind"] == "recovery"
        assert response.json()["session"]["created_via"] == "operator_recovery"
        assert add_passkey(op, auth_settings, new_authenticator()).status_code == 201
        again = op.post("/v1/auth/operator-recovery/verify", json={"token": token})
        assert again.status_code == 400  # single use
    types = event_types(auth_settings)
    assert types.count("setup_token_issued") == 2 and types.count("setup_token_consumed") == 2


# ------------------------------------------------------------ domain migration
def test_old_site_passkeys_cannot_authenticate_after_domain_change(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock, test_database_url: str
) -> None:
    old_device = new_authenticator()
    bootstrap(auth_client, auth_settings, clock, old_device)
    code = generate_codes(auth_client, auth_settings)[0]

    new_origin = "https://scout.example"
    migrated = auth_settings_for(
        test_database_url, webauthn_rp_id="scout.example", webauthn_origins=[new_origin]
    )
    with make_client(migrated, clock) as client:
        # Old passkey is presented on the new site (as a browser could): rejected.
        old_device.origin = new_origin
        assert login(client, old_device).status_code == 401
        # Recovery codes are domain-independent.
        client.post("/v1/auth/recovery/verify", json={"code": code}).raise_for_status()
        headers = csrf_headers(client, migrated)
        listed = client.get("/v1/auth/passkeys").json()
        assert listed[0]["usable_on_this_site"] is False
        # The old passkey can't be revoked until a usable one exists for this site.
        assert (
            client.delete(f"/v1/auth/passkeys/{listed[0]['id']}", headers=headers).status_code
            == 409
        )
        new_device = SoftwareAuthenticator(origin=new_origin, rp_id="scout.example")
        assert add_passkey(client, migrated, new_device).status_code == 201
        assert (
            client.delete(f"/v1/auth/passkeys/{listed[0]['id']}", headers=headers).status_code
            == 204
        )
    with make_client(migrated, clock) as client:
        assert login(client, new_device).status_code == 200
    reasons = [
        r[0]
        for r in sql(
            auth_settings,
            "SELECT details->>'reason' FROM security_events WHERE type = 'login_failed'",
        )
    ]
    assert reasons == ["passkey_registered_for_other_site"]


# ---------------------------------------------------------- dev shortcut
def test_development_shortcut(fresh_db: object, clock: FakeClock, test_database_url: str) -> None:
    token = "d" * 40
    settings = auth_settings_for(test_database_url, dev_auth_token=token)
    with make_client(settings, clock) as client:
        bootstrap(client, settings, clock, new_authenticator())
    with make_client(settings, clock) as client:
        assert client.get("/v1/auth/passkeys").status_code == 401
        good = {"Authorization": f"Bearer {token}"}
        assert client.get("/v1/auth/passkeys", headers=good).status_code == 200
        bad = {"Authorization": "Bearer " + "x" * 40}
        assert client.get("/v1/auth/passkeys", headers=bad).status_code == 401


# ------------------------------------------------------ database protections
def test_single_user_enforced_by_database(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    from sqlalchemy.exc import IntegrityError

    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    with pytest.raises(IntegrityError, match="uq_users_singleton"):
        sql(auth_settings, "INSERT INTO users (webauthn_user_handle) VALUES ('\\x01')")
    with pytest.raises(IntegrityError, match="ck_users_single_user"):
        sql(
            auth_settings,
            "INSERT INTO users (singleton, webauthn_user_handle) VALUES (false, '\\x02')",
        )


@pytest.mark.parametrize("table", ["security_events", "audit_log"])
def test_security_records_are_append_only(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock, table: str
) -> None:
    from sqlalchemy.exc import DBAPIError

    bootstrap(auth_client, auth_settings, clock, new_authenticator())
    assert sql(auth_settings, f"SELECT count(*) FROM {table}")[0][0] > 0  # noqa: S608
    for statement in (
        f"UPDATE {table} SET details = '{{}}'::jsonb",  # noqa: S608
        f"DELETE FROM {table}",  # noqa: S608
        f"TRUNCATE {table} CASCADE",  # CASCADE gets past FK checks to the trigger
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            sql(auth_settings, statement)


def test_no_secrets_in_security_events_or_audit_log(
    auth_client: TestClient, auth_settings: Settings, clock: FakeClock
) -> None:
    secrets_seen: list[str] = []
    bootstrap_token = issue_setup_token(auth_settings, clock, "bootstrap").token
    secrets_seen.append(bootstrap_token)
    options = auth_client.post(
        "/v1/auth/bootstrap/options", json={"setup_token": bootstrap_token}
    ).json()
    device = new_authenticator()
    created = auth_client.post(
        "/v1/auth/bootstrap/verify",
        json={
            "challenge_id": options["challenge_id"],
            "credential": device.register(options["public_key"]),
        },
    ).json()
    secrets_seen += [
        created["csrf_token"],
        auth_client.cookies.get(session_cookie_name(auth_settings)) or "",
    ]
    secrets_seen.append(options["public_key"]["challenge"])
    codes = generate_codes(auth_client, auth_settings)
    secrets_seen += codes + [c.replace("-", "") for c in codes]
    operator = issue_setup_token(auth_settings, clock, "operator_recovery").token
    secrets_seen.append(operator)
    with make_client(auth_settings, clock) as other:
        other.post("/v1/auth/recovery/verify", json={"code": codes[0]}).raise_for_status()
        secrets_seen.append(other.cookies.get(session_cookie_name(auth_settings)) or "")
        other.post("/v1/auth/recovery/verify", json={"code": "WRONG-CODE0-00000-00000"})
        other.post("/v1/auth/operator-recovery/verify", json={"token": operator})
    dump = json.dumps(
        [list(map(str, r)) for r in sql(auth_settings, "SELECT * FROM security_events")]
        + [list(map(str, r)) for r in sql(auth_settings, "SELECT * FROM audit_log")]
    )
    for secret in filter(None, secrets_seen):
        assert secret not in dump


def test_event_recorder_rejects_unknown_detail_keys() -> None:
    from datetime import UTC, datetime

    from scout.auth.events import _clean_details, record_security_event

    with pytest.raises(ValueError, match="not allowed"):
        _clean_details({"recovery_code": "ABCDE"})
    with pytest.raises(ValueError, match="not allowed"):
        _clean_details({"session_token": "x"})
    with pytest.raises(ValueError, match="scalar"):
        _clean_details({"reason": {"nested": "x"}})
    with pytest.raises(ValueError, match="unknown security event"):
        record_security_event(None, occurred_at=datetime.now(UTC), type="anything")  # type: ignore[arg-type]


# ------------------------------------------------------------------------ CLI
def test_cli_issues_single_use_token_and_refuses_bootstrap_when_initialized(
    auth_client: TestClient,
    auth_settings: Settings,
    clock: FakeClock,
    test_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from scout.cli import main

    monkeypatch.setenv("SCOUT_DATABASE_URL", test_database_url)
    monkeypatch.setenv("SCOUT_ENVIRONMENT", "test")
    monkeypatch.delenv("SCOUT_DEV_AUTH_TOKEN", raising=False)
    assert main(["auth", "issue-setup-token", "--purpose", "operator_recovery"]) == 2
    assert "existing account" in capsys.readouterr().err

    assert main(["auth", "issue-setup-token", "--purpose", "bootstrap"]) == 0
    out = capsys.readouterr().out
    token = re.search(r"token:\s+(\S+)", out)
    assert token is not None
    stored = [bytes(r[0]) for r in sql(auth_settings, "SELECT token_hash FROM setup_tokens")]
    assert token.group(1).encode() not in b"".join(stored)

    options = auth_client.post("/v1/auth/bootstrap/options", json={"setup_token": token.group(1)})
    body = options.json()
    auth_client.post(
        "/v1/auth/bootstrap/verify",
        json={
            "challenge_id": body["challenge_id"],
            "credential": new_authenticator().register(body["public_key"]),
        },
    ).raise_for_status()
    assert main(["auth", "issue-setup-token", "--purpose", "bootstrap"]) == 2
    assert "disabled" in capsys.readouterr().err
