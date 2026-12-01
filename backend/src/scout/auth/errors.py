"""Authentication errors with deliberately generic, non-revealing messages."""

from __future__ import annotations

from datetime import datetime


class AuthError(Exception):
    status_code = 400
    code = "auth_error"
    message = "The request could not be completed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class NotAuthenticated(AuthError):
    status_code = 401
    code = "not_authenticated"
    message = "Sign-in required."


class Forbidden(AuthError):
    status_code = 403
    code = "forbidden"
    message = "This action is not permitted."


class RecoverySessionNotPermitted(Forbidden):
    code = "full_session_required"
    message = "This action needs a full sign-in, not a recovery session."


class InvalidCredential(AuthError):
    status_code = 401
    code = "invalid_credential"
    message = "The credential could not be verified."


class InvalidOrExpired(AuthError):
    status_code = 400
    code = "invalid_or_expired"
    message = "The token or challenge is invalid, expired or already used."


class Conflict(AuthError):
    status_code = 409
    code = "conflict"


class NotFound(AuthError):
    status_code = 404
    code = "not_found"
    message = "Not found."


class Throttled(AuthError):
    status_code = 429
    code = "too_many_attempts"
    message = "Too many failed attempts. Try again later."

    def __init__(self, retry_at: datetime) -> None:
        super().__init__()
        self.retry_at = retry_at
