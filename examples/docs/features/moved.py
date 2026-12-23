"""MOVED — addresses that only lead to another page.

Links to the docs live in posts, answers and other people's notes, so an
address that served a page keeps answering: each chapter merged into
another leads to the page that now covers its subject, and each recipe's
title address leads to the recipe. They are left out of the sitemap: an
address that only leads to another one is not published.

They answer a permanent redirect (308) and keep the query, so a post's
``?from=`` reaches the page. That is why they are plain routes and not
pages: ``redirect()`` while a page draws answers a temporary 307.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response

from bretzel import Bretzel
from bretzel.server import redirect_response
from examples.docs.features.recipes import BY_TITLE, alias_url

#: Old address → the page that covers it now.
MOVED = {
    "/quickstart": "/",
    "/how": "/",
    "/traps": "/",
    "/capabilities": "/",
    "/describe": "/pages",
    "/scrolling": "/pages",
    "/check": "/testing",
    "/state-server": "/state",
    "/state-client": "/state",
    "/actions-server": "/actions",
    "/actions-client": "/actions",
    "/reactivity-server": "/refresh",
    "/cadence": "/refresh",
    "/reactivity-client": "/expressions",
    "/runtime": "/expressions",
    "/tree": "/cheatsheet",
    "/app-map": "/structure",
    # The FastAPI recipe's title said "Add screens to…" until 2026-12-18.
    "/recipes/add-screens-to-a-fastapi-app": "/recipes/existing-fastapi",
}


def addresses() -> dict[str, str]:
    """Every address that only leads to another: the moved chapters, then
    the recipes' title addresses."""
    return {**MOVED, **{alias_url(r): r.path for r in BY_TITLE.values()}}


def leads_to(new: str) -> Callable[[Request], Awaitable[Response]]:
    async def moved(request: Request) -> Response:
        query = request.url.query
        return redirect_response(request, f"{new}?{query}" if query else new,
                                 status_code=308)
    return moved


def mount(app: Bretzel) -> None:
    for old, new in addresses().items():
        app.fastapi.add_api_route(old, leads_to(new), methods=["GET", "HEAD"],
                                  include_in_schema=False)
