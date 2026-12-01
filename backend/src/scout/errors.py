"""Base error for API responses: ``{"error": <code>, "message": <text>}``."""

from __future__ import annotations


class ApiError(Exception):
    status_code = 400
    code = "bad_request"
    message = "The request could not be completed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message
