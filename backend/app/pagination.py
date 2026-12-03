"""Pagination of the lists relayed from PowerDNS.

PowerDNS returns its lists whole. The routes that relay them accept ``offset``,
``limit`` and ``q`` (a case-insensitive filter on the name), sort the items by
name and give the number of matching items in the ``X-Total-Count`` header.
Without ``limit`` the whole list is returned, as before pagination existed.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query, Response

MAX_PAGE_SIZE = 1000
TOTAL_COUNT_HEADER = "X-Total-Count"


@dataclass(frozen=True)
class PageParams:
    """The page asked by the client."""

    offset: int
    limit: int | None
    q: str | None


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
) -> PageParams:
    """Read the pagination parameters of the query string."""
    return PageParams(offset=offset, limit=limit, q=q)


Page = Annotated[PageParams, Depends(page_params)]


def paginate[T](
    items: Sequence[T], page: PageParams, response: Response, key: Callable[[T], str]
) -> list[T]:
    """Return the asked page of the items, sorted and filtered by their key.

    The number of items matching the filter, before paging, is set in the
    X-Total-Count header of the response.
    """
    needle = (page.q or "").lower()
    matching = sorted(
        (item for item in items if needle in key(item).lower()),
        key=lambda item: key(item).lower(),
    )
    response.headers[TOTAL_COUNT_HEADER] = str(len(matching))
    end = None if page.limit is None else page.offset + page.limit
    return matching[page.offset : end]


def by_name(item: dict[str, object]) -> str:
    """Return the name of a PowerDNS object, the key of most lists."""
    return str(item.get("name") or "")
