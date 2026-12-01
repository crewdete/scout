"""Phase 04.3: the persistent conversation (database tests)."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError, IntegrityError

import scout.conversation.notices as notices_module
from scout.config import Settings
from scout.conversation.notices import sweep_security_notices
from scout.conversation.notifier import PgNotifier, asyncpg_dsn
from scout.conversation.schemas import MessageOut
from scout.conversation.service import ConversationService
from scout.conversation.stream import message_stream
from scout.db import create_engine, create_sessionmaker
from tests.conftest import (
    FakeClock,
    auth_settings_for,
    csrf_headers,
    make_client,
    run_async,
    sql,
)
from tests.test_auth import add_passkey, bootstrap, generate_codes, login, new_authenticator

pytestmark = pytest.mark.db


@pytest.fixture
def conv_settings(test_database_url: str) -> Settings:
    return auth_settings_for(
        test_database_url, sse_heartbeat_seconds=0.05, sse_max_stream_seconds=0.3
    )


@pytest.fixture
def client(fresh_db: object, conv_settings: Settings, clock: FakeClock) -> Iterator[TestClient]:
    with make_client(conv_settings, clock) as c:
        yield c


@pytest.fixture
def signed_in(client: TestClient, conv_settings: Settings, clock: FakeClock) -> TestClient:
    bootstrap(client, conv_settings, clock, new_authenticator())
    return client


def post(client: TestClient, settings: Settings, text: str, cid: str | None = None) -> Any:
    return client.post(
        "/v1/conversation/messages",
        json={"text": text, "client_msg_id": cid or uuid.uuid4().hex},
        headers=csrf_headers(client, settings),
    )


def messages(client: TestClient, **params: Any) -> list[dict[str, Any]]:
    response = client.get("/v1/conversation/messages", params={"limit": 200, **params})
    assert response.status_code == 200, response.text
    result: list[dict[str, Any]] = response.json()["messages"]
    return result


def notices(client: TestClient) -> list[dict[str, Any]]:
    return [m for m in messages(client) if m["kind"] == "security_notice"]


def parse_sse(body: str) -> list[dict[str, str]]:
    events = []
    for block in body.split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if line.startswith(":"):
                fields["comment"] = line[1:].strip()
            elif ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
        if fields:
            events.append(fields)
    return events


# --------------------------------------------------------------- access rules
def test_conversation_requires_a_full_session(
    client: TestClient, conv_settings: Settings, clock: FakeClock
) -> None:
    for path in ("/v1/conversation", "/v1/conversation/messages", "/v1/conversation/stream"):
        assert client.get(path).status_code == 401
    bootstrap(client, conv_settings, clock, new_authenticator())
    code = generate_codes(client, conv_settings)[0]
    with make_client(conv_settings, clock) as recovery:
        recovery.post("/v1/auth/recovery/verify", json={"code": code}).raise_for_status()
        for path in ("/v1/conversation", "/v1/conversation/messages", "/v1/conversation/stream"):
            response = recovery.get(path)
            assert response.status_code == 403
            assert response.json()["error"] == "full_session_required"
        assert post(recovery, conv_settings, "hello").status_code == 403


# ------------------------------------------------------- ordering and posting
def test_messages_have_gapless_increasing_sequence(
    signed_in: TestClient, conv_settings: Settings
) -> None:
    for i in range(5):
        assert post(signed_in, conv_settings, f"message {i}").status_code == 201
    seqs = [m["seq"] for m in messages(signed_in)]
    assert seqs == list(range(1, len(seqs) + 1))
    texts = [m["text"] for m in messages(signed_in) if m["kind"] == "text"]
    assert texts == [f"message {i}" for i in range(5)]


def test_message_length_limit_is_enforced_without_truncation(
    signed_in: TestClient, conv_settings: Settings
) -> None:
    before = len(messages(signed_in))
    exactly = "a" * 2000
    assert post(signed_in, conv_settings, exactly).json()["text"] == exactly
    too_long = post(signed_in, conv_settings, "b" * 2001)
    assert too_long.status_code == 422
    body = too_long.json()
    assert body["error"] == "message_too_long"
    assert "2,001" in body["message"] and "2,000" in body["message"]
    assert "nothing was sent" in body["message"]
    empty = post(signed_in, conv_settings, "   \n ")
    assert empty.status_code == 422 and empty.json()["error"] == "message_empty"
    assert len(messages(signed_in)) == before + 1
    # Text is stored exactly as sent (no trimming), counted in characters.
    spaced = "  Rua Bolívar, 60 m² 🏖️  "
    assert post(signed_in, conv_settings, spaced).json()["text"] == spaced
    assert post(signed_in, conv_settings, "🏖" * 2000).status_code == 201


def test_database_rejects_overlong_user_text(
    signed_in: TestClient, conv_settings: Settings
) -> None:
    conversation_id = signed_in.get("/v1/conversation").json()["conversation_id"]
    with pytest.raises(IntegrityError, match="ck_messages_user_text_length"):
        sql(
            conv_settings,
            "INSERT INTO messages (conversation_id, seq, author, kind, body, created_at) "
            "VALUES (:c, 999, 'user', 'text', :b, now())",
            {"c": conversation_id, "b": "x" * 2001},
        )


def test_client_message_id_is_idempotent(signed_in: TestClient, conv_settings: Settings) -> None:
    first = post(signed_in, conv_settings, "hello", cid="abc-123")
    again = post(signed_in, conv_settings, "hello", cid="abc-123")
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"] and again.json()["seq"] == first.json()["seq"]
    conflict = post(signed_in, conv_settings, "different", cid="abc-123")
    assert conflict.status_code == 409 and conflict.json()["error"] == "client_msg_id_conflict"
    assert [m["client_msg_id"] for m in messages(signed_in)].count("abc-123") == 1
    bad_id = signed_in.post(
        "/v1/conversation/messages",
        json={"text": "x", "client_msg_id": "has spaces"},
        headers=csrf_headers(signed_in, conv_settings),
    )
    assert bad_id.status_code == 422


def test_concurrent_posts_with_same_client_id_create_one_message(
    signed_in: TestClient, conv_settings: Settings, clock: FakeClock
) -> None:
    user_id = sql(conv_settings, "SELECT id FROM users")[0][0]

    async def _race() -> list[int]:
        engine = create_engine(conv_settings)
        maker = create_sessionmaker(engine)
        try:

            async def one() -> int:
                async with maker() as db:
                    msg, _ = await ConversationService(db, clock).post_user_text(
                        user_id, text="same", client_msg_id="race-1"
                    )
                    return msg.seq

            return list(await asyncio.gather(*(one() for _ in range(5))))
        finally:
            await engine.dispose()

    seqs = run_async(_race)
    assert len(set(seqs)) == 1
    stored = sql(conv_settings, "SELECT count(*) FROM messages WHERE client_msg_id = 'race-1'")
    assert stored[0][0] == 1
    all_seqs = [r[0] for r in sql(conv_settings, "SELECT seq FROM messages ORDER BY seq")]
    assert all_seqs == list(range(1, len(all_seqs) + 1))  # still gapless


def test_messages_are_append_only(signed_in: TestClient, conv_settings: Settings) -> None:
    post(signed_in, conv_settings, "permanent")
    for statement in (
        "UPDATE messages SET body = 'x'",
        "DELETE FROM messages",
        "TRUNCATE messages CASCADE",  # CASCADE gets past the FK check to the trigger
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            sql(conv_settings, statement)


# -------------------------------------------------------------------- paging
def test_catch_up_and_history_paging(signed_in: TestClient, conv_settings: Settings) -> None:
    for i in range(10):
        post(signed_in, conv_settings, f"m{i}")
    last = signed_in.get("/v1/conversation").json()["last_seq"]
    catch_up = signed_in.get("/v1/conversation/messages", params={"after_seq": last - 4}).json()
    assert [m["seq"] for m in catch_up["messages"]] == list(range(last - 3, last + 1))
    assert catch_up["has_more"] is False and catch_up["last_seq"] == last
    page = signed_in.get("/v1/conversation/messages", params={"after_seq": 0, "limit": 3}).json()
    assert [m["seq"] for m in page["messages"]] == [1, 2, 3] and page["has_more"] is True
    history = signed_in.get(
        "/v1/conversation/messages", params={"before_seq": last, "limit": 3}
    ).json()
    assert [m["seq"] for m in history["messages"]] == [last - 3, last - 2, last - 1]
    latest = signed_in.get("/v1/conversation/messages", params={"limit": 2}).json()
    assert [m["seq"] for m in latest["messages"]] == [last - 1, last]
    both = signed_in.get("/v1/conversation/messages", params={"after_seq": 1, "before_seq": 5})
    assert both.status_code == 422 and both.json()["error"] == "invalid_cursor"


def test_read_state_is_monotonic(signed_in: TestClient, conv_settings: Settings) -> None:
    post(signed_in, conv_settings, "from me")
    summary = signed_in.get("/v1/conversation").json()
    assert summary["max_message_length"] == 2000
    # Bootstrap notices are unread; my own message never counts as unread.
    assert summary["unread_count"] == 3 and summary["last_seen_seq"] == 0
    headers = csrf_headers(signed_in, conv_settings)
    last = summary["last_seq"]
    read = signed_in.post("/v1/conversation/read", json={"seq": last}, headers=headers).json()
    assert read["last_seen_seq"] == last and read["unread_count"] == 0
    back = signed_in.post("/v1/conversation/read", json={"seq": 1}, headers=headers).json()
    assert back["last_seen_seq"] == last  # never moves backwards
    beyond = signed_in.post("/v1/conversation/read", json={"seq": last + 1}, headers=headers)
    assert beyond.status_code == 422


# ----------------------------------------------------------- security notices
def test_security_notices_cover_approved_events_only(
    client: TestClient, conv_settings: Settings, clock: FakeClock
) -> None:
    device = new_authenticator()
    bootstrap(client, conv_settings, clock, device, nickname="Phone")
    codes = generate_codes(client, conv_settings)
    with make_client(conv_settings, clock) as other:
        assert login(other, device).status_code == 200  # routine sign-in: not shown
        other.post("/v1/auth/logout", headers=csrf_headers(other, conv_settings))  # not shown
    with make_client(conv_settings, clock) as recovery:
        recovery.post("/v1/auth/recovery/verify", json={"code": codes[0]}).raise_for_status()
        assert (
            add_passkey(recovery, conv_settings, new_authenticator(), "Laptop").status_code == 201
        )
        old_id = next(
            p["id"] for p in recovery.get("/v1/auth/passkeys").json() if p["nickname"] == "Phone"
        )
        recovery.delete(
            f"/v1/auth/passkeys/{old_id}", headers=csrf_headers(recovery, conv_settings)
        )
    texts = [n["text"] for n in notices(client)]
    assert texts == [
        "A one-time setup token was issued.",
        "Your account was set up with its first passkey.",
        "A new passkey “Phone” was added to your account.",
        "New recovery codes were generated. Your previous codes no longer work.",
        "A recovery code was used to start account recovery. 9 unused codes remain. "
        "If this wasn't you, review your passkeys and sessions.",
        "A new passkey “Laptop” was added to your account.",
        "A passkey was removed from your account.",
    ]
    for notice in notices(client):
        assert notice["author"] == "system"
        assert set(notice["payload"]) <= {
            "security_event_id",
            "event_type",
            "occurred_at",
            "paused_until",
        }
    rendered = repr(notices(client))
    for code in codes:
        assert code not in rendered and code.replace("-", "") not in rendered


def test_one_notice_per_throttling_period(
    signed_in: TestClient, conv_settings: Settings, clock: FakeClock
) -> None:
    generate_codes(signed_in, conv_settings)
    wrong = "AAAAA-AAAAA-AAAAA-AAAAA"
    with make_client(conv_settings, clock) as attacker:
        for _ in range(5):  # 5th failure starts the first pause
            attacker.post("/v1/auth/recovery/verify", json={"code": wrong})
        for _ in range(3):  # rejected during the pause: no new notices
            assert (
                attacker.post("/v1/auth/recovery/verify", json={"code": wrong}).status_code == 429
            )
        clock.advance(minutes=1, seconds=1)
        attacker.post("/v1/auth/recovery/verify", json={"code": wrong})  # second pause begins
    paused = [n for n in notices(signed_in) if n["payload"]["event_type"] == "recovery_code_failed"]
    assert len(paused) == 2
    assert all("paused" in n["text"] and n["payload"]["paused_until"] for n in paused)
    failures = sql(
        conv_settings, "SELECT count(*) FROM security_events WHERE type = 'recovery_code_failed'"
    )
    assert failures[0][0] == 6  # every failure is logged, but only pause starts are shown


def test_session_revocation_and_operator_tokens_are_shown(
    signed_in: TestClient, conv_settings: Settings, clock: FakeClock
) -> None:
    from tests.conftest import issue_setup_token

    with make_client(conv_settings, clock) as other:
        token = issue_setup_token(conv_settings, clock, "operator_recovery").token
        other.post("/v1/auth/operator-recovery/verify", json={"token": token}).raise_for_status()
        other_session = other.get("/v1/auth/session").json()["id"]
    signed_in.delete(
        f"/v1/auth/sessions/{other_session}", headers=csrf_headers(signed_in, conv_settings)
    )
    texts = [n["text"] for n in notices(signed_in)]
    assert "A one-time operator recovery token was issued." in texts
    assert any(t.startswith("An operator recovery token was used") for t in texts)
    assert texts[-1] == "A signed-in session was ended."


def _sweep_once(settings: Settings, clock: FakeClock) -> int:
    async def _go() -> int:
        engine = create_engine(settings)
        try:
            async with create_sessionmaker(engine)() as db:
                return await sweep_security_notices(db, clock)
        finally:
            await engine.dispose()

    result: int = run_async(_go)
    return result


def test_notices_are_delivered_exactly_once_even_after_a_crash(
    client: TestClient, conv_settings: Settings, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    bootstrap(client, conv_settings, clock, new_authenticator())  # 3 shown events pending
    real = notices_module.build_notice
    calls = {"n": 0}

    def crash_on_second(event_type: str, details: dict[str, Any]) -> Any:
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated crash mid-sweep")
        return real(event_type, details)

    monkeypatch.setattr(notices_module, "build_notice", crash_on_second)
    with pytest.raises(RuntimeError, match="simulated crash"):
        _sweep_once(conv_settings, clock)
    assert sql(conv_settings, "SELECT count(*) FROM security_event_deliveries")[0][0] == 0
    assert sql(conv_settings, "SELECT last_event_id FROM security_notice_cursor")[0][0] == 0
    monkeypatch.setattr(notices_module, "build_notice", real)

    async def _concurrent() -> list[int]:
        engine = create_engine(conv_settings)
        maker = create_sessionmaker(engine)
        try:

            async def one() -> int:
                async with maker() as db:
                    return await sweep_security_notices(db, clock)

            return list(await asyncio.gather(*(one() for _ in range(4))))
        finally:
            await engine.dispose()

    assert sum(run_async(_concurrent)) == 3
    assert _sweep_once(conv_settings, clock) == 0
    assert len(notices(client)) == 3  # opening the conversation adds nothing new
    deliveries = sql(
        conv_settings,
        "SELECT count(*), count(DISTINCT security_event_id) FROM security_event_deliveries",
    )
    assert deliveries[0][0] == deliveries[0][1] == 3


def test_opening_the_conversation_catches_up_pending_notices(
    signed_in: TestClient, conv_settings: Settings
) -> None:
    assert sql(conv_settings, "SELECT count(*) FROM security_event_deliveries")[0][0] == 0
    summary = signed_in.get("/v1/conversation").json()
    assert summary["unread_count"] == 3
    assert sql(conv_settings, "SELECT count(*) FROM security_event_deliveries")[0][0] == 3


# --------------------------------------------------------------------- stream
def test_stream_delivers_messages_and_resumes_from_last_event_id(
    signed_in: TestClient, conv_settings: Settings
) -> None:
    for i in range(3):
        post(signed_in, conv_settings, f"s{i}")
    response = signed_in.get("/v1/conversation/stream")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(response.text)
    assert events[0] == {"retry": "3000"}
    created = [e for e in events if e.get("event") == "message.created"]
    ids = [int(e["id"]) for e in created]
    assert ids == list(range(1, len(ids) + 1)) and len(ids) == 6  # 3 notices + 3 messages
    assert any(e.get("comment") == "keep-alive" for e in events)

    resumed = parse_sse(
        signed_in.get("/v1/conversation/stream", headers={"Last-Event-ID": "5"}).text
    )
    assert [int(e["id"]) for e in resumed if e.get("event") == "message.created"] == [6]
    bad = signed_in.get("/v1/conversation/stream", headers={"Last-Event-ID": "abc"})
    assert bad.status_code == 422


async def test_stream_wakes_on_new_message_and_ends_when_session_revoked(
    fresh_db: object, clock: FakeClock, test_database_url: str
) -> None:
    settings = auth_settings_for(test_database_url)
    with make_client(settings, clock) as c:
        bootstrap(c, settings, clock, new_authenticator())
        session_id = uuid.UUID(c.get("/v1/auth/session").json()["id"])
    user_id = sql(settings, "SELECT id FROM users")[0][0]
    engine = create_engine(settings)
    maker = create_sessionmaker(engine)
    notifier = PgNotifier(asyncpg_dsn(settings.sqlalchemy_url))
    await notifier.start()
    assert notifier.listening
    try:
        async with maker() as db:
            conversation = await ConversationService(db, clock).conversation(user_id)
        stream = message_stream(
            sessionmaker=maker,
            clock=clock,
            notifier=notifier,
            conversation_id=conversation.id,
            session_id=session_id,
            after_seq=0,
            heartbeat_seconds=10,  # long: only a notification can wake it quickly
            max_seconds=5,
            serialize=lambda m: MessageOut.of(m).model_dump(mode="json"),
        )
        received: list[str] = []

        async def consume() -> None:
            async for chunk in stream:
                received.append(chunk)
                if "live message" in chunk:
                    return

        consumer = asyncio.create_task(consume())
        await asyncio.sleep(0.3)
        async with maker() as db:
            await ConversationService(db, clock).post_user_text(
                user_id, text="live message", client_msg_id="live-1"
            )
        await asyncio.wait_for(consumer, timeout=3)  # far below the 10 s heartbeat
        assert any("live message" in chunk for chunk in received)

        sql(settings, "UPDATE sessions SET revoked_at = now()")
        ended = [
            chunk
            async for chunk in message_stream(
                sessionmaker=maker,
                clock=clock,
                notifier=notifier,
                conversation_id=conversation.id,
                session_id=session_id,
                after_seq=0,
                heartbeat_seconds=0.05,
                max_seconds=1,
                serialize=lambda m: MessageOut.of(m).model_dump(mode="json"),
            )
        ]
        assert "event: session.ended" in ended[-1]
    finally:
        await notifier.stop()
        await engine.dispose()
