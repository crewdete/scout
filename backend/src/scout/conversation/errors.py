from __future__ import annotations

from scout.errors import ApiError
from scout.models.conversation import MAX_TEXT_MESSAGE_LENGTH


class MessageTooLong(ApiError):
    status_code = 422
    code = "message_too_long"

    def __init__(self, length: int) -> None:
        super().__init__(
            f"Your message is {length:,} characters long. The maximum is "
            f"{MAX_TEXT_MESSAGE_LENGTH:,} characters. Please shorten it; nothing was sent."
        )


class EmptyMessage(ApiError):
    status_code = 422
    code = "message_empty"
    message = "The message is empty; nothing was sent."


class ClientMessageIdConflict(ApiError):
    status_code = 409
    code = "client_msg_id_conflict"
    message = "This client message id was already used for a different message."


class InvalidCursor(ApiError):
    status_code = 422
    code = "invalid_cursor"
