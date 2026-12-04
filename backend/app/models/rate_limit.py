"""Rate limiting counters, shared by every Uvicorn worker."""

from sqlmodel import Field, SQLModel


class RateLimitCounter(SQLModel, table=True):
    """The hits of one client in the current window of one rate limit budget."""

    __tablename__ = "ratelimitcounter"  # pyright: ignore[reportAssignmentType]

    # "<budget>:<client ip>", e.g. "login:192.0.2.1".
    key: str = Field(primary_key=True, max_length=255)
    # Start of the current window, in whole seconds since the epoch.
    window_start: int = Field(index=True)
    hits: int = Field(default=0)
