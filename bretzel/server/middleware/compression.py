"""CompressionMiddleware — Starlette's ``GZipMiddleware``, minus the open streams.

Starlette builds its ``GZipResponder`` — a ``GzipFile`` and its zlib
buffers, some 400 KB — at the start of every request that accepts gzip,
before it knows the content type. A ``text/event-stream`` response is
then left uncompressed (``DEFAULT_EXCLUDED_CONTENT_TYPES``), but the
compressor stays alive as long as the request does — and a live stream
lasts as long as the page is open: close to a megabyte per signed-in
user, a third of what the server keeps for them.

A request that asks for a stream (``Accept: text/event-stream``, what
``EventSource`` sends) goes straight to the app: nothing to compress,
nothing built. Every other request goes through Starlette unchanged.
"""

from __future__ import annotations

from starlette.middleware.gzip import GZipMiddleware
from starlette.types import Receive, Scope, Send

_STREAM = b"text/event-stream"


def asks_for_a_stream(scope: Scope) -> bool:
    """Whether the request's ``Accept`` names ``text/event-stream``."""
    return any(key == b"accept" and _STREAM in value for key, value in scope.get("headers", ()))


class CompressionMiddleware(GZipMiddleware):
    """``GZipMiddleware`` that builds no compressor for a live stream."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and asks_for_a_stream(scope):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)
