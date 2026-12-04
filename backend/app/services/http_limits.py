"""Bounded reads of outgoing HTTP calls.

A remote server (PowerDNS, an OIDC provider, GitHub) must not make the
application read an answer of any size into memory. The body is streamed and
the read stops past a limit; the declared Content-Length is refused first.
"""

import json
from typing import Any

import httpx


class ResponseTooLargeError(Exception):
    """A remote server answered more bytes than the call accepts."""


async def read_limited(response: httpx.Response, max_bytes: int) -> bytes:
    """Read the body of a streamed response, refusing one over ``max_bytes``."""
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes:
        raise ResponseTooLargeError(f"Response of {declared} bytes over {max_bytes}")
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body += chunk
        if len(body) > max_bytes:
            raise ResponseTooLargeError(f"Response over {max_bytes} bytes")
    return bytes(body)


async def request_bytes(
    client: httpx.AsyncClient, method: str, url: str, max_bytes: int, **kwargs: Any
) -> tuple[int, bytes]:
    """Send a request and return its status and body, read up to ``max_bytes``.

    An error status raises httpx.HTTPStatusError, whose response holds the
    (bounded) body, so the caller can read the message of the server.
    """
    async with client.stream(method, url, **kwargs) as response:
        body = await read_limited(response, max_bytes)
        if response.is_error:
            # The streamed response has no content to read: give the error a read one.
            httpx.Response(
                response.status_code,
                headers=response.headers,
                content=body,
                request=response.request,
            ).raise_for_status()
        return response.status_code, body


async def request_json(
    client: httpx.AsyncClient, method: str, url: str, max_bytes: int, **kwargs: Any
) -> Any:
    """Send a request and return its JSON body ({} when empty), read up to ``max_bytes``."""
    status_code, body = await request_bytes(client, method, url, max_bytes, **kwargs)
    if not body or status_code == 204:
        return {}
    return json.loads(body)
