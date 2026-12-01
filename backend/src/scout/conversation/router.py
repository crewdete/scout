"""/v1/conversation endpoints. Full session only (recovery sessions get 403).

Opening the conversation (summary, history or stream) first runs the security-notice
sweep, so any security events not yet surfaced are delivered before reading.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from scout.auth.deps import get_clock, get_db, require_full_session
from scout.auth.service import AuthContext
from scout.clock import Clock
from scout.config import Settings
from scout.conversation.errors import InvalidCursor
from scout.conversation.notices import sweep_security_notices
from scout.conversation.schemas import (
    ConversationOut,
    MarkReadRequest,
    MessageOut,
    MessagePageOut,
    PostMessageRequest,
)
from scout.conversation.service import ConversationService, ConversationSummary
from scout.conversation.stream import message_stream

router = APIRouter(prefix="/v1/conversation", tags=["conversation"])


def _service(
    db: AsyncSession = Depends(get_db), clock: Clock = Depends(get_clock)
) -> ConversationService:
    return ConversationService(db, clock)


def _summary_out(summary: ConversationSummary) -> ConversationOut:
    return ConversationOut(
        conversation_id=summary.conversation_id,
        last_seq=summary.last_seq,
        last_seen_seq=summary.last_seen_seq,
        unread_count=summary.unread_count,
    )


@router.get("", response_model=ConversationOut)
async def get_conversation(
    ctx: AuthContext = Depends(require_full_session),
    svc: ConversationService = Depends(_service),
) -> ConversationOut:
    await sweep_security_notices(svc.db, svc.clock)
    conversation = await svc.conversation(ctx.user_id)
    return _summary_out(await svc.summary(conversation))


@router.get("/messages", response_model=MessagePageOut)
async def list_messages(
    after_seq: int | None = Query(None, ge=0, description="Catch-up: messages after this seq"),
    before_seq: int | None = Query(None, ge=1, description="History: messages before this seq"),
    limit: int = Query(50, ge=1, le=200),
    ctx: AuthContext = Depends(require_full_session),
    svc: ConversationService = Depends(_service),
) -> MessagePageOut:
    await sweep_security_notices(svc.db, svc.clock)
    conversation = await svc.conversation(ctx.user_id)
    page = await svc.page(conversation, after_seq=after_seq, before_seq=before_seq, limit=limit)
    return MessagePageOut(
        messages=[MessageOut.of(m) for m in page.messages],
        has_more=page.has_more,
        last_seq=page.last_seq,
    )


@router.post(
    "/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "Duplicate client_msg_id: the original message"}},
)
async def post_message(
    body: PostMessageRequest,
    response: Response,
    ctx: AuthContext = Depends(require_full_session),
    svc: ConversationService = Depends(_service),
) -> MessageOut:
    message, created = await svc.post_user_text(
        ctx.user_id, text=body.text, client_msg_id=body.client_msg_id
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return MessageOut.of(message)


@router.post("/read", response_model=ConversationOut)
async def mark_read(
    body: MarkReadRequest,
    ctx: AuthContext = Depends(require_full_session),
    svc: ConversationService = Depends(_service),
) -> ConversationOut:
    conversation = await svc.conversation(ctx.user_id)
    return _summary_out(await svc.mark_read(conversation, body.seq))


@router.get("/stream")
async def stream(
    request: Request,
    after_seq: int | None = Query(None, ge=0),
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
    ctx: AuthContext = Depends(require_full_session),
    svc: ConversationService = Depends(_service),
) -> StreamingResponse:
    if last_event_id is not None:
        if not last_event_id.isdigit():
            raise InvalidCursor("Last-Event-ID must be a message sequence number.")
        after_seq = int(last_event_id)
    conversation = await svc.conversation(ctx.user_id)
    settings: Settings = request.app.state.settings
    generator = message_stream(
        sessionmaker=request.app.state.sessionmaker,
        clock=svc.clock,
        notifier=request.app.state.notifier,
        conversation_id=conversation.id,
        session_id=ctx.session_id,
        after_seq=after_seq or 0,
        heartbeat_seconds=settings.sse_heartbeat_seconds,
        max_seconds=settings.sse_max_stream_seconds,
        serialize=lambda m: MessageOut.of(m).model_dump(mode="json"),
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
