"""Wire-format constants — the **only** place these strings are defined.

Every other module that needs a ``bz-*`` attribute name, an HTTP header
name, or a framework route imports it from here. The strict rule: no other Bretzel module
hardcodes these strings.

Bumping any constant here is a wire-format change and must be paired
with a bump in :data:`PROTOCOL_VERSION`.

Client state travels as namespaced form-data in the request body. Actions
use native ``hx-post`` attributes; client-only events use ``BZ_ON_PREFIX``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Final

# ───────────────────────────────────────────────────────────────────────────
# Protocol version (semver — major bump = incompatible wire change)
# ───────────────────────────────────────────────────────────────────────────

PROTOCOL_VERSION: Final[str] = "v1.0"


# ───────────────────────────────────────────────────────────────────────────
# bz-* attributes consumed by the runtime
# ───────────────────────────────────────────────────────────────────────────

# Metadata stamps (read by the runtime, not directives). ``bz-id`` is
# load-bearing in V3 : it keys the ``bz-data`` scope store, so scope
# state survives idiomorph swaps.
BZ_ID_ATTR: Final[str] = "bz-id"
BZ_STATE_ATTR: Final[str] = "bz-state"

# Directive prefixes — the 13 directives the runtime evaluates.
BZ_ON_PREFIX: Final[str] = "bz-on:"          # event handler (client-only)
BZ_MODEL_PREFIX: Final[str] = "bz-model"     # two-way binding on form inputs
BZ_ATTR_PREFIX: Final[str] = "bz-attr:"      # generic one-way attribute bind
BZ_CLASS_PREFIX: Final[str] = "bz-class"     # class object/array bind
BZ_TEXT_PREFIX: Final[str] = "bz-text"       # textContent (display-only)
BZ_SHOW_PREFIX: Final[str] = "bz-show"       # display:none toggle (stays mounted)
BZ_IF_PREFIX: Final[str] = "bz-if"           # mount/unmount conditional
BZ_FOR_PREFIX: Final[str] = "bz-for"         # keyed client-side iteration
BZ_DATA_PREFIX: Final[str] = "bz-data"       # component-local scope declaration
BZ_INIT_PREFIX: Final[str] = "bz-init"       # one-shot on-mount hook
BZ_EFFECT_PREFIX: Final[str] = "bz-effect"   # continuous reactive effect
BZ_REF_PREFIX: Final[str] = "bz-ref"         # named DOM reference
BZ_TELEPORT_PREFIX: Final[str] = "bz-teleport"  # render at another DOM location

# HMAC action stamps (read by the bridge, forwarded as headers).
DATA_BZ_SIG: Final[str] = "data-bz-sig"
DATA_BZ_TS: Final[str] = "data-bz-ts"      # render timestamp, signed into the HMAC (v2)
# On the action that sends a control's own value to its server state
# (``components/base/sent_value.py``): the bridge holds it when the
# element is in a form, whose submit carries the value.
DATA_BZ_OWN_VALUE: Final[str] = "data-bz-own-value"
# Busy state: the runtime sets ``BUSY_CLASS`` on a trigger whose request
# is still unanswered after a short delay — a class, like the drag
# preview's, since no component renders it. ``DATA_BZ_BUSY="off"``,
# rendered by ``loading=False``, turns it off for the element and
# everything inside it.
BUSY_CLASS: Final[str] = "bz-busy"
# A navigation entry's own path, read by ``$bz._navActive`` to light the
# most specific entry of a menu (``components/navigation/_wiring.py``).
DATA_NAV_HREF: Final[str] = "data-bz-nav"
#: On ``<html>``, for an app under a ``base_path``: the runtime reads it once.
DATA_BZ_BASE: Final[str] = "data-bz-base"
DATA_BZ_BUSY: Final[str] = "data-bz-busy"
# Scrolling: the runtime sets it on an element WHILE it scrolls, and
# removes it a moment after the last ``scroll`` event (``helpers.js``).
# The theme's scrollbar CSS reads it to show a bar that is hidden at
# rest (``ScrollbarConfig(show="hover")``): CSS alone sees the pointer
# over a region, not a finger or a key scrolling it.
DATA_BZ_SCROLLING: Final[str] = "data-bz-scrolling"
# Replace-not-morph: an element carrying it is REPLACED whole when a swap
# reaches it (``bridge.js`` hooks idiomorph's ``beforeNodeMorphed``),
# instead of having its children paired one by one. Set by the components
# whose content is a large server-built blob with no ids — ``ui.code``'s
# Pygments spans, ``ui.markdown``'s HTML — where idiomorph's pairing is
# quadratic, so a large blob can take seconds to morph. Nothing inside
# such a blob holds client state to keep.
DATA_BZ_REPLACE: Final[str] = "data-bz-replace"
# Left-alone-by-morph: an element carrying it keeps its attributes AND its
# children whatever a swap brings (``bridge.js``, the same hook). Set on
# the node a third-party library writes — ``ui.editor``'s surface, where
# ProseMirror owns the DOM, the selection and the undo history. A morph
# that paired its children with the server's first paint would erase the
# text being typed. What the server says of such a component travels by
# its scope and its root, which morph as usual.
DATA_BZ_CLIENT_DOM: Final[str] = "data-bz-client-dom"
# An element whose CHILDREN the browser owns and whose attributes the
# server keeps: a morph syncs the attributes the server rendered (the ones
# it changed, the ones it dropped) and never descends. What a script added
# to the element itself stays. An ``AnyWidget``'s element: its module draws
# inside, the server sends the traits on the element.
DATA_BZ_OWN_CHILDREN: Final[str] = "data-bz-own-children"
# Autofocus: the element (the one carrying the component's id) whose
# focus target takes the focus when it enters the page. Its value is the
# JSON list of the component's ``FOCUS_TARGET`` selectors, read by
# ``$bz.helpers.focusTarget`` (``helpers.js``). Not the native
# ``autofocus``: the browser honours it at page load only, and htmx
# re-applies it on its own swaps without any of our rules.
DATA_BZ_AUTOFOCUS: Final[str] = "data-bz-autofocus"
# ``on_visible=``: the element the runtime watches (``visible.js``), which
# fires the ``visible`` event on it each time it comes on screen. Present
# or absent, its value unread.
DATA_BZ_VISIBLE: Final[str] = "data-bz-visible"

# ``bz-data`` scope marker read by the runtime scope engine
# (``_src/scope.js``), not a directive. ``_serverSync`` lists the scope
# keys a ``@refreshable`` morph must re-adopt from the freshly-rendered
# ``bz-data`` (server wins), vs the client-owned keys ``absorb`` preserves.
# Emitted by value-holding controls via
# ``base/scope_wiring.server_sync_marker`` ; mirrored verbatim in the
# JS scope reader (guarded by ``tests/consistency/test_python_js_mirror.py``).
SERVERSYNC_KEY: Final[str] = "_serverSync"


# ───────────────────────────────────────────────────────────────────────────
# HTTP headers carrying runtime / transport state
# ───────────────────────────────────────────────────────────────────────────

HEADER_PROTOCOL: Final[str] = "X-Bretzel-Protocol"  # client → server
HEADER_BZ_SIG: Final[str] = "X-Bz-Sig"              # HMAC sig (V3 wire)
HEADER_BZ_TS: Final[str] = "X-Bz-Ts"                # render timestamp signed into the HMAC (v2)
HEADER_PAGE_ID: Final[str] = "X-Bretzel-Page-ID"    # page identity
HEADER_CSRF: Final[str] = "X-Bretzel-CSRF"          # CSRF token

#: The TAB identity, drawn once per page load.
#:
#: It serves one thing only, and it is a saving: excluding the tab that
#: has just acted from its OWN broadcast. It already received its zones
#: in its action's response; asking for them again through the real-time
#: stream is one round trip per zone, for an identical render. The
#: stream is shared by a browser's tabs, so the broadcast carries the id
#: (to the writer's session only) and that tab drops it
#: (``MemoryBroker.publish``).
#:
#: ⚠️ Exclude the tab, not the SESSION. Two tabs of the same person must
#: keep seeing each other: that is the very use case of a shared board
#: opened twice to compare.
HEADER_TAB: Final[str] = "X-Bretzel-Tab"

#: The ``@refreshable`` zones the BROWSER actually has in front of it,
#: in clear text, comma-separated. Sent on action POSTs only. An entry is
#: ``id``, ``id:fingerprint`` (:data:`DATA_ZONE_HASH`) or
#: ``id:fingerprint:reads`` (:data:`DATA_ZONE_READS`).
#:
#: Without it, ``enqueue_readers`` queues EVERY zone that read a changed
#: field, including those living on other pages: the server
#: renders them, serialises them, compresses them, sends them — and the
#: browser throws them away for want of a target.
#:
#: ⚠️ An ABSENT header means "I do not know", not "no zone": the server
#: then filters nothing. That is what makes the setting safe — a cached
#: runtime, a third-party client or a test POSTing by hand falls back on
#: queueing every reader, never on a zone that silently stops refreshing.
HEADER_ZONES: Final[str] = "X-Bretzel-Zones"

#: **Response → client**: the fingerprint of every zone this response
#: has just shipped or patched, as comma-separated ``id:fingerprint``.
#: The runtime sets it on the zone (:data:`DATA_ZONE_HASH`) and sends it
#: back in :data:`HEADER_ZONES` on the next request; the server can then
#: STAY SILENT about a zone whose fresh render is identical, or send only
#: the elements that changed (``render/zone_diff.py``).
#:
#: It is the client that carries the fingerprint of what it displays. The
#: server only caches the element fingerprints of recent zone versions,
#: keyed by that fingerprint: one it does not know ships the zone whole.
#: A stale or absent fingerprint can therefore only cause a re-ship —
#: never a wrongly silenced zone.
HEADER_ZONE_HASHES: Final[str] = "X-Bretzel-Zone-Hashes"

#: ``id:base`` for every zone this response PATCHES rather than ships
#: whole: the fingerprint the server computed the changed elements
#: against. The runtime adopts the zone's new fingerprint only if it still
#: holds that base; otherwise two responses crossed, the zone may be a mix
#: of both, and the runtime forgets its fingerprint so the next exchange
#: ships the zone whole (``render/zone_diff.py``).
HEADER_ZONE_BASES: Final[str] = "X-Bretzel-Zone-Bases"


# ───────────────────────────────────────────────────────────────────────────
# Framework-served routes (mounted under ``/_bretzel`` by the server layer)
# ───────────────────────────────────────────────────────────────────────────

ROUTE_PREFIX: Final[str] = "/_bretzel"
ROUTE_RUNTIME_JS: Final[str] = f"{ROUTE_PREFIX}/runtime.js"
ROUTE_THEME_CSS: Final[str] = f"{ROUTE_PREFIX}/theme.css"
ROUTE_STYLE_CSS: Final[str] = f"{ROUTE_PREFIX}/style.css"
# The third-party scripts brought in-house under ``./.bretzel/third-party/``
# — htmx, idiomorph, iconify. Served from here rather than from three
# CDNs, for a shorter ``DOMContentLoaded``. Cf. ``bretzel/render/third_party.py``.
ROUTE_THIRD_PARTY: Final[str] = f"{ROUTE_PREFIX}/third-party"
# The icon DATA, relayed and cached. The iconify web component fetches
# its glyphs from three third-party hosts (``api.iconify.design`` and two
# fallbacks): with all three cut off it renders no glyph at all.
# Bringing the component in-house does not bring
# its glyphs in-house — that is a second dependency, in the same page,
# and it outlives the other one.
ROUTE_ICONS: Final[str] = f"{ROUTE_PREFIX}/icons"
# The framework's mark, served by default when an app sets no
# ``favicon=``. Two files and not one more: the SVG follows
# ``prefers-color-scheme``, the PNG exists because iOS does not read the
# SVG for its home screen. Cf. ``bretzel/static/``.
ROUTE_FAVICON: Final[str] = f"{ROUTE_PREFIX}/favicon.svg"
ROUTE_TOUCH_ICON: Final[str] = f"{ROUTE_PREFIX}/apple-touch-icon.png"
# The default font, Inter, shipped with the package (``bretzel/static/fonts``)
# and served from here, never from a font CDN.
ROUTE_FONTS: Final[str] = f"{ROUTE_PREFIX}/fonts"
ROUTE_ACTION: Final[str] = f"{ROUTE_PREFIX}/action"
# The browser modules a class ships beside its Python file (an
# ``AnyWidget``'s ``_esm`` and ``_css``, and the files they import
# relatively): ``/_bretzel/module/<module>:<qualname>/<path>``.
ROUTE_MODULE: Final[str] = f"{ROUTE_PREFIX}/module"
#: The class attribute naming the folder that route serves (a ``Path``,
#: set when the class is defined), and the files it serves from there.
MODULE_DIR_ATTR: Final[str] = "__bz_module_dir__"
MODULE_SUFFIXES: Final[frozenset[str]] = frozenset({".js", ".mjs", ".css"})
# The app's JavaScript libraries, from its ``vendor/`` folder:
# ``/_bretzel/lib/<name>@<version>/<path>``, the files its manifest lists
# (``bretzel/render/libraries.py``). Not the framework's own third-party
# scripts, which are ``ROUTE_THIRD_PARTY``'s.
ROUTE_LIBRARY: Final[str] = f"{ROUTE_PREFIX}/lib"


def posted_action(attrs: Mapping[str, Any]) -> str | None:
    """The action id these attributes post (``hx-post``, written by
    ``components.base.events.action_attrs``), or ``None``. Read next to the
    route it names, so every layer reads it the same way."""
    post = attrs.get("hx-post")
    prefix = f"{ROUTE_ACTION}/"
    if isinstance(post, str) and post.startswith(prefix):
        return post[len(prefix):]
    return None


def posted_args(attrs: Mapping[str, Any]) -> str:
    """The ``_args`` blob these attributes post (``hx-vals``, written by
    ``action_attrs``), ``""`` when there is none."""
    vals = attrs.get("hx-vals")
    try:
        return str(json.loads(vals).get("_args", "")) if isinstance(vals, str) else ""
    except (ValueError, AttributeError):
        return ""

ROUTE_SSE: Final[str] = f"{ROUTE_PREFIX}/sse"
# The user assets (``Bretzel(static_dir=…)``) — OUTSIDE the
# ``/_bretzel`` prefix, which is reserved for the framework: that path
# appears in the URLs the app writes itself.
ROUTE_STATIC_DIR: Final[str] = "/static"
#: The web app manifest (``server/pwa.py``). At the root and not under
#: ``/_bretzel``: a manifest's scope is the folder that serves it.
ROUTE_MANIFEST: Final[str] = "/manifest.webmanifest"
# NOT a live channel — a standard HTTP GET hit by the runtime AFTER an
# SSE state-dirty event, to fetch the updated HTML of a subscribing
# zone. The SSE stream is the only long-lived connection.
ROUTE_REFETCH: Final[str] = f"{ROUTE_PREFIX}/refetch"

#: The framework routes an auth guard may leave OPEN.
#:
#: They carry no app data: the runtime, the sheet generated from the
#: theme, the compiled sheet, and the three third-party scripts brought
#: in-house. A login page needs them **before** anyone is signed in —
#: without them it renders unstyled, its form does not POST, and without
#: htmx it no longer even has a bridge.
#:
#: ⚠️ **All the rest of ``/_bretzel`` stays CLOSED**, and that is not
#: intuitive: ``/_bretzel/refetch/…`` re-renders a zone,
#: ``/_bretzel/sse`` pushes renders, ``/_bretzel/action/…`` runs app code
#: and ``/_bretzel/datatable.csv`` exports rows. Opening them means
#: letting a whole app render for an anonymous visitor.
#:
#: **Why this constant exists.** Without it, a guard would have to
#: enumerate those paths by hand AND reason about the others. That is
#: framework knowledge
#: inside app code: the day an internal route is added, every guard
#: breaks or opens **silently**. The classification therefore belongs to
#: whoever mounts the routes.
#:
#: Gated by ``tests/consistency/test_framework_routes_are_classified.py``,
#: which reads the routes ACTUALLY mounted and requires each to be on one
#: side or the other.
PUBLIC_ASSET_ROUTES: Final[frozenset[str]] = frozenset({
    ROUTE_RUNTIME_JS,
    ROUTE_THEME_CSS,
    ROUTE_STYLE_CSS,
    # A path pattern, not a URL: the route is mounted with a parameter.
    # ⚠️ A guard therefore CANNOT compare a received path to this set —
    # it needs :func:`is_public_asset_path`.
    f"{ROUTE_THIRD_PARTY}/{{filename}}",
    # Same reason, same shape: a login page's glyphs are requested
    # before anyone is signed in.
    f"{ROUTE_ICONS}/{{icon_path:path}}",
    # The icon, for the same reason as the sheets: a login page
    # requests it BEFORE anyone is signed in. Closed, it would return
    # the login page (200, HTML) where the browser expects an image —
    # so no icon, and nothing in the logs.
    ROUTE_FAVICON,
    ROUTE_TOUCH_ICON,
    # The font, for the same reason: a sign-in page is set in it too.
    f"{ROUTE_FONTS}/{{filename}}",
    # The manifest, for a reason of its own: the browser fetches it WITHOUT
    # the session cookies (a ``<link rel=manifest>`` has no credentials), so
    # even for a signed-in user a guard would answer the sign-in page and
    # the app would no longer be installable, in silence.
    ROUTE_MANIFEST,
})


def is_public_asset_path(path: str) -> bool:
    """Return whether ``path`` names a public framework asset."""
    for route in PUBLIC_ASSET_ROUTES:
        if "{" not in route:
            if path == route:
                return True
            continue
        prefix = route[: route.index("{")]
        if path.startswith(prefix):
            rest = path[len(prefix):]
            if rest and "/" not in rest:
                return True
    return False


# ───────────────────────────────────────────────────────────────────────────
# Wire-id separator
# ───────────────────────────────────────────────────────────────────────────

# Joins ``<module>`` + ``<qualname>`` into the addressable id that rides on
# ``ROUTE_ACTION`` (action handlers) and the refetch/realtime routes
# (refreshable zones + the states they read). Built by
# ``server.handlers.encode_action_id``,
# ``components.base.events.encode_handler_id`` and
# ``render.decorators.refreshable`` (zones + ``state_qualname``), split back
# by ``server.handlers.resolve_handler`` — the DAG forbids those sites
# sharing one function (``components`` < ``server``), so at least the
# separator has one source. Equivalence of the two encoders is guarded by
# ``tests/consistency/test_wire_id.py``.
WIRE_ID_SEP: Final[str] = "::"


# ───────────────────────────────────────────────────────────────────────────
# Realtime wire format (SSE notification + zone refetch)
# ───────────────────────────────────────────────────────────────────────────

SSE_EVENT_STATE_DIRTY: Final[str] = "state-dirty"

#: Query parameter of the refetch route: the signature that ties a zone's
#: URL to the session it was rendered for. The runtime keeps it untouched.
REFETCH_SIG_PARAM: Final[str] = "sig"
DATA_SUBSCRIBE_STATE: Final[str] = "data-bz-subscribe-state"
DATA_SUBSCRIBE_URL: Final[str] = "data-bz-subscribe-url"

#: The marker a ``@refreshable`` zone sets on its element, carrying its
#: own identifier. It exists so the runtime can enumerate the document's
#: zones without guessing: the identifier comes from ``_stable_id`` and
#: starts with ``refresh_``, but that prefix is a Python convention —
#: reading it in JS would make a mirror that drifts at the first rename.
#: Feeds :data:`HEADER_ZONES`.
DATA_ZONE: Final[str] = "data-bz-zone"

#: The fingerprint of what a zone element carries, set by the server on
#: the zone's root when it renders the zone whole (page, partial
#: navigation, zone shipped whole). The runtime presents it back in
#: :data:`HEADER_ZONES` and replaces it from :data:`HEADER_ZONE_HASHES`
#: when a response only patched the zone. Living on the element, it goes
#: away with it: a zone replaced by a navigation cannot keep the
#: fingerprint of the one it replaced.
DATA_ZONE_HASH: Final[str] = "data-bz-h"

#: What the render of this zone version READ: one short identifier per
#: state field (:func:`~bretzel.render.decorators.refreshable.field_id`),
#: dot-separated. The runtime presents it back in :data:`HEADER_ZONES`
#: (``id:fingerprint:reads``), so the server knows what THIS client's
#: version of the zone follows — exact per client, and the same on every
#: worker, since the identifier comes from the code. Living on the
#: element, it changes with the HTML: a render that reads otherwise is a
#: different version.
DATA_ZONE_READS: Final[str] = "data-bz-r"

#: The proof that the server drew this zone for this person: a signature
#: of the zone's id bound to the user (the session when anonymous). The
#: runtime presents it back with the id in :data:`HEADER_ZONES`
#: (``id~proof:fingerprint:reads``), and the server redraws, after an
#: action or a partial navigation, only the zones proven so. Without it,
#: a client naming a zone — or omitting the header — got a zone of a page
#: it may not open, rendered outside that page's checks.
DATA_ZONE_PROOF: Final[str] = "data-bz-zp"

# Viewport cookie — a client→server wire string, so it lives here (single
# source, per this module's rule). Written pre-paint by the boot script
# (``render/shell.py`` interpolates this name into the JS) and read at render
# by ``render/screen.py``. Value format ``"{mobile},{touch}"`` (``1``/``0``).
SCREEN_COOKIE: Final[str] = "bz_screen"

# The LANGUAGE cookie. It wins over ``Accept-Language`` — the header
# describes the OS configuration, not a reading choice, so without this
# cookie a visitor on an English system who wants to read in French would
# have no way to say so. Set by ``Language.set()``, read by the render
# context middleware. Same role as ``bz_screen`` just above: the browser
# knows, the cookie carries, the server renders from a real value.
LANG_COOKIE: Final[str] = "bz_lang"

# Global the pre-paint sync script defines (``render/shell.py``) and the runtime
# calls by name (``_src/bridge.js``, before a boosted nav). Not a wire string
# in the HTTP sense, but the same problem this module exists for : one name, two
# languages, no compiler to catch a rename. Substituted into the bundle as
# ``__SCREEN_SYNC_FN__`` by ``_build.py`` and mirrored by
# ``tests/consistency/test_python_js_mirror.py``.
# ⚠️ The *reader* is what earns a constant its place here. The sibling
# ``sessionStorage`` key of the reload flag stays local to ``shell.py`` — no JS
# reads it, so promoting it would be cargo-cult.
SCREEN_SYNC_FN: Final[str] = "$bzScreenSync"

#: The framework texts the RUNTIME writes itself — a request that failed
#: (``bridge.js::requestFailed``). They are not a component's, so no prop
#: carries them: the envelope ships them once per page, in the page's
#: language (``render/pipeline.py``), as templates whose ``{holes}`` the
#: browser fills (``$bz._text``). The keys live in
#: ``render/texts.DEFAULT_TEXTS``; ``tests/unit/runtime/test_envelope.py``
#: holds the three spellings together.
RUNTIME_TEXTS: Final[tuple[str, ...]] = (
    "request.failed", "request.unreachable", "request.timeout", "request.refused",
)


# ───────────────────────────────────────────────────────────────────────────
# Envelope tag names (V3 — replaces V2's <script id="bz-envelope"/"bz-delta">)
# ───────────────────────────────────────────────────────────────────────────

ENVELOPE_TAG_NAME: Final[str] = "bz-envelope"  # bootstrap (initial page load)
PATCH_TAG_NAME: Final[str] = "bz-patch"        # delta patches (per response)
AT_TAG_NAME: Final[str] = "bz-at"              # an element patched by position

#: An ``id`` a patch may name: a CSS identifier, which htmx selects with
#: ``"#" + id`` unescaped. An id legal in HTML but not in CSS — ``"137"``,
#: ``"a b"`` — makes it throw and drops the response, so such an element
#: is reached by its position, like one without an id. ONE rule for both
#: sides: the zone diff (``render/zone_diff.py``) and the runtime
#: (``bridge.js``, ``__ADDRESSABLE_ID__``) — two copies counted the
#: children of a list differently and every patch of it missed.
ADDRESSABLE_ID: Final[str] = r"^-?[A-Za-z_\u00a0-\uffff][\w\u00a0-\uffff-]*$"

# Permanent sink element id — actions target it (``hx-target``) so the
# non-OOB response body (where <bz-patch> rides) lands in the DOM
# instead of being discarded by ``hx-swap="none"``. Phase 0 learning ;
# V2 precedent : ``#bz-script-outbox``.
SINK_ELEMENT_ID: Final[str] = "bz-sink"

# The JSON block of the glyphs a full page drew on the server
# (``render/icons.py``), handed to the icon component as it registers.
ICONS_DATA_ID: Final[str] = "bz-icons"

# A full page arrives in two times (``core.tree.LaterNode``): what the page
# hides at load — a closed dialog, a menu's panel — is written after what
# shows. In its place stays an empty ``<template LATER_PLACE_ATTR="n">``;
# the piece itself rides at the end of ``<body>`` in a
# ``<template LATER_PIECE_ATTR="n">``, and the runtime puts it back
# (``__LATER_PLACE__`` / ``__LATER_PIECE__`` in ``index.js``). A
# ``<template>`` because it is the one element the parser leaves where it
# is written — in a ``<table>`` or a ``<select>`` too — and whose content
# it neither shows nor lets a script find.
LATER_PLACE_ATTR: Final[str] = "data-bz-later-place"
LATER_PIECE_ATTR: Final[str] = "data-bz-later"

# RESERVED key of the ``$bz.pending`` registry: "a NAVIGATION is in
# flight". The bridge arms it in addition to the triggering element when
# the request is boosted or carries ``hx-push-url``, and the shell bar
# (``render/shell.nav_progress_html``) is nothing but a ``bz-show`` on
# it.
#
# The leading ``@`` puts the key out of reach of an ``action_id``, which
# is always ``module::qualname``. It is here and not in the shell because
# both sides of the wire name it — Python writes it into the attribute,
# JS arms it (``__NAV_PENDING_KEY__``, substituted at build time like the
# envelope and patch tags).
NAV_PENDING_KEY: Final[str] = "@nav"

#: The event a partial response carries its page title in (``HX-Trigger``,
#: ``render/pipeline.py``): such a response has no ``<head>``, so without
#: a listener the tab keeps the previous page's title after every partial
#: navigation. Both sides name it — Python in the header, JS in the
#: listener (``__TITLE_EVENT__``, substituted at build time).
TITLE_EVENT: Final[str] = "bretzel:title"


# ───────────────────────────────────────────────────────────────────────────
# Outlet convention helper
# ───────────────────────────────────────────────────────────────────────────


def outlet_id_for(layout_name: str) -> str:
    """Return the ``<main>`` id for ``layout_name``'s outlet.

    Single source of truth for the ``<main id="outlet_<layout>">``
    naming Bretzel emits from layouts and references in partial-nav
    targets. Placed here (wire-format module) so components / render /
    server all consume the same helper without crossing the import DAG.
    """
    return f"outlet_{layout_name}"
