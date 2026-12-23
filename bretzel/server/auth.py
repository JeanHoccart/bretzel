"""Sign-in: who is signed in, ``login``, ``logout``, and the ways in."""

from __future__ import annotations

import contextlib
import logging
import secrets
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from starlette.requests import cookie_parser

from bretzel.core import TRACKER as _TRACKER
from bretzel.render.context import current_context
from bretzel.server.crypto import sign as _crypto_sign
from bretzel.server.crypto import verify as _crypto_verify

# The two identity DECLARATIONS, re-exported here so the whole subject
# fits in one import (``from bretzel import auth``). They live in
# ``decorators/identity.py`` because they share no plumbing with the
# cookie — only the domain.
from bretzel.server.decorators.identity import door, source

if TYPE_CHECKING:
    from starlette.types import Scope

#: **What the user writes** — what this docstring announces.
#:
#: The VERBS act immediately; the two NOUNS declare, and nothing
#: happens before ``app.include(...)``. The word's shape says which of
#: the two you are reading — cf. the docstring of
#: :mod:`bretzel.server.decorators.identity`.
__all__ = [
    "login",
    "logout",
    "user_id",
    "is_authenticated",
    "session_key",
    "source",
    "door",
]

#: **Re-exported for the other layers, not for an app author.**
#: ``middleware/auth.py`` verifies the cookie, ``middleware/session.py``
#: parses it, ``config`` decides its ``Secure`` attribute.
_INTERNAL = [
    "COOKIE_AUTH",
    "COOKIE_SESSION",
    "verify_auth_cookie",
    # ``middleware/session.py`` reads the key of :func:`session_key`.
    "verify_session_key",
    # … and the session cookie, signed.
    "session_cookie",
    "session_of_cookie",
    # A signed-in browser's cookies minted outside a request, and read
    # back: ``bretzel.probe`` signs a window in and reads its session.
    "identity_cookies",
    "identity_of_cookies",
    # The identity chain, played on a raw request. ``AuthMiddleware``
    # calls it on every request and ``user_id(request)`` is its public
    # door — so an app never has to name it.
    "resolve_identity",
    # The request → instance climb, shared with ``oauth.py``.
    "app_of",
    "parse_cookies_from_scope",
    "resolve_cookie_secure",
    "request_scheme",
    # ``AuthUser`` is what ``middleware/auth.py`` sets on
    # ``request.state.user``. An app neither builds nor reads it: it
    # reads ``auth.user_id()`` and joins on ITS user table.
    "AuthUser",
    # Imported from ``render``, used by the public functions. It
    # appears here by plain module visibility — not a re-export.
    "current_context",
]

_log = logging.getLogger("bretzel.server.auth")

# ── Cookie names ───────────────────────────────────────────────────────────

COOKIE_AUTH = "Bretzel_auth"
COOKIE_SESSION = "Bretzel_session"


def resolve_cookie_secure(scheme: str | None, override: bool | None) -> bool:
    """Should the ``Secure`` attribute be set on the cookies?

    It is a question of **transport**, not of environment: a ``Secure``
    cookie is simply not sent back by the browser on an ``http://``
    origin. So it is derived from the request's scheme.

    This replaces a ``secure=not debug`` that tied cookie security to the
    application's mode. A lived, reproduced consequence: an internal tool
    in ``mode="prod"`` behind a LAN without TLS set ``Secure`` cookies the
    browser never sent back — session and auth dead, with no error and no
    log, the only workaround being to go back to ``mode="dev"``, which
    exposed stack traces along the way. The trap was invisible locally:
    browsers treat ``localhost`` and ``127.0.0.1`` as trusted origins and
    accept ``Secure`` cookies there.

    ``override`` (``config.secure_cookies``) short-circuits the
    derivation. It is necessary behind a proxy terminating TLS: uvicorn
    only rewrites ``scope["scheme"]`` from ``X-Forwarded-Proto`` when it
    was started with ``proxy_headers=True``. Without that the application
    sees ``http`` and would underestimate.

    Unknown scheme (synthetic render context, tests) → ``False``: only a
    positive ``https`` justifies hardening, and being wrong the other way
    would break the session instead of protecting it.
    """
    if override is not None:
        return override
    return (scheme or "").lower() == "https"


