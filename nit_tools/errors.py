"""Public, credential-safe exceptions for NIT API operations."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Mapping


class NITError(Exception):
    """Base error; existing handlers for NITError remain valid."""

    def __init__(
        self, status_code: int | None = None, request_id: str | None = None,
        *, message: str | None = None,
    ):
        self.status_code = status_code
        self.request_id = request_id
        super().__init__(message or f"NIT API returned HTTP {status_code}")


class AuthenticationError(NITError):
    """HTTP 401, or a failed browser authentication attempt."""


class AccessDeniedError(NITError):
    """HTTP 403. Reauthentication is not attempted automatically."""


class NotFoundError(NITError):
    """HTTP 404."""


class RateLimitError(NITError):
    """HTTP 429, with the server's optional Retry-After guidance."""

    def __init__(self, status_code=429, request_id=None, *, retry_after: float | None = None):
        self.retry_after = retry_after
        super().__init__(status_code, request_id)


class ServerError(NITError):
    """An HTTP 5xx server response."""


class NetworkError(NITError):
    """A connection, timeout or streaming error without sensitive request details."""


class InvalidResponseError(NITError):
    """The API response could not be decoded as a JSON object."""


def http_error(status: int, headers: Mapping[str, str] | None = None) -> NITError:
    """Map HTTP status codes without retaining response bodies or signed URLs."""
    headers = {key.lower(): value for key, value in (headers or {}).items()}
    request_id = headers.get('cf-ray')
    if status == 429:
        raw = headers.get('retry-after')
        seconds = None
        if isinstance(raw, str):
            try:
                seconds = max(0, int(raw.strip()))
            except ValueError:
                try:
                    deadline = parsedate_to_datetime(raw)
                    if deadline.tzinfo is None:
                        deadline = deadline.replace(tzinfo=timezone.utc)
                    seconds = max(0.0, (deadline - datetime.now(timezone.utc)).total_seconds())
                except (ValueError, TypeError, OverflowError):
                    pass
        return RateLimitError(status, request_id, retry_after=seconds)
    error_type = {401: AuthenticationError, 403: AccessDeniedError, 404: NotFoundError}.get(status)
    if error_type is None:
        error_type = ServerError if 500 <= status <= 599 else NITError
    return error_type(status, request_id)
