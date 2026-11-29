"""Catalogue of the record types."""

from sqlmodel import Field, SQLModel


class RecordType(SQLModel, table=True):
    """A record type of the catalogue, and the zones it applies to."""

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True, max_length=20)
    enabled: bool = Field(default=True)
    applicable_to: str = Field(default="both")  # "direct", "reverse", "both"
