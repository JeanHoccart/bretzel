"""Page routing — turn ``@page("/path")`` into FastAPI routes.

Walked once at startup. Each registered page becomes one (or several,
when ``methods=`` lists more than ``GET``) FastAPI route ; the route
handler delegates to :func:`bretzel.render.render_page` and wraps
the resulting :class:`RenderResult` in a Starlette :class:`HTMLResponse` —
or, for a page that hides something at load, in two writes
(:func:`_in_two_writes`).

Path-template parameters land on ``path_params`` ; the pipeline does
the lightweight signature inspection that injects them into the page
function's kwargs.
"""

from __future__ import annotations

import asyncio
import zlib
from collections.abc import AsyncIterator, Callable
from typing import TYPE_CHECKING, Any

from starlette.requests import Request
from starlette.responses import HTMLResponse, Response, StreamingResponse

from bretzel.render.pipeline import _resolve_layout_chain, render_page
from bretzel.runtime.protocol import outlet_id_for
from bretzel.server.errors import BretzelError
from bretzel.server.navigation import (
    PageRedirectError,
    header_address,
    redirect_response,
)
from bretzel.server.routing.errors import carry_headers

if TYPE_CHECKING:
    from fastapi import FastAPI

    from bretzel.render.partials import RenderResult
    from bretzel.render.types import BretzelApp


def register_pages(fastapi: FastAPI, bretzel_app: BretzelApp) -> None:
    """Add every registered ``@page`` function to ``fastapi``.

    Called from :py:meth:`Bretzel._lifespan` once at startup; after it,
    ``include()`` refuses (``app.py``).

    The order of ``include()`` decides nothing.
    Starlette serves the FIRST route that matches, so a fixed path
    (``/items/new``) is mounted before every pattern (``/items/{id}``)
    that would take it, and a pattern taking the rest (``{x:path}``)
    after every other. Two pages one URL could reach either way — the
    same path twice, or two patterns that overlap — are refused, naming
    both: no order is right there.
    """
    pages = [(fn, meta) for fn in bretzel_app._pages
             if (meta := getattr(fn, "_bz_page", None)) is not None]
    _refuse_ambiguous(pages)
    for fn, meta in sorted(pages, key=lambda page: _breadth(page[1].path)):
        _register_one(fastapi, bretzel_app, fn, meta)


def _refuse_ambiguous(pages: list[tuple[Callable[..., Any], Any]]) -> None:
    """Two pages one request could reach: the same method and either the
    same path, or two patterns whose segments all overlap. A ``{x:path}``
    pattern is left out of the comparison — it is meant to take the rest."""
    for i, (fn, meta) in enumerate(pages):
        for other, other_meta in pages[:i]:
            if not set(meta.methods) & set(other_meta.methods):
                continue
            if meta.path == other_meta.path or (
                    "{" in meta.path and "{" in other_meta.path
                    and _overlap(meta.path, other_meta.path)):
                raise BretzelError(
                    f"Two pages answer one address: {_named(other)} "
                    f"@page({other_meta.path!r}) and {_named(fn)} "
                    f"@page({meta.path!r}). Which one serves it would depend "
                    "on the order of include() — rename one of the paths."
                )


def _breadth(path: str) -> int:
    """Mounted narrowest first: a fixed path, a pattern, then a pattern
    that takes the rest (``{x:path}``)."""
    return 2 if ":path}" in path else 1 if "{" in path else 0


def _overlap(one: str, two: str) -> bool:
    a, b = one.strip("/").split("/"), two.strip("/").split("/")
    if len(a) != len(b) or any(":path}" in part for part in (*a, *b)):
        return False
    return all(x == y or x.startswith("{") or y.startswith("{") for x, y in zip(a, b, strict=True))


def _named(fn: Callable[..., Any]) -> str:
    return f"{fn.__module__}.{fn.__qualname__}"