def request_scheme(request: Any) -> str:
    """A request's scheme, tolerating duck-typed objects.

    ``RenderContext.request`` is typed ``Any`` — the render base layer
    does not know Starlette — and is a plain sentinel in test contexts.
    """
    url = getattr(request, "url", None)
    scheme = getattr(url, "scheme", None) if url is not None else None
    if scheme is None:
        scheme = getattr(request, "scheme", None)
    return str(scheme or "")


def _ctx_cookie_secure(ctx: Any) -> bool:
    """``Secure`` for the cookies set from a render context."""
    config = getattr(ctx.app, "config", None)
    override = getattr(config, "secure_cookies", None) if config else None
    return resolve_cookie_secure(request_scheme(ctx.request), override)


def parse_cookies_from_scope(scope: Scope) -> dict[str, str]:
    """Parse the ``Cookie`` headers on an ASGI scope into a name→value dict.

    As browsers write them: a neighbour's cookie the RFC would refuse
    (``theme={"a":1}``) costs none of the others. Called once per request
    by the session middleware, which stashes the result on
    ``request.state.cookies`` so downstream middlewares (auth) read by
    lookup instead of re-parsing.
    """
    jar: dict[str, str] = {}
    for k, v in scope.get("headers", ()):
        if k == b"cookie":
            jar.update(cookie_parser(v.decode("latin-1")))
    return jar


@dataclass(frozen=True, slots=True)
class AuthUser:
    """Minimal auth identity — the framework only knows the id.

    Apps that need profile / role / email join from their own user
    table using ``auth.user_id()`` as the join key.
    """

    id: str
    is_authenticated: bool = True


# ───────────────────────────────────────────────────────────────────────────
# Login / logout
# ───────────────────────────────────────────────────────────────────────────


def login(user_id: str) -> None:
    """Open a session for ``user_id`` — the proof already happened.

    This function verifies **nothing**: the password, the OAuth code or
    the SSO assertion were judged before, by the app or by a door. What
    it does is transport — setting down what it takes to recognise this
    identity on the next request.

    Side-effects:

    1. Rotate ``Bretzel_session`` (anti-fixation — a fresh session id
       prevents pre-login session-fixation attacks).
    2. Set ``Bretzel_auth`` cookie (HMAC-signed) carrying ``user_id``
       + expiry timestamp.
    3. Update ``request.state.user`` so the rest of the request
       already sees the authenticated identity.

    The string requirement on ``user_id`` is intentional: whatever
    primary key the app uses (UUID, integer, email…) gets stringified
    upstream so we have one shape to sign and ship around.
    """
    if not isinstance(user_id, str) or not user_id:
        raise TypeError("user_id must be a non-empty string.")

    ctx = current_context()
    max_age_days = _session_max_age_days(ctx)
    expires_at = int(time.time()) + max_age_days * 86400
    secure = _ctx_cookie_secure(ctx)

    # Anti-fixation : rotate session id at every privilege change — and
    # revoke the one left behind (``_revoke_session``).
    _revoke_session(ctx)
    ctx.session_id = secrets.token_hex(16)

    cookie_value = _auth_cookie(_derived_key(ctx, "_auth_key"), ctx.session_id,
                                user_id, expires_at)
    ctx.set_cookie(
        COOKIE_AUTH,
        cookie_value,
        max_age=expires_at - int(time.time()),
        httponly=True,
        samesite="lax",
        secure=secure,
    )
    ctx.set_cookie(
        COOKIE_SESSION,
        _signed_session(ctx),
        max_age=max_age_days * 86400,
        httponly=True,
        samesite="lax",
        secure=secure,
    )

    # Make the new identity available immediately for the remainder
    # of this request.
    ctx.user_id = user_id
    _forget_identity(ctx)
    _attach_user(ctx, AuthUser(id=user_id))


def _auth_cookie(key: bytes, session_id: str, user_id: str, expires_at: int) -> str:
    """The auth cookie's value. Signed FOR its session (``sid|user``): it
    opens nothing without it, and a revoked session takes it down."""
    return _sign_until(key, f"{session_id}{_BOUND}{user_id}", expires_at)


def identity_cookies(config: Any, user_id: str) -> dict[str, str]:
    """The two cookies of a browser signed in as ``user_id``, in a fresh
    session — what :func:`login` sets, minted without a request.

    For a harness that drives a browser (``bretzel.probe``): the proof is
    the harness's, as it is the app's in :func:`login`. ``config`` is the
    app's ``BretzelConfig``, whose derived keys sign both.
    """
    if not isinstance(user_id, str) or not user_id:
        raise TypeError("user_id must be a non-empty string.")
    session_id = secrets.token_hex(16)
    expires_at = int(time.time()) + _max_age_days(config) * 86400
    return {
        COOKIE_SESSION: session_cookie(session_id, config._session_key),
        COOKIE_AUTH: _auth_cookie(config._auth_key, session_id, user_id, expires_at),
    }


