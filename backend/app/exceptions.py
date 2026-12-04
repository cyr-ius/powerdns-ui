"""Application exceptions and the handlers that turn them into HTTP responses.

Services raise these exceptions instead of ``HTTPException``: they stay usable
outside a request (CLI, tests), and ``main.py`` registers the handlers below.
"""

import logging

from fastapi import Request, status
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class of the expected application errors."""

    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, detail: str) -> None:
        """Store the message returned to the client."""
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    """The requested resource does not exist."""

    status_code = status.HTTP_404_NOT_FOUND


class ConflictError(AppError):
    """The resource already exists or is in a conflicting state."""

    status_code = status.HTTP_409_CONFLICT


class PermissionDeniedError(AppError):
    """The user is authenticated but may not perform the action."""

    status_code = status.HTTP_403_FORBIDDEN


class SecretRequiredError(AppError):
    """A stored secret may not be reused: its destination changed."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


class InvalidInputError(AppError):
    """The request is well formed but its content cannot be applied."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


class PdnsApiError(AppError):
    """PowerDNS refused a call: its status and its message go back to the client."""

    def __init__(self, status_code: int, detail: str) -> None:
        """Store the status PowerDNS answered and the message for the client."""
        super().__init__(detail)
        self.status_code = status_code


class InvalidSortError(AppError):
    """A list was asked sorted by a column it does not offer."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


class OidcError(AppError):
    """An OIDC login flow is invalid (state, nonce, signature, claims)."""


class OidcAccountConflictError(ConflictError):
    """An OIDC identity collides with an existing local account."""


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return an expected application error to the client."""
    if not isinstance(exc, AppError):  # registered for AppError only
        return await unexpected_error_handler(request, exc)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log an unexpected error and return a generic message, never the exception."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )
