"""Tests of the bounded reads of the outgoing HTTP calls."""

import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest

from app.services.http_limits import ResponseTooLargeError, request_json


class _Chunks(httpx.AsyncByteStream):
    """A body sent in chunks, without Content-Length."""

    def __init__(self, size: int) -> None:
        self.size = size

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for _ in range(self.size // 10):
            yield b"0123456789"


def _call(handler: httpx.MockTransport, max_bytes: int = 100) -> object:
    """Send a GET through the mock transport with the bounded read."""

    async def run() -> object:
        async with httpx.AsyncClient(transport=handler) as client:
            return await request_json(client, "GET", "http://remote.test/", max_bytes)

    return asyncio.run(run())


@pytest.mark.parametrize(
    "response",
    [
        # Refused on its declared length, before reading it.
        httpx.Response(200, content=b"x" * 101),
        # Refused while reading, when no length is declared.
        httpx.Response(200, stream=_Chunks(1000)),
    ],
)
def test_a_response_over_the_limit_is_refused(response: httpx.Response) -> None:
    """A remote server cannot make the application read more than the limit."""
    with pytest.raises(ResponseTooLargeError):
        _call(httpx.MockTransport(lambda request: response))


def test_an_error_keeps_its_body_for_the_caller() -> None:
    """An error status raises, and the message of the server can still be read."""
    transport = httpx.MockTransport(lambda request: httpx.Response(422, json={"error": "Bad"}))
    with pytest.raises(httpx.HTTPStatusError) as caught:
        _call(transport)
    assert caught.value.response.json() == {"error": "Bad"}
    assert _call(httpx.MockTransport(lambda request: httpx.Response(200, json=[1]))) == [1]