def identity_of_cookies(config: Any, jar: dict[str, str]) -> tuple[str | None, str | None]:
    """``(session id, user id)`` a browser's cookies carry, as the app
    reads them — ``None`` for what this server did not sign, and for a user
    whose cookie belongs to another session."""
    session_id = session_of_cookie(jar.get(COOKIE_SESSION), config._session_key)
    subject = verify_auth_cookie(jar.get(COOKIE_AUTH, ""), config._auth_key)
    return session_id, _user_bound_to(subject, session_id)


#: Kept apart from the session KEYS of :func:`session_key`, signed with the
#: same derived key: a cookie is not a key, and a key is not a cookie.
_COOKIE_DOMAIN = "session-cookie|"


def session_cookie(session_id: str, key: bytes) -> str:
    """The value of the session cookie: the id and its signature.

    ⚠️ Unsigned, the cookie would be whatever the client sent: a script
    could invent a new session on every request, and the per-session
    stream ceiling of SSE would count nothing. A signed id is one THIS
    server minted.
    No key (a rig that builds the middleware by hand): the bare id.
    """
    if not key:
        return session_id
    return f"{session_id}.{_crypto_sign(key, _COOKIE_DOMAIN + session_id)}"


def session_of_cookie(value: str | None, key: bytes) -> str | None:
    """The session id a cookie carries, or ``None`` when this server did
    not sign it (invented, altered, or from before the signature)."""
    if not value:
        return None
    if not key:
        return value
    session_id, _, sig = value.rpartition(".")
    if not session_id or not _crypto_verify(key, _COOKIE_DOMAIN + session_id, sig):
        return None
    return session_id


def _signed_session(ctx: Any) -> str:
    """``ctx.session_id`` as its cookie carries it."""
    config = getattr(getattr(ctx, "app", None), "config", None)
    return session_cookie(ctx.session_id, getattr(config, "_session_key", b"") or b"")


def logout() -> None:
    """Clear the auth cookie + rotate the session id.

    Idempotent — safe to call when the session is already anonymous.

    The session left is revoked in the app's state store, for as long as
    the store remembers: in memory, until the next restart (``state_url``).
    """
    ctx = current_context()
    ctx.delete_cookie(COOKIE_AUTH)
    # Rotate session so anything tied to the previous one (e.g.,
    # cart contents, in-flight forms) starts fresh on the next page —
    # and REVOKE that one server-side: deleting the cookie only tells this
    # browser, and a copy taken before (a shared computer) would keep the
    # account open.
    _revoke_session(ctx)
    ctx.session_id = secrets.token_hex(16)
    secure = _ctx_cookie_secure(ctx)
    ctx.set_cookie(
        COOKIE_SESSION,
        _signed_session(ctx),
        max_age=_session_max_age_days(ctx) * 86400,
        httponly=True,
        samesite="lax",
        secure=secure,
    )
    ctx.user_id = None
    _forget_identity(ctx)
    _attach_user(ctx, None)