def _register_one(
    fastapi: FastAPI,
    bretzel_app: BretzelApp,
    page_fn: Callable[..., Any],
    meta: Any,
) -> None:
    """Register a single page handler against every method it accepts."""

    async def _handler(request: Request) -> Response:
        # Path params arrive as a Mapping on Starlette — we coerce
        # to a plain dict so the pipeline sees a stable shape.
        path_params = dict(request.path_params)
        # The ctx was built by the render-context middleware ; pull it
        # off the active task rather than reconstructing.
        from bretzel.render.context import current_context

        ctx = current_context()

        # ── Partial-nav detection ──────────────────────────────────
        # When an htmx-boosted internal link fires, htmx sends:
        #     HX-Request: true
        #     HX-Target:  outlet_<layout_fn.__name__>
        # We walk the target page's layout chain (innermost → outermost
        # via the ``parent=`` decorator chain) looking for the layout
        # whose outlet matches ``HX-Target``. A match means the request
        # is a partial swap targeting THAT layout's outlet; the
        # pipeline will render the layouts *inside* the match plus the
        # page, but skip everything outside (already mounted in the
        # browser). Initial loads / F5 / non-htmx clients miss the
        # match and fall through to the full render path.
        #
        # This covers both intra-section nav (HX-Target = innermost
        # layout outlet → page-only render, same as before) and cross-
        # section nav (HX-Target = an ancestor layout's outlet, e.g.
        # a sidebar in the outer ``shell`` jumping between
        # ``admin_shell`` and ``billing_shell`` siblings → renders the
        # whole inner sub-chain into the shared ``outlet_shell``).
        hx_request = request.headers.get("HX-Request") == "true"
        hx_target = request.headers.get("HX-Target", "")
        in_chain = (
            hx_request
            and meta.layout is not None
            and bool(hx_target)
            and _match_outlet_in_chain(meta.layout, hx_target) is not None
        )
        if in_chain:
            ctx.is_partial = True
            ctx.partial_target = hx_target
        elif hx_request and hx_target.startswith(outlet_id_for("")):
            # A boosted link into a page that does not live in that
            # outlet's layout — no layout at all (a full-screen view), or
            # another chain. The whole document swapped INTO the old
            # outlet kept the old shell around it: the browser loads the
            # page itself instead.
            response = Response(status_code=200)
            response.headers["HX-Redirect"] = header_address(request.url.path + (
                f"?{request.url.query}" if request.url.query else ""
            ))
            response.headers.append("Vary", "HX-Request, HX-Target")
            response.headers["Cache-Control"] = "no-store"
            return response

        try:
            result = await render_page(
                bretzel_app, page_fn, ctx=ctx, path_params=path_params
            )
        except PageRedirectError as jump:
            # ``redirect()`` while the page rendered: an address that only
            # leads elsewhere. 307 keeps the method.
            return redirect_response(request, jump.url, status_code=307)
        if result.visible_end is not None:
            response = _in_two_writes(request, result)
        else:
            response = HTMLResponse(content=result.body, status_code=result.status_code)
        # Push pipeline-emitted headers (e.g. ``HX-Trigger`` carrying
        # the new title on a partial nav) onto the response.
        carry_headers(response, result.headers)
        # The same URL answers a whole document or an outlet fragment,
        # depending on two request headers. Without ``Vary`` the browser
        # files the fragment under the page's URL, and Back or a restored
        # tab shows it raw: no <head>, no CSS, the ``<bz-patch>`` JSON as
        # text. A fragment is never a document, so it is never stored.
        response.headers.append("Vary", "HX-Request, HX-Target")
        if ctx.is_partial:
            response.headers["Cache-Control"] = "no-store"
        return response

    for method in meta.methods:
        fastapi.add_api_route(
            meta.path,
            _handler,
            # A page that answers GET answers HEAD: link checkers, monitors
            # and crawlers ask HEAD first, and FastAPI does not add it.
            methods=[method, "HEAD"] if method == "GET" else [method],
            response_class=HTMLResponse,
            include_in_schema=False,
            name=page_fn.__qualname__,
        )


def _in_two_writes(request: Request, result: RenderResult) -> StreamingResponse:
    """A page that hides something at load (``render/later.py``): what shows
    leaves first, and the browser shows it while the rest is on its way.

    Compressed here, and flushed after the first write: Starlette's
    ``GZipMiddleware`` keeps a streamed response's bytes in its compressor
    until the next ones, so the visible part would wait for the hidden one.
    A response that already names its encoding passes that middleware as
    it is. Everything is decided before the first byte — status, headers,
    cookies — since the whole page is built first.
    """
    first = result.body[: result.visible_end].encode()
    rest = result.body[result.visible_end :].encode()
    gzip = "gzip" in request.headers.get("accept-encoding", "")

    async def writes() -> AsyncIterator[bytes]:
        # The first write goes out before the rest is even compressed.
        if not gzip:
            yield first
            await asyncio.sleep(0)
            yield rest
            return
        # Level 6, as ``GZipMiddleware`` (``server/lifecycle.py``).
        packer = zlib.compressobj(6, zlib.DEFLATED, 31)
        yield packer.compress(first) + packer.flush(zlib.Z_SYNC_FLUSH)
        await asyncio.sleep(0)
        yield packer.compress(rest) + packer.flush()

    response = StreamingResponse(
        writes(), status_code=result.status_code, media_type="text/html; charset=utf-8",
    )
    response.headers.append("Vary", "Accept-Encoding")
    # A proxy in front (nginx buffers by default) would glue the two writes
    # back together: the page stays right, the head start is lost.
    response.headers["X-Accel-Buffering"] = "no"
    if gzip:
        response.headers["Content-Encoding"] = "gzip"
    return response


def _match_outlet_in_chain(
    layout_fn: Callable[..., Any], hx_target: str
) -> Callable[..., Any] | None:
    """Return the layout in ``layout_fn``'s chain whose outlet matches
    ``hx_target``, or ``None`` if no layer in the chain matches.

    Delegates the walk to :func:`bretzel.render.pipeline._resolve_layout_chain`
    so we share the cycle detection + ``_bz_layout.parent`` traversal
    discipline with the pipeline's own chain resolution. Layout names
    are unique within an app, so iteration order (outermost-first vs
    innermost-first) doesn't affect the match — there's at most one.
    """
    for fn in _resolve_layout_chain(layout_fn):
        if hx_target == outlet_id_for(fn.__name__):
            return fn
    return None
