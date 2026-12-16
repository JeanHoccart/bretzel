"""ScreenHintMiddleware — a phone's first page is drawn for a phone.

``Screen`` reads the ``bz_screen`` cookie, which the boot script writes
from ``matchMedia`` (``render/shell.py``). A first visit has no cookie
yet: the page was drawn for a desktop, and on a phone the boot script
spent a reload to draw it again — the slowest network paying a second
load.

Chromium browsers (Chrome, Edge, Samsung Internet, Opera) say on that
very first request whether they are a phone: ``Sec-CH-UA-Mobile: ?1``, a
client hint sent without being asked for. With no cookie, that request is
taken as the cookie a phone writes — mobile, touch — so ``Screen`` draws
the phone layout, and the response sets the cookie to that same value.
The boot script compares the cookie the page was drawn from with the
real viewport: equal, it does not reload.

A hint is not a width. A phone held wider than the breakpoint (landscape)
or without a coarse pointer is corrected by the boot script, one reload,
as before. A cookie, once written, always wins: the hint only fills its
absence. Safari and Firefox send no hint: nothing changes for them.
"""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bretzel.runtime.protocol import SCREEN_COOKIE

#: The client hint, and the value a phone sends.
_HINT = b"sec-ch-ua-mobile"
_PHONE = b"?1"

#: The cookie a phone's boot script writes: ``{mobile},{touch}``
#: (``render/screen._parse_cookie``).
_PHONE_SHAPE = "1,1"

#: The boot script's own lifetime for the cookie (``max-age``), so the one
#: the server sets is the same cookie.
_ONE_YEAR = 31536000

_COOKIE = SCREEN_COOKIE.encode("latin-1")


def _has_screen_cookie(headers: list[tuple[bytes, bytes]]) -> bool:
    return any(
        name.strip() == _COOKIE
        for key, value in headers if key == b"cookie"
        for name, _, _ in (pair.partition(b"=") for pair in value.split(b";"))
    )


def says_it_is_a_phone(scope: Scope) -> bool:
    """A page load from a browser that says it is a phone, with no
    ``bz_screen`` cookie yet."""
    if scope["type"] != "http" or scope.get("method") not in ("GET", "HEAD"):
        return False
    headers = scope.get("headers", [])
    hinted = any(key == _HINT and value.strip() == _PHONE for key, value in headers)
    return hinted and not _has_screen_cookie(headers)


def _with_phone_cookie(headers: list[tuple[bytes, bytes]]) -> list[tuple[bytes, bytes]]:
    """``headers`` with the phone's cookie added to the FIRST ``cookie``
    header: a request reads its cookies from that one only."""
    pair = _COOKIE + b"=" + _PHONE_SHAPE.encode("latin-1")
    out = list(headers)
    for i, (key, value) in enumerate(out):
        if key == b"cookie":
            out[i] = (key, value + b"; " + pair)
            return out
    out.append((b"cookie", pair))
    return out


class ScreenHintMiddleware:
    """Draw a phone's first page for a phone, and set the cookie that says so."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not says_it_is_a_phone(scope):
            await self.app(scope, receive, send)
            return
        scope = {**scope, "headers": _with_phone_cookie(scope.get("headers", []))}
        cookie = (f"{SCREEN_COOKIE}={_PHONE_SHAPE}; Path=/; Max-Age={_ONE_YEAR}; "
                  "SameSite=Lax" + ("; Secure" if scope.get("scheme") == "https" else ""))

        async def send_with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [
                    *message.get("headers", ()), (b"set-cookie", cookie.encode("latin-1"))]}
            await send(message)

        await self.app(scope, receive, send_with_cookie)