def session_key() -> str:
    """A key that lets another program act in THIS browser session.

    Sent as ``Authorization: Bearer <key>``, it makes a request run in the
    session that minted it: the same ``SessionState``, saved the same way,
    and the session's open windows refresh as after a click. A script, a
    ``curl``, a phone that scanned a code joins the visitor's session
    instead of opening its own.

    It carries the session, not the identity: the signed-in user is not
    in it, so a ``UserState`` stays out of reach. It CONTAINS the session
    id, readable: whoever holds it holds the session, as with the cookie.
    The signature makes it a key the server minted — a bearer token of
    the app's own is not mistaken for a session — and its expiry, the
    session's lifetime, bounds the key, not the id inside it. After
    :func:`login` / :func:`logout`, which rotate the session, it still
    opens the OLD one — the one the browser has left.

    The expiry is rounded to the day: the key stays the same from one
    render to the next, so a visitor who copied it and reloads sees the
    one they copied.
    """
    ctx = current_context()
    _TRACKER.note_session()
    expires_at = (int(time.time()) // 86400 + _session_max_age_days(ctx) + 1) * 86400
    return _sign_until(_derived_key(ctx, "_session_key"), ctx.session_id, expires_at)


# ───────────────────────────────────────────────────────────────────────────
# Read API
# ───────────────────────────────────────────────────────────────────────────


def user_id(request: Any = None) -> str | None:
    """Return the authenticated user id, or ``None`` for an anonymous request."""
    if request is not None:
        return resolve_identity(request)
    _TRACKER.note_session()
    return current_context().user_id


def is_authenticated() -> bool:
    """Convenience boolean wrapper around :func:`user_id`."""
    return user_id() is not None


# ───────────────────────────────────────────────────────────────────────────
# Cookie verification (used by ``server/middleware/auth.py``)
# ───────────────────────────────────────────────────────────────────────────


def verify_auth_cookie(cookie_value: str, auth_key: bytes) -> str | None:
    """Validate a ``Bretzel_auth`` cookie and return the user id.

    Returns ``None`` for : missing cookie, malformed payload, expired
    timestamp, or signature mismatch. Constant-time signature compare
    via :func:`hmac.compare_digest`.

    ``auth_key`` is the **derived** key (``config._auth_key``), not the
    raw ``secret_key``.
    """
    return _verify_until(cookie_value, auth_key)


def verify_session_key(key: str, session_key: bytes) -> str | None:
    """Validate a :func:`session_key` and return the session id it opens.

    ``session_key`` is the derived ``config._session_key``. Same refusals
    as the auth cookie: malformed, expired, or a signature mismatch.
    """
    return _verify_until(key, session_key)


def _sign_until(key: bytes, subject: str, expires_at: int) -> str:
    """``subject:expires_at.signature`` — the auth cookie's shape, and the
    session key's."""
    payload = f"{subject}:{expires_at}"
    return f"{payload}.{_crypto_sign(key, payload)}"


def _verify_until(value: str, key: bytes) -> str | None:
    """The subject of a :func:`_sign_until` value, or ``None``."""
    if not value or "." not in value:
        return None
    try:
        payload, supplied_sig = value.rsplit(".", 1)
        # ``rsplit``: the subject may hold a ``:`` (``tenant:42``), the
        # expiry never does. ``split`` would cut at the first one and
        # refuse such an id for ever, in silence.
        subject, expires_at_str = payload.rsplit(":", 1)
        expires_at = int(expires_at_str)
    except (ValueError, IndexError):
        return None

    if not _crypto_verify(key, payload, supplied_sig):
        return None

    if int(time.time()) >= expires_at:
        return None

    return subject


def resolve_identity(request: Any, bretzel: Any = None) -> str | None:
    """The identity chain, played on a raw request.

    The four other identity reads do not answer in this place, and that
    is structural: a user middleware is the OUTERMOST
    (``lifecycle.py``: "user middlewares last so they wrap everything
    above"), so on the inbound it runs BEFORE the framework's.
    :func:`user_id` without an argument reads the render context, which
    is only set during the render; ``request.state.user`` is written by
    ``AuthMiddleware``, more inner than you. All that is left is the
    request itself.

    Verifying it requires the **derived** key — not the raw
    ``secret_key``. This function fetches the derived key from the
    application itself so the user middleware never touches a sensitive
    private attribute.

    Returns ``None`` for: no cookie, malformed cookie, expired, bad
    signature, no declared source recognising the request, or app not
    found. **One single return for every refusal**, because a guard
    middleware has only one decision to make — let through or redirect —
    and distinguishing the causes here would invite saying too much to an
    anonymous visitor ::

        from bretzel import auth
        from bretzel.server import action_path, redirect_response

        # ``action_path`` is not decorative: the sign-in form POSTs an
        # action, which a default-closed guard blocks like the rest. The
        # symptom looks like nothing — htmx follows the redirect
        # transparently and the button seems dead.
        PUBLIC = {"/login", action_path(sign_in), *app.public_paths}

        @app.middleware
        async def require_login(request, call_next):
            if request.url.path in PUBLIC or auth.user_id(request):
                return await call_next(request)
            return redirect_response(request, "/login")

    It returns the **identifier**, not a boolean: a guard that only wants
    to know "signed in?" tests the value's truth, while a guard that logs
    or authorises by role needs the name. A boolean would have forced the
    second to do the read again.

    **Once per request.** The result is kept on the ``scope``, because
    the chain is played TWICE on any protected request: the app's guard
    (the outermost middleware) asks ``auth.user_id(request)``, then
    ``AuthMiddleware``, more inner, asks the same thing again without
    being able to see the first answer. That is the recipe the
    documentation prescribes, so it is not a misuse — but without a memo,
    **the app's ``@auth.source`` function runs twice**, although it may
    verify a JWT or query a remote source.

    ``auth.login`` and ``auth.logout`` clear the memo — they change the
    identity in the middle of the request.

    **The order is the cookie first, then the ``@auth.source`` sources,
    in writing order.** The cookie leads because it is what carries
    browser sessions — by far the largest population — and because it is
    the only one the framework signed itself. An exception raised by a
    source **surfaces**: an identity read that breaks is an incident, not
    an anonymous visitor, and swallowing it would pass one for the other.
    """
    scope = getattr(request, "scope", None)
    if isinstance(scope, dict) and _MEMO in scope:
        return scope[_MEMO]

    if bretzel is None:
        # Internal callers pass it explicitly — they already have it,
        # and depending on how we are mounted would be fragile on that
        # path.
        bretzel = app_of(request)
    found = _from_signed_cookie(request, bretzel)
    if not found:
        for source in getattr(bretzel, "identity_sources", ()):
            found = source(request)
            if found:
                break
        else:
            found = None

    if isinstance(scope, dict):
        scope[_MEMO] = found
    return found


#: The key a request keeps the already-resolved identity under. In the
#: ASGI ``scope`` and not on ``request.state``: the two layers that read
#: it each build their own ``Request``, but share the scope — it is the
#: only place linking them.
_MEMO = "_bz_identity"


def app_of(request: Any) -> Any:
    """The :class:`Bretzel` instance reachable from a raw request.

    ``request.app`` returns the FastAPI; the instance is set on its
    ``state`` by the constructor. Three sites wrote this same climb as
    chained ``getattr`` — here, and twice in ``oauth.py`` — so three
    places to find the day it is set somewhere else.

    Tolerant through ``getattr``: the unit tests' low-level stubs have
    neither ``app`` nor ``state``, and that is the module's convention
    (cf. :func:`request_scheme`).
    """
    return getattr(getattr(getattr(request, "app", None), "state", None), "bretzel", None)


def _from_signed_cookie(request: Any, bretzel: Any) -> str | None:
    """The default source: the ``Bretzel_auth`` cookie ``login`` sets.

    It is not declared by the app and cannot be removed — the rest of the
    framework depends on it (``UserState``, session rotation, writing
    ``request.state.user``). The ``@auth.source`` sources are added behind
    it, they do not replace it.
    """
    key = getattr(getattr(bretzel, "config", None), "_auth_key", None)
    if not key:
        return None
    state = getattr(request, "state", None)
    jar = getattr(state, "cookies", None)
    if not isinstance(jar, dict):
        # Before ``SessionMiddleware``, or outside the Bretzel stack: we
        # read the header back ourselves rather than assume.
        jar = parse_cookies_from_scope(getattr(request, "scope", {}) or {})
    cookie = jar.get(COOKIE_AUTH, "")
    subject = verify_auth_cookie(cookie, key) if cookie else None
    if not subject:
        return None
    user = _user_bound_to(subject, _request_session(request, bretzel, jar))
    if user and getattr(bretzel, "_logouts_to_say", False):
        _say_logouts_are_volatile(bretzel)
    return user


def _say_logouts_are_volatile(bretzel: Any) -> None:
    """Say once that the logouts protecting this sign-in are kept in
    memory: the signed cookies outlive the process, a revocation in memory
    does not. Armed at startup, in production, without a ``state_url``
    (``lifecycle``).

    Said at the first signed-in request, not at startup: startup cannot
    tell whether the app signs anybody in — ``auth.login`` is called by the
    app's own code, by a door, or by another app sharing the key and the
    cookie — and an app that signs nobody in has no logout to keep. A
    ``@auth.source`` identity stays silent too: it is never revoked here.
    """
    bretzel._logouts_to_say = False
    _log.warning(
        "Logouts are recorded in memory (no `state_url`): a restart forgets "
        "them, and a session cookie copied before a logout opens the account "
        "again until it expires. A `state_url` (SQLite file, Redis) keeps "
        "them across restarts — and, shared, across the apps that read one "
        "sign-in."
    )


def _user_bound_to(subject: str | None, session_id: str | None) -> str | None:
    """The user an auth cookie's subject names — if it was signed for
    ``session_id``. Read by the request and by :func:`identity_of_cookies`."""
    if not subject or _BOUND not in subject:
        return None  # absent, forged, or signed before the binding
    bound_session, user = subject.split(_BOUND, 1)
    return user if bound_session == session_id else None


#: Between the session and the user in an auth cookie's subject. A
#: session id is hex: it never holds one.
_BOUND = "|"

#: The scope key under which ``login`` / ``logout`` leave the session
#: they revoke, for ``SessionMiddleware`` to record before the response
#: leaves (``auth.py`` cannot await the store).
REVOKED_SESSIONS = "bretzel.revoked_sessions"


def _revoke_session(ctx: Any) -> None:
    """Hand the session being left to ``SessionMiddleware``, which records
    it revoked: the request it carried opens nothing any more."""
    scope = getattr(getattr(ctx, "request", None), "scope", None)
    if isinstance(scope, dict) and getattr(ctx, "session_id", None):
        scope.setdefault(REVOKED_SESSIONS, []).append(ctx.session_id)


def _request_session(request: Any, bretzel: Any, jar: dict) -> str | None:
    """The session this request works in: what ``SessionMiddleware``
    settled (a revoked one already replaced), else — in an app middleware,
    which runs before it — the signed cookie read here."""
    settled = getattr(getattr(request, "state", None), "session_id", None)
    if settled:
        return settled
    key = getattr(getattr(bretzel, "config", None), "_session_key", b"") or b""
    return session_of_cookie(jar.get(COOKIE_SESSION), key)


# ───────────────────────────────────────────────────────────────────────────
# Internals — config + request-state shim
# ───────────────────────────────────────────────────────────────────────────


def _derived_key(ctx: object, name: str) -> bytes:
    """Pull a derived key (``_auth_key``, ``_session_key``) from
    ``ctx.app.config``.

    Fails loudly when no config / no key is reachable. **Asymmetric**
    with :func:`render.context.RenderContext._action_key`, which
    silently falls back to empty bytes (action-id rendering can run
    without an attached app in component unit tests, and a bare id
    that won't verify at dispatch time is harmless there). Here in
    auth, signing with an empty key would produce attacker-forgeable
    cookies — ``hmac.new(b"", payload).hexdigest()`` is computable by
    anyone — so we refuse to sign rather than write a cookie nobody
    should trust.
    """
    config = getattr(getattr(ctx, "app", None), "config", None)
    if config is None:
        raise RuntimeError(
            "auth.login/session_key needs ctx.app.config — none reachable. "
            "Build a stub via BretzelConfig(secret_key=...) and attach it "
            "to the test app."
        )
    try:
        return getattr(config, name)
    except AttributeError:
        raise RuntimeError(
            f"ctx.app.config has no derived {name}. Always go through "
            "BretzelConfig(secret_key=...) so __post_init__ derives the keys."
        ) from None


def _session_max_age_days(ctx: object) -> int:
    return _max_age_days(getattr(getattr(ctx, "app", None), "config", None))


def _max_age_days(config: object) -> int:
    return int(getattr(config, "session_max_age_days", 30) or 30) if config else 30


def _forget_identity(ctx: object) -> None:
    """Forget the memoised identity — the identity has just changed.

    Without it, a read after ``login()`` in the same request would return
    the previous identity — and the state registry, built with the
    identity the request arrived with, would keep writing the PRE-login
    session (``StateRegistry.rebind``).
    """
    scope = getattr(getattr(ctx, "request", None), "scope", None)
    if isinstance(scope, dict):
        scope.pop(_MEMO, None)
    registry = getattr(ctx, "state_registry", None)
    if registry is not None:
        registry.rebind(session_id=getattr(ctx, "session_id", None),
                        user_id=getattr(ctx, "user_id", None))


def _attach_user(ctx: object, user: AuthUser | None) -> None:
    """Store ``user`` on the underlying request so app code reaching
    ``request.state.user`` (FastAPI idiom) sees the change without
    going through the framework's ``auth.user_id()`` API."""
    request = getattr(ctx, "request", None)
    if request is not None and hasattr(request, "state"):
        # Tests may use bare ``object()`` as the request stand-in — we
        # don't fail just because state isn't writable.
        with contextlib.suppress(Exception):
            request.state.user = user
