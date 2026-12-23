"""Session-cookie middleware — `Bretzel_session`.

Tiny on purpose : the session id is a random opaque string the state
registry uses to scope per-session storage, and the cookie carries it
SIGNED (:func:`bretzel.server.auth.session_cookie`): an id this server did
not mint is replaced by a fresh one. The request says whether its session
was minted just now (``request.state.session_fresh``): the SSE route
refuses those — a page always comes first.

Outermost framework middleware in inbound order : also parses the
inbound ``Cookie`` header once and stashes it on
``request.state.cookies`` so the auth middleware doesn't re-parse.
"""

from __future__ import annotations

import secrets

from starlette.datastructures import MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bretzel.server.auth import (
    COOKIE_SESSION,
    REVOKED_SESSIONS,
    parse_cookies_from_scope,
    resolve_cookie_secure,
    session_cookie,
    session_of_cookie,
    verify_session_key,
)
from bretzel.server.middleware._state import ensure_state, read_header


class SessionMiddleware:
    """Read or mint the ``Bretzel_session`` cookie on every request."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_age_seconds: int,
        secure: bool | None,
        session_key: bytes = b"",
        bretzel_app: object = None,
    ) -> None:
        self.app = app
        self._max_age = max_age_seconds
        # Where revoked sessions are recorded: the app's state backend,
        # read at request time (it is wired at startup, after us).
        self._bretzel = bretzel_app
        # Verifies the keys of :func:`bretzel.auth.session_key`. Empty in
        # a rig that builds the middleware by hand: no key opens anything
        # then — an empty HMAC key is forgeable by anyone.
        self._session_key = session_key
        # ``None`` = derive from EACH request's scheme. The middleware
        # is built once at startup, and the transport is a property of
        # the request: the same app can be reached over http and over
        # https (proxy, internal health check).
        self._secure_override = secure

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        cookies = parse_cookies_from_scope(scope)
        # A program holding a session key acts in THAT session, ahead of
        # any cookie: it named the session on purpose. No cookie is set
        # back — the key is how it comes again.
        existing = self._keyed_session(scope) or session_of_cookie(
            cookies.get(COOKIE_SESSION), self._session_key)
        if existing and await self._revoked(existing):
            existing = None  # left by a logout or a login: a fresh one
        if existing:
            session_id = existing
            mint_fresh = False
        else:
            session_id = secrets.token_hex(16)
            mint_fresh = True

        state = ensure_state(scope)
        state.cookies = cookies
        state.session_id = session_id
        state.session_fresh = mint_fresh

        # ``auth.login`` / ``auth.logout`` ROTATE the session cookie
        # through the render context's ``new_cookies`` pipeline — we only
        # emit ours when we have just minted a fresh one.
        cookie_header = _format_session_cookie(
            session_cookie(session_id, self._session_key),
            max_age=self._max_age,
            secure=resolve_cookie_secure(
                scope.get("scheme"), self._secure_override
            ),
        ) if mint_fresh else None

        async def send_settled(message: Message) -> None:
            if message["type"] == "http.response.start":
                # Before the browser reads that it signed out: whatever
                # follows (a stream, a background task, a client gone),
                # the session it left is closed.
                await self._record_revocations(scope)
                if cookie_header and not _already_written(message):
                    MutableHeaders(scope=message).append("set-cookie", cookie_header)
            await send(message)

        try:
            await self.app(scope, receive, send_settled)
        finally:
            # A sign-out after the response started, or with none at all.
            await self._record_revocations(scope)

    def _backend(self) -> object | None:
        return getattr(self._bretzel, "_state_backend", None)

    async def _revoked(self, session_id: str) -> bool:
        backend = self._backend()
        if backend is None:
            return False
        return await backend.load("session", _revoked_key(session_id)) is not None

    async def _record_revocations(self, scope: Scope) -> None:
        """Record the sessions ``auth.login`` / ``auth.logout`` left — for
        as long as a session lives, after which nothing opens it anyway."""
        backend = self._backend()
        for session_id in scope.pop(REVOKED_SESSIONS, ()):
            if backend is not None:
                await backend.save("session", _revoked_key(session_id),
                                   {"revoked": True}, ttl=self._max_age)

    def _keyed_session(self, scope: Scope) -> str | None:
        """The session an ``Authorization: Bearer`` session key opens."""
        if not self._session_key:
            return None
        scheme, _, key = (read_header(scope, "authorization") or "").partition(" ")
        if scheme.lower() != "bearer":
            return None
        return verify_session_key(key.strip(), self._session_key)


#: The prefix of a session ``Set-Cookie``, in bytes — that is the form
#: headers travel in inside an ASGI message.
_SESSION_PREFIX = f"{COOKIE_SESSION}=".encode("latin-1")


def _already_written(message: Message) -> bool:
    """Has a more INNER layer already set the session cookie?

    It alone is right. This middleware is the outermost, so its
    ``Set-Cookie`` would be added LAST — and for one name, it is the last
    value the browser keeps. Without this test, a sign-in on a request
    **with no prior session** went out with two
    ``Set-Cookie: Bretzel_session``: the one we had just minted, and the
    one ``auth.login`` had rotated the session to. Ours won.

    That was not merely inelegant: during that request, session-scoped
    state is written under the rotated identifier, the very one the
    browser was not going to keep — so a draft set in the sign-in handler
    was lost on the next page. And the anti-fixation rotation was no more
    than an intention.
    """
    return any(
        key == b"set-cookie" and value.startswith(_SESSION_PREFIX)
        for key, value in message.get("headers", ())
    )


def _revoked_key(session_id: str) -> str:
    """Where a revoked session is recorded: in its own namespace."""
    return f"{session_id}:__revoked__"


def _format_session_cookie(value: str, *, max_age: int, secure: bool) -> str:
    """Build the ``Set-Cookie`` header value via Starlette's own formatter.

    Delegating to a throwaway :class:`Response` keeps us bit-identical
    to whatever ``Response.set_cookie`` writes everywhere else — no
    drift between the session middleware and the
    ``RenderContext.new_cookies`` outbound path.
    """
    dummy = Response()
    dummy.set_cookie(
        COOKIE_SESSION,
        value,
        max_age=max_age,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )
    for k, v in dummy.raw_headers:
        if k == b"set-cookie":
            return v.decode("latin-1")
    raise RuntimeError("Response.set_cookie produced no Set-Cookie header")
