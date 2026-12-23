"""Exception handlers — turn raised errors into Bretzel-rendered pages.

Four handlers wired at startup, one per concrete exception class :

- :class:`StarletteHTTPException` — covers ``abort(code)``, FastAPI's own
  404 routing fallback, and anything else handlers raise as
  ``HTTPException``.
- :class:`AuthRequiredError` — an anonymous visitor resolving a
  ``UserState``. Raised by ``state/registry.py``, which may not import
  Starlette, so the mapping to 401 belongs here.
- :class:`BretzelError` — framework internals signalling a bug ;
  always renders the 500 page (message kept in debug, stripped in
  prod).
- :class:`Exception` (catch-all) — wired **only** when
  ``config.expose_errors`` is False: the last resort, outside every
  middleware (no render context, no security headers). What a route lets
  through is answered before, inside the stack, by
  ``RenderContextMiddleware`` (:func:`render_error`, :func:`error_detail`).

Each handler looks up an optional user-registered
``@error_page(code)`` function in ``app._error_handlers`` and runs it
through the standard :func:`render_page` pipeline. If lookup fails
— or the user page itself raises during render — we fall back to
the self-contained :func:`default_error_page` HTML (no Tailwind /
runtime dependencies, works even if the theme is broken).

A page is for the browser. A caller that asks for no HTML — a program
reading the app's JSON API, ``curl`` — gets FastAPI's own answer,
``{"detail": …}`` in JSON, the shape an existing FastAPI app already
promised its clients. The browser and the runtime's own requests ask
for HTML (``Accept: text/html``, ``HX-Request``).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import TYPE_CHECKING

from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response

from bretzel.render.context import forget_drawing, maybe_current_context
from bretzel.render.pipeline import render_page
from bretzel.server.errors import (
    AuthRequiredError,
    BretzelError,
    default_error_page,
)
from bretzel.server.navigation import response_is_read_by_htmx

if TYPE_CHECKING:
    from fastapi import FastAPI

    from bretzel.render.types import BretzelApp


_log = logging.getLogger("bretzel.server.errors")


def register_error_handlers(fastapi: FastAPI, bretzel_app: BretzelApp) -> None:
    """Wire the four exception handlers on the FastAPI app.

    Order of registration doesn't matter — Starlette dispatches by
    concrete exception type, picking the most specific subclass
    match. The catch-all is opt-out (only added when
    ``config.expose_errors`` is False) so dev keeps the FastAPI traceback
    page.
    """
    # Exposure, not verbosity: the detail of an exception that goes out
    # in the response is a security decision. ``expose_errors`` defaults
    # to the mode but can be set on its own (``mode="dev",
    # expose_errors=False`` to test the real error pages).
    expose = bool(getattr(bretzel_app.config, "expose_errors", False))

    async def on_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> Response:
        return await render_error(
            bretzel_app,
            request,
            exc.status_code,
            detail=str(exc.detail) if exc.detail else "",
            raw=exc.detail,
            headers=getattr(exc, "headers", None),
        )

    async def on_auth_required(
        request: Request,
        exc: AuthRequiredError,
    ) -> Response:
        # No log : an anonymous visitor hitting a user-scoped page is a
        # normal outcome, not an incident. Detail stays out of the
        # response — "who is missing" is never the client's business.
        return await render_error(bretzel_app, request, 401)

    async def on_bretzel_error(
        request: Request,
        exc: BretzelError,
    ) -> Response:
        _log.exception("BretzelError caught", exc_info=exc)
        # Surface the message in debug, strip in prod : keeps internal
        # invariants from leaking on a production page.
        detail = str(exc) if expose else ""
        return await render_error(bretzel_app, request, 500, detail=detail)

    fastapi.add_exception_handler(StarletteHTTPException, on_http_exception)
    fastapi.add_exception_handler(AuthRequiredError, on_auth_required)
    fastapi.add_exception_handler(BretzelError, on_bretzel_error)

    if not expose:

        async def on_unhandled(
            request: Request,
            exc: Exception,
        ) -> Response:
            _log.exception("Unhandled exception", exc_info=exc)
            return await render_error(bretzel_app, request, 500)

        fastapi.add_exception_handler(Exception, on_unhandled)


# ───────────────────────────────────────────────────────────────────────────
# Render path — user handler with fallback to the static HTML page
# ───────────────────────────────────────────────────────────────────────────


def error_detail(app: BretzelApp, exc: BaseException) -> str:
    """What an unexpected exception shows of itself: its type and message
    with ``expose_errors``, nothing otherwise — it can name a table, a
    file, an invariant of the app."""
    return f"{type(exc).__name__}: {exc}" if app.config.expose_errors else ""


async def render_error(
    app: BretzelApp,
    request: Request,
    status_code: int,
    *,
    detail: str = "",
    raw: object = None,
    headers: dict[str, str] | None = None,
) -> Response:
    """Render the user-registered ``@error_page(code)`` page, or fallback.

    A caller that asks for no HTML gets ``{"detail": …}`` instead (cf.
    the module docstring): ``raw`` when the exception carried one, as
    FastAPI answers it, else ``detail`` or the status's own phrase. The
    browser and the runtime ask for HTML (``Accept: text/html``,
    ``HX-Request``).

    Layered fallback :

    1. user handler exists + render succeeds → that HTML
    2. user handler exists but render raises → log + static fallback
    3. no user handler → static fallback

    ``headers`` are the exception's own (``WWW-Authenticate``,
    ``Retry-After``): whatever form the answer takes, they win.
    """
    if not ("text/html" in request.headers.get("accept", "")
            or response_is_read_by_htmx(request)):
        body = raw if raw is not None else detail or HTTPStatus(status_code).phrase
        return JSONResponse({"detail": body}, status_code=status_code, headers=headers)
    page_fn = app._error_handlers.get(status_code)
    if page_fn is not None:
        ctx = maybe_current_context()
        if ctx is not None:
            # The page that raised may have drawn half its tree, under the
            # same layout as this one: the error page starts from the
            # request as it was before (``forget_drawing``), with none of
            # what that page half-wrote into the states.
            forget_drawing(ctx)
            if ctx.state_registry is not None:
                ctx.state_registry.discard()
            try:
                result = await render_page(app, page_fn, ctx=ctx)
                return _html(result.body, status_code, result.headers, headers)
            except Exception as exc:
                # A broken error page must NEVER take down the whole
                # response chain. Log, then degrade to the static HTML.
                _log.exception(
                    "Error page render failed (code=%s)",
                    status_code,
                    exc_info=exc,
                )

    body = default_error_page(status_code, message=detail or None)
    return _html(body, status_code, headers)


def _html(body: str, status_code: int, *headers: Mapping[str, str] | None) -> HTMLResponse:
    """The error page and its headers, the last given winning."""
    response = HTMLResponse(content=body, status_code=status_code)
    for given in headers:
        carry_headers(response, given or {})
    return response


def carry_headers(response: Response, headers: Mapping[str, str]) -> None:
    """Put ``headers`` on ``response`` — but for the entity ones, which
    Starlette computes from the body."""
    for name, value in headers.items():
        if name.lower() not in ("content-length", "content-type"):
            response.headers[name] = value
