"""Resolved app configuration — populated once at :class:`Bretzel` init.

Frozen dataclass so app code can't mutate the resolved view at runtime.
Validation happens in :py:meth:`__post_init__` ; clear errors at boot
beat opaque crashes mid-request.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from bretzel.core.base_path import normalize as normalize_base_path
from bretzel.render import LanguageTables
from bretzel.render.translations import TranslationTables, split_translations
from bretzel.server.crypto import (
    PURPOSE_ACTION,
    PURPOSE_AUTH,
    PURPOSE_CSRF,
    PURPOSE_SESSION,
    PURPOSE_ZONE,
    derive_key,
)
from bretzel.state.persistence.redis import SCHEMES as REDIS_SCHEMES
from bretzel.state.persistence.sqlite import SCHEME as SQLITE_SCHEME

#: The schemes a ``state_url`` may carry, each read from its backend.
#: SQLite keeps the states in one file; a Redis URL also carries the SSE
#: relay and the ``@idempotent`` store (``server/lifecycle.py``), which
#: is what several workers need. Closed: anything else is refused at
#: construction.
STATE_URL_SCHEMES = frozenset({SQLITE_SCHEME}) | REDIS_SCHEMES


def redis_state_url(state_url: str | None) -> str | None:
    """``state_url`` when it names a Redis server, ``None`` otherwise."""
    if state_url and urlparse(state_url).scheme in REDIS_SCHEMES:
        return state_url
    return None


#: The subset of BCP-47 an app declares in practice: a language,
#: possibly a script, possibly a region — ``fr``, ``zh-Hant``,
#: ``pt-BR``, ``zh-Hant-TW``. The extensions (``-u-ca-buddhist``) and the
#: private tags are outside what ``<html lang>`` asks for, and accepting
#: them would amount to validating nothing.
_BCP47 = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z]{4})?(-([A-Za-z]{2}|\d{3}))?")


class ConfigError(ValueError):
    """Raised at :class:`BretzelConfig` construction when a required
    setting is missing or malformed."""


#: Where an app that names no key keeps the one generated for it — in the
#: project cache, ignored by git like the rest of ``.bretzel/``.
SECRET_FILE = Path(".bretzel") / "secret_key"


def project_secret() -> str:
    """The project's own key, ``./.bretzel/secret_key``, created on the
    first start.

    A key generated at every start would sign everyone out at each
    restart; one written in the code is public. The file is neither: it
    stays on the machine, readable by its owner only, and every process
    started from the same directory reads the same key. Several machines
    behind one address each generate their own — there, set
    ``BRETZEL_SECRET_KEY``, as the notice printed on creation says.

    Written whole to a file of its own, then published by ``os.link``,
    which refuses an existing name: two workers starting together cannot
    each keep a different key — the second reads the first one's, never
    a half-written file.
    """
    path = Path.cwd() / SECRET_FILE
    key = secrets.token_hex(32)
    draft = path.with_name(f"{path.name}.{os.getpid()}")
    try:
        if path.exists():
            return path.read_text(encoding="ascii").strip()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(key)
        try:
            os.link(draft, path)
        except FileExistsError:
            return path.read_text(encoding="ascii").strip()
        finally:
            draft.unlink(missing_ok=True)
    except OSError as exc:
        raise ConfigError(
            f"secret_key is required — no BRETZEL_SECRET_KEY, and {path} "
            f"cannot be created ({exc}). Pass Bretzel(secret_key=...) or set "
            "the BRETZEL_SECRET_KEY environment variable."
        ) from exc
    print(
        f"[bretzel] no secret key given: generated one in {SECRET_FILE.as_posix()} "
        "(kept across restarts, never commit it). Several machines serving "
        "the same app need one key: set BRETZEL_SECRET_KEY on each.",
        file=sys.stderr,
    )
    return key


#: Words a placeholder key is written with — the ones the examples use.
_PLACEHOLDERS = ("change-me", "changeme", "change_me")


def weak_secret(key: str) -> str:
    """Why ``key`` is weak for production, or ``""``: a placeholder, under
    32 characters, or fewer than 10 distinct characters (``"x" * 32``).
    A generated key (``secrets.token_hex(32)``) passes all three."""
    if any(word in key.lower() for word in _PLACEHOLDERS):
        return "a placeholder"
    if len(key) < 32:
        return f"{len(key)} characters, under 32"
    if len(set(key)) < 10:
        return f"{len(set(key))} distinct characters"
    return ""


@dataclass(frozen=True, slots=True)
class BretzelConfig:
    """The resolved, validated configuration of a :class:`Bretzel` app.

    Construction goes through :py:meth:`from_kwargs` so we can apply
    env-var fallbacks consistently. Direct ``BretzelConfig(...)`` use
    is supported in tests but skips the env lookup.
    """

    # ── Identification ────────────────────────────────────────────────
    title: str = "Bretzel App"
    # ``description`` flows into the document head as the global
    # ``<meta name="description">`` fallback when a page doesn't set
    # its own via ``@page(description=...)``.
    description: str | None = None

    # ── Security primitives ───────────────────────────────────────────
    secret_key: str = ""  # mandatory — validated below
    # CSRF protection is always-on. The ``/_bretzel/action/*`` route is
    # protected by per-call HMAC on ``action_id + bound_args`` ; every
    # other non-safe method (POST/PUT/PATCH/DELETE) goes through the
    # :class:`CSRFMiddleware`, which verifies a session-bound token in
    # the ``X-Bretzel-CSRF`` header (echoed from the page envelope) and
    # checks the request ``Origin`` against ``trusted_hosts`` (or the
    # request ``Host`` when none configured).
    #
    # Each surface uses its OWN derived key
    # (:func:`bretzel.server.crypto.derive_key`) — compromising the
    # action signing key doesn't compromise the auth cookie or vice
    # versa. The derivation happens once at config construction ; the
    # keys below are addressed by name from the relevant call sites.
    _action_key: bytes = field(init=False, repr=False, compare=False, default=b"")
    _auth_key: bytes = field(init=False, repr=False, compare=False, default=b"")
    _csrf_key: bytes = field(init=False, repr=False, compare=False, default=b"")
    _session_key: bytes = field(init=False, repr=False, compare=False, default=b"")
    _zone_key: bytes = field(init=False, repr=False, compare=False, default=b"")

    # ── Persistence + scaling ─────────────────────────────────────────
    # Where the server states live. ``None``: in memory, until the process
    # restarts. ``sqlite:///path.db``: in that file, across restarts.
    # ``redis://…``: in Redis, with the SSE relay and ``@idempotent`` —
    # the only form that serves several workers.
    state_url: str | None = None
    workers: int = 1

    # ── Sessions / auth ───────────────────────────────────────────────
    # Bretzel auth is intentionally MINIMAL : just the 4 helpers
    # (``login`` / ``logout`` / ``user_id`` / ``is_authenticated``) + the
    # signed cookie. Login pages, password verification, post-auth
    # redirects — all of that is the user app's responsibility, not the
    # framework's.
    session_max_age_days: int = 30

    # ── Static / build ────────────────────────────────────────────────
    # When set, the folder is mounted at ``/static`` (the
    # ``ROUTE_STATIC_DIR`` constant) by ``_mount_static_dir`` at startup —
    # useful for user assets (favicon, logos, files to download). A path
    # that does not point at an existing folder RAISES at startup.
    static_dir: str | None = None

    # ── Icon ──────────────────────────────────────────────────────────
    # Three values, and the third is not cosmetic:
    #
    #   ``None``   (default) the Bretzel mark, served from
    #              ``bretzel/static/`` by ``ROUTE_FAVICON``;
    #   ``"/…"``   the app's icon, at the URL it gives — it is up to the
    #              app to serve it (``static_dir=`` does that);
    #   ``False``  none. The head still emits an empty ``<link>``
    #              (``href="data:,"``): with NO ``<link rel=icon>`` at
    #              all the browser goes looking for ``/favicon.ico`` by
    #              itself, so removing our mark would cost a 404 per
    #              page.
    #
    # The third case exists because someone shipping a real product must
    # be able to remove our mark BEFORE having their own.
    favicon: str | bool | None = None

    # ── Security middleware shortcuts ─────────────────────────────────
    cors_origins: tuple[str, ...] = ()
    # The names the app answers (``Host``), as Django's ``ALLOWED_HOSTS``.
    # Empty in DEV = the local names only (``middleware/host.py``,
    # ``DEV_HOSTS``) : a dev server on a laptop that answers any name can
    # be read by a page from another site (DNS rebinding).
    # Empty in PROD = every name, the proxy in front decides — declaring
    # the domain is still the better default.
    trusted_hosts: tuple[str, ...] = ()
    # Anti-replay window (HMAC v2, opt-in) : reject a signed action whose
    # render timestamp is older than this many seconds. ``None`` = valid
    # forever (pre-v2). A stale action 403s → the client reloads the page.
    action_max_age: int | None = None

    # The three headers that depend on nothing (``nosniff``,
    # ``Referrer-Policy``, ``X-Frame-Options``). On by default because
    # they cannot break any app; the setting exists for the app that sets
    # them itself upstream, behind its proxy.
    security_headers: bool = True

    # The CSP, on TWO deliberately separate axes — the mode here, the
    # sources in ``csp_sources`` below. Mixing them (a dict meaning
    # "enable AND extend") would make two ways of writing the same thing.
    #
    # ``False`` by default, and that is the split: Bretzel cannot guess
    # the app's fonts, CDNs and iframes, so the app decides.
    # ``"report-only"`` is the first rung — the browser evaluates the
    # policy and reports what would have been dropped WITHOUT blocking
    # anything. You watch what comes back, you complete ``csp_sources``,
    # then you move to ``True``. That mode exists precisely so as not to
    # discover in production that an origin was missing.
    csp: bool | Literal["report-only"] = False

    # What the APP adds — Bretzel already computes what it owes itself
    # (its inline script fingerprints, ``'unsafe-eval'``, the icon API
    # hosts, its assets' origins depending on whether fetching has
    # happened or not).
    #
    #     Bretzel(csp=True, csp_sources={
    #         "font-src": ["https://fonts.gstatic.com"],
    #         "frame-src": ["https://www.youtube.com"],
    #     })
    #
    # One can widen, never narrow: narrowing would happen silently and
    # would break the framework for whoever wrote it.
    csp_sources: Mapping[str, Sequence[str]] = field(
        default_factory=dict, compare=False
    )

    # ``/openapi.json`` + ``/docs`` over the app's JSON API ; off by
    # default. Cf. ``bretzel.server.routing.api_docs``.
    api_docs: bool = False

    # ── Language ──────────────────────────────────────────────────────
    # The document's language, in BCP-47 (``"fr"``, ``"fr-CA"``,
    # ``"pt-BR"``). It does TWO things, and not one more:
    #
    #   1. ``<html lang="…">``, which is the standard attribute — a
    #      screen reader picks its voice from it, and the browser its
    #      hyphenation.
    #   2. It travels as far as the components, which give it to ``Intl``
    #      (browser) or to their formatter (server) for everything that
    #      is DERIVED: month and day names, time axes, number
    #      separators, currency.
    #
    # And the sentences the framework wrote itself — "Clear filters", "No
    # results" — in the languages it ships (``render/languages``),
    # counted with the language's plural rule; a
    # language it does not ship is English. The app replaces one, and
    # says its own, through :attr:`translations`.
    lang: str = "en"
    # Every word on screen, by language. The app's own sentences, keyed by
    # the sentence as written in the code (read by :func:`bretzel.t`), and
    # Bretzel's, keyed by their name in
    # :data:`bretzel.render.texts.DEFAULT_TEXTS`. A value is the
    # translation, or its forms for a counted sentence (``{"one": …,
    # "other": …}``). Checked at startup: an undeclared language, a hole
    # renamed, a framework name that does not exist, raise.
    translations: Mapping[str, Any] = field(default_factory=dict, compare=False)
    # The languages the app can render. EMPTY = monolingual, and that is
    # the default: nothing changes for an app that declares nothing.
    #
    # Non-empty, the language is resolved PER REQUEST — the ``bz_lang``
    # cookie, then ``Accept-Language``, then ``lang``. That is Django's
    # order, Rails's and next-intl's, and it is not arbitrary: the header
    # is a first-visit default, never an authority, otherwise a language
    # selector becomes unwritable and two people opening the same URL see
    # two pages.
    #
    # ``lang`` must appear in it: it is the fallback, and a fallback
    # outside the list would return a language the app says it cannot
    # render.
    languages: tuple[str, ...] = ()
    #: DERIVED (``__post_init__``): the per-language word tables. Not a
    #: setting — it is not passed to ``Bretzel(...)``.
    text_tables: Any = field(init=False, repr=False, compare=False, default=None)
    #: DERIVED (``__post_init__``): the app's tables, checked, queried by
    #: language. Not a setting either.
    translation_tables: Any = field(init=False, repr=False, compare=False, default=None)

    # ── Responsive nav ────────────────────────────────────────────────
    # Single viewport threshold (CSS px) below which ``Screen().is_mobile``
    # is true. Read only by the pre-paint boot script (interpolated
    # server-side into the FOUC-style inline script — never hardcoded in
    # runtime.js). There is no live resize listener (the device
    # doesn't change mid-session). 768 = Tailwind's ``md``. Cf.
    # screen-responsive-nav.md.
    mobile_breakpoint: int = 768

    # The path the app lives under, when it is not at the root of its site
    # (``"/radar"``). Written once: pages and links stay written from the
    # app's own root (``core/base_path.py``). ``""``: at the root.
    base_path: str = ""

    # NAVIGATION progress bar, on by default. On a page taking 800 ms to
    # come back, you click and nothing moves — so you click again. It is
    # the only loading indicator the framework turns on unasked, and the
    # reason is that it has NO placement decision to make: a strip at the
    # screen edge, one per app, never in the flow. (An in-flight action
    # indicator, by contrast, must say WHERE it shows — hence
    # ``ui.pending()``, explicit.)
    #
    # Turning it off is a legitimate aesthetic choice: an app with its
    # own loading chrome would have two.
    nav_progress: bool = True

    # The OFFLINE indicator (``LiveConnection.offline``), on by default for
    # the same reason: no placement to decide. An app with its own sign
    # turns this one off and binds ``visible=LiveConnection().offline``.
    offline_indicator: bool = True

    # ── PWA ───────────────────────────────────────────────────────────
    #: The installability declaration. ``None`` → no manifest route, no
    #: ``<link>``: an app that asks for nothing does not have to carry the
    #: vocabulary.
    pwa: Any = None

    @property
    def _manifest_url(self) -> str | None:
        """The manifest's URL, or ``None`` — read by the pipeline.

        A PROPERTY and not a field: it derives from ``pwa``, so the two
        cannot diverge. A field could have stayed set after ``pwa`` was
        removed, and the document head would then have linked a manifest
        nobody serves.
        """
        if self.pwa is None:
            return None
        from bretzel.server.pwa import MANIFEST_ROUTE
        return MANIFEST_ROUTE

    # ── Transport ─────────────────────────────────────────────────────
    # ``Secure`` on the cookies. ``None`` = derived from the request's
    # scheme (cf. ``auth.resolve_cookie_secure``) — it is a question of
    # transport, not of environment. Forcing it is only useful behind a
    # proxy terminating TLS without uvicorn running with
    # ``proxy_headers=True``: the app then sees ``http`` and would
    # underestimate.
    secure_cookies: bool | None = None

    # ── Preset ────────────────────────────────────────────────────────
    # ``mode`` ONLY sets the defaults of the settings below, plus governs
    # the assets / cache axis (CSS pipeline, headers, cache-bust) through
    # :attr:`is_dev`. It decides nothing else on its own: a single boolean
    # governing verbosity, error exposure AND cookie security at once
    # would kill the sessions of a production app served without TLS (cf.
    # ``auth.resolve_cookie_secure``).
    mode: Literal["dev", "prod"] = "prod"

    # ── CSS pipeline ──────────────────────────────────────────────────
    # Which path produces the CSS served to the browser. It is the ONLY
    # axis that changes what is RENDERED, hence a named setting rather
    # than an implication of the mode:
    #
    # - ``"build"``  : compiles ``style.css`` at startup, served as a
    #   render-blocking ``<link>``. The CSS is there at the first paint.
    # - ``"browser"``: the ``@tailwindcss/browser`` compiler compiles in
    #   the page. No binary to install, but the CSS arrives AFTER the
    #   first paint — cf. traps.md, any property under ``transition``
    #   then animates from its unstyled value.
    # - ``"auto"``   : ``build`` in production, ``browser`` in dev. Falls
    #   back to ``browser`` with a warning when no binary can be found.
    #
    # ``css="build"`` in dev gives exact parity with production, at the
    # cost of a compilation (~3 s) on every startup.
    css: Literal["auto", "build", "browser"] = "auto"

    # ── Independent axes (default: follows the preset) ─────────────────
    # Exposure — does the detail of exceptions go out in the response,
    # and is FastAPI's traceback page allowed to surface? It is a
    # security decision tied to being public or not.
    expose_errors: bool = False
    # Diagnostics — should the framework be talkative? Feature drift
    # warnings, ``each()`` without a stable key, readable generated IDs.
    # That is the ONLY meaning of "debug": it governs neither the
    # transport, nor the exposure, nor the assets.
    debug: bool = False

    @property
    def is_dev(self) -> bool:
        """Development preset — assets / cache axis only."""
        return self.mode == "dev"

    @property
    def css_pipeline(self) -> Literal["build", "browser"]:
        """The effective CSS pipeline, with ``"auto"`` resolved.

        ``auto`` keeps the historical trade-off: production compiles (the
        CSS must be there at the first paint), dev leaves the browser
        compiler so as not to require a binary nor pay ~3 s on every
        restart. The difference is now NAMED: ``css="build"`` in dev
        gives exact parity with production.
        """
        if self.css != "auto":
            return self.css
        return "browser" if self.is_dev else "build"

    # ── Validation ────────────────────────────────────────────────────

    def __post_init__(self) -> None:
        if not self.secret_key:
            raise ConfigError(
                "secret_key is required — pass it to Bretzel(secret_key=...) "
                "or set the BRETZEL_SECRET_KEY environment variable."
            )
        if len(self.secret_key) < 16:
            raise ConfigError(
                "secret_key must be at least 16 characters long. "
                "Use ``secrets.token_hex(32)`` to generate a strong one."
            )
        if not self.is_dev and weak_secret(self.secret_key):
            logging.getLogger("bretzel.server.config").warning(
                "secret_key looks weak for production (%s): it signs the "
                "sessions, the actions and the form tokens — whoever guesses "
                "it forges them. Generate one with "
                "``python -c \"import secrets; print(secrets.token_hex(32))\"`` "
                "and pass it through BRETZEL_SECRET_KEY.",
                weak_secret(self.secret_key),
            )
        if self.workers < 1:
            raise ConfigError(
                f"workers must be >= 1, got {self.workers}."
            )
        if self.state_url is not None:
            scheme = urlparse(self.state_url).scheme
            if scheme not in STATE_URL_SCHEMES:
                raise ConfigError(
                    f"state_url {self.state_url!r}: unknown scheme {scheme!r}. "
                    "Write 'sqlite:///state.db' to keep the states in a file "
                    "across restarts, or a 'redis://' / 'rediss://' / "
                    "'unix://' URL to share them between workers."
                )
        if self.workers > 1 and redis_state_url(self.state_url) is None:
            raise ConfigError(
                "Several workers need a shared store: state_url must be a "
                "redis:// URL (pip install 'bretzel[redis]') — the states, "
                "the SSE relay and @idempotent are kept in each process "
                "otherwise. With one worker, leave state_url unset (memory) "
                "or use 'sqlite:///state.db' to survive restarts."
            )
        if self.session_max_age_days < 1:
            raise ConfigError(
                f"session_max_age_days must be >= 1, got {self.session_max_age_days}."
            )
        # BCP-47, the form both ``<html lang>`` and ``Intl`` expect. We
        # validate the SHAPE, not existence: refusing "fr-CA" because it
        # is not in a list would make the framework lie about what it
        # knows. A malformed tag, on the other hand, shows nowhere —
        # ``Intl`` raises in the browser, so silently server-side, and
        # the HTML attribute is simply ignored.
        if not _BCP47.fullmatch(self.lang):
            raise ConfigError(
                f"lang must be a BCP-47 tag (e.g. 'fr', 'fr-CA', "
                f"'pt-BR'), got {self.lang!r}."
            )
        # Resolved once at startup: merging and validating the keys has
        # no reason to replay on every request, and an unknown key must
        # raise AT BOOT — not on the page that displays it.
        for code in self.languages:
            if not _BCP47.fullmatch(code):
                raise ConfigError(
                    f"languages contains {code!r}, which is not a BCP-47 "
                    f"tag (e.g. 'fr', 'fr-CA')."
                )
        if self.languages and self.lang not in self.languages:
            raise ConfigError(
                f"lang={self.lang!r} is not in languages="
                f"{list(self.languages)}. It is the negotiation's "
                f"fallback: outside the list, it would render a language "
                f"the app declares it cannot render."
            )
        # ``languages`` NORMALISED: a monolingual app declares
        # ``(lang,)``, not ``()``. Two representations of the same state
        # forced three modules to test for emptiness separately, and "one
        # language" is already the degenerate case of the general one.
        object.__setattr__(
            self, "languages", tuple(dict.fromkeys([self.lang, *self.languages]))
        )
        # ``translations`` stays WHAT THE USER WROTE — a setting. The
        # resolved tables are separate objects, which are QUERIED: a
        # language without a table falls back on the default there instead
        # of raising a ``KeyError`` on every request. Bretzel's sentences
        # and the app's are split here, once.
        framework, own = split_translations(self.translations)
        object.__setattr__(
            self,
            "text_tables",
            LanguageTables(framework, languages=self.languages, default=self.lang),
        )
        object.__setattr__(
            self,
            "translation_tables",
            TranslationTables(own, languages=self.languages, default=self.lang),
        )
        try:
            object.__setattr__(self, "base_path", normalize_base_path(self.base_path))
        except ValueError as err:
            raise ConfigError(str(err)) from err
        if self.mobile_breakpoint < 1:
            raise ConfigError(
                f"mobile_breakpoint must be >= 1 (CSS px), got {self.mobile_breakpoint}."
            )
        # ``csp=True`` / ``False`` / ``"report-only"``, and nothing
        # else. A typo (``csp="report"``) would otherwise be treated as
        # truthy by the middleware and would set a BLOCKING header where
        # the developer believed they were only observing.
        if self.csp not in (True, False, "report-only"):
            raise ConfigError(
                f"csp must be True, False or 'report-only' — got "
                f"{self.csp!r}. 'report-only' makes the browser evaluate "
                f"the policy WITHOUT blocking anything: that is where one "
                f"starts."
            )
        if self.csp_sources and self.csp is False:
            raise ConfigError(
                "csp_sources is supplied but csp=False: the sources "
                "would be set nowhere. Add csp='report-only' "
                "(observation) or csp=True (blocking)."
            )
        # The keys are validated here rather than on the first render:
        # a misspelled directive does NOTHING in a browser, the resource
        # is simply blocked with no message.
        if self.csp_sources:
            from bretzel.server.security import CSP_DIRECTIVES

            for name in self.csp_sources:
                if name not in CSP_DIRECTIVES:
                    raise ConfigError(
                        f"csp_sources: unknown directive {name!r}. "
                        f"The accepted directives are: "
                        f"{', '.join(sorted(CSP_DIRECTIVES))}."
                    )
        if "*" in self.cors_origins:
            # The framework wires CORS with ``allow_credentials=True``
            # (cf. lifecycle.py), so a wildcard origin makes Starlette
            # reflect ANY Origin back with credentials — any site could
            # then send a signed action request with the user's cookies.
            # That is a CSRF hole on the whole action surface. Force the
            # app to list explicit origins.
            raise ConfigError(
                "cors_origins=['*'] is unsafe: CORS is wired with "
                "allow_credentials=True, so a wildcard origin lets any "
                "site send credentialed requests (including signed "
                "actions) — a CSRF hole. List explicit origins instead, "
                "e.g. cors_origins=['https://app.example.com']."
            )

        # Derive per-purpose keys once the master secret has been
        # validated. ``object.__setattr__`` because the dataclass is
        # frozen — these are computed fields, not user-supplied.
        object.__setattr__(self, "_action_key", derive_key(self.secret_key, PURPOSE_ACTION))
        object.__setattr__(self, "_auth_key", derive_key(self.secret_key, PURPOSE_AUTH))
        object.__setattr__(self, "_csrf_key", derive_key(self.secret_key, PURPOSE_CSRF))
        object.__setattr__(self, "_session_key", derive_key(self.secret_key, PURPOSE_SESSION))
        object.__setattr__(self, "_zone_key", derive_key(self.secret_key, PURPOSE_ZONE))

    # ── Helpers ───────────────────────────────────────────────────────

    @classmethod
    def from_kwargs(cls, **kwargs: Any) -> BretzelConfig:
        """Resolve config from kwargs + env-var fallbacks.

        ``secret_key`` falls through to ``$BRETZEL_SECRET_KEY`` if not
        passed explicitly, then to the project's own key,
        ``./.bretzel/secret_key``, generated on the first start
        (:func:`project_secret`); ``mode`` falls through to
        ``$BRETZEL_MODE`` ("dev" / anything else, unset → prod).

        This is where the preset becomes concrete values: ``debug`` and
        ``expose_errors`` when not supplied (or ``None``) take the mode's
        value. Each stays independently overridable — that is the whole
        point: ``mode="prod", debug=True`` gives a talkative production
        without exposing errors, and ``mode="dev", expose_errors=False``
        allows testing the real error pages locally.
        """
        if not kwargs.get("secret_key"):
            kwargs["secret_key"] = os.environ.get("BRETZEL_SECRET_KEY", "") or project_secret()
        if kwargs.get("mode") is None:
            kwargs["mode"] = (
                "dev"
                if os.environ.get("BRETZEL_MODE", "prod").strip().lower() == "dev"
                else "prod"
            )
        is_dev = kwargs["mode"] == "dev"
        for axis in ("debug", "expose_errors"):
            if kwargs.get(axis) is None:
                kwargs[axis] = is_dev
        if kwargs.get("css") is None:
            kwargs["css"] = "auto"
        # Coerce iterables to tuples so the frozen dataclass works.
        if "cors_origins" in kwargs and kwargs["cors_origins"] is not None:
            kwargs["cors_origins"] = tuple(kwargs["cors_origins"])
        if "trusted_hosts" in kwargs and kwargs["trusted_hosts"] is not None:
            kwargs["trusted_hosts"] = tuple(kwargs["trusted_hosts"])
        if is_dev and not kwargs.get("trusted_hosts"):
            from bretzel.server.middleware.host import DEV_HOSTS

            kwargs["trusted_hosts"] = DEV_HOSTS
        return cls(**kwargs)
