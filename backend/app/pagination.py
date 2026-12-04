"""Pagination of the lists relayed from PowerDNS.

PowerDNS returns its lists whole. The routes that relay them accept ``offset``,
``limit`` and ``q`` (a case-insensitive filter on the name), sort the items by
name, or by the column given in ``sort`` and ``order``, and give the number of
matching items in the ``X-Total-Count`` header. Without ``limit`` the whole list
is returned, as before pagination existed.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import Depends, Query, Response

from app.exceptions import InvalidSortError

MAX_PAGE_SIZE = 1000
TOTAL_COUNT_HEADER = "X-Total-Count"

SortOrder = Literal["asc", "desc"]
SortValue = str | int


@dataclass(frozen=True)
class PageParams:
    """The page asked by the client."""

    offset: int
    limit: int | None
    q: str | None
    sort: str | None = None
    order: SortOrder = "asc"


def page_params(
    offset: Annotated[int, Query(ge=0, description="Number of items to skip")] = 0,
    limit: Annotated[
        int | None,
        Query(ge=1, le=MAX_PAGE_SIZE, description="Page size; empty: every item"),
    ] = None,
    q: Annotated[
        str | None,
        Query(max_length=255, description="Keep the items whose name contains this text"),
    ] = None,
    sort: Annotated[
        str | None,
        Query(
            max_length=32,
            pattern=r"^[a-z_]+$",
            description="Column to sort by, among those of the list; empty: the name",
        ),
    ] = None,
    order: Annotated[SortOrder, Query(description="Sort direction")] = "asc",
) -> PageParams:
    """Read the pagination parameters of the query string."""
    return PageParams(offset=offset, limit=limit, q=q, sort=sort, order=order)


Page = Annotated[PageParams, Depends(page_params)]


def paginate[T](
    items: Sequence[T],
    page: PageParams,
    response: Response,
    key: Callable[[T], str],
    sort_keys: Mapping[str, Callable[[T], SortValue]] | None = None,
) -> list[T]:
    """Return the asked page of the items, filtered by their key and sorted.

    The items are sorted by their key, or by the column ``page.sort`` among
    ``sort_keys`` (ties stay sorted by the key). A column the list does not
    offer raises InvalidSortError. The number of items matching the filter,
    before paging, is set in the X-Total-Count header of the response.
    """
    needle = (page.q or "").lower()
    matching = sorted(
        (item for item in items if needle in key(item).lower()),
        key=lambda item: key(item).lower(),
    )
    if page.sort is not None:
        column = (sort_keys or {}).get(page.sort)
        if column is None:
            raise InvalidSortError(f"This list cannot be sorted by {page.sort}")
        # Stable sort: the items of equal value keep their order by key.
        matching.sort(key=column, reverse=page.order == "desc")
    elif page.order == "desc":
        matching.reverse()
    response.headers[TOTAL_COUNT_HEADER] = str(len(matching))
    end = None if page.limit is None else page.offset + page.limit
    return matching[page.offset : end]


def by_name(item: dict[str, object]) -> str:
    """Return the name of a PowerDNS object, the key of most lists."""
    return str(item.get("name") or "")


def text_of(field: str) -> Callable[[Mapping[str, Any]], SortValue]:
    """Return a sort key on a text field of a PowerDNS object, case ignored."""
    return lambda item: str(item.get(field) or "").lower()


def number_of(field: str) -> Callable[[Mapping[str, Any]], SortValue]:
    """Return a sort key on a numeric field of a PowerDNS object (0 when absent)."""

    def value(item: Mapping[str, Any]) -> SortValue:
        raw = item.get(field)
        return int(raw) if isinstance(raw, int | bool) else 0

    return value
