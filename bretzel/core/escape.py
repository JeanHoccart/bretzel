"""HTML / attribute / JS escaping primitives.

Pure ``str -> str`` transforms with no I/O, no dependencies beyond stdlib.
The only callers expected to bypass these are explicit ``HtmlNode`` escape-hatch
nodes in ``tree.py``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache
from typing import Any, Final

from bretzel.core import base_path as _base_path

# ───────────────────────────────────────────────────────────────────────────
# Body / attribute escaping
# ───────────────────────────────────────────────────────────────────────────

# Order matters: ``&`` first to avoid double-encoding.
#
# Do NOT add a "does this string need escaping at all ?" pre-scan in front
# of the loop — it is slower, not faster, on real render values.
_HTML_ESCAPES: tuple[tuple[str, str], ...] = (
    ("&", "&amp;"),
    ("<", "&lt;"),
    (">", "&gt;"),
    ('"', "&quot;"),
    ("'", "&#x27;"),
)


def escape_html(text: str) -> str:
    """Escape a string for use in HTML body content.

    Maps ``< > & " '`` to their entity equivalents. Idempotent **only** in
    the absence of pre-existing entities — applying twice will encode the
    ``&`` of ``&amp;`` again. Callers must not double-escape.
    """
    out = text
    for char, entity in _HTML_ESCAPES:
        out = out.replace(char, entity)
    return out


# The table behind :func:`escape_attr`. It is NOT derived from
# ``_HTML_ESCAPES``: an attribute value and body content do not share the
# same dangerous characters, and conflating them would inflate every
# apostrophe on pages carrying thousands of them.
#
# The three control bytes at the tail do not terminate the value but are
# silently folded inside a quoted one, which loses information.
#
# ``'``, ``=`` and the backtick are absent on purpose, for the same
# reason: :func:`escape_attr` serves double-quoted values.
_ATTR_ESCAPES: tuple[tuple[str, str], ...] = (
    ("&", "&amp;"),
    ("<", "&lt;"),
    (">", "&gt;"),
    ('"', "&quot;"),
    ("\t", "&#x9;"),
    ("\n", "&#xA;"),
    ("\r", "&#xD;"),
)


#: The memo behind :func:`escape_attr`. A page calls the function far more
#: often than it has **distinct** values, and a site's values settle, so
#: they are reused from one request to the next. An entry weighs the value
#: plus its escaped form; 8 192 entries of ~80 characters fit in ~1.5 MB.
_ATTR_CACHE_SIZE: Final[int] = 8192


@lru_cache(maxsize=_ATTR_CACHE_SIZE)
def escape_attr(value: str) -> str:
    """Escape a value for a double-quoted HTML attribute."""
    out = value
    for char, entity in _ATTR_ESCAPES:
        out = out.replace(char, entity)
    return out


# ───────────────────────────────────────────────────────────────────────────
# JS string-literal escaping (for ``bz-*`` attributes carrying JS code)
# ───────────────────────────────────────────────────────────────────────────

# Backslash MUST be first so subsequent inserted backslashes are not
# re-escaped. ``</`` is split to defeat naive HTML parsers that close the
# enclosing ``<script>`` early.
_JS_ESCAPES: tuple[tuple[str, str], ...] = (
    ("\\", "\\\\"),
    ("'", "\\'"),
    ('"', '\\"'),
    ("\n", "\\n"),
    ("\r", "\\r"),
    ("\t", "\\t"),
    ("\b", "\\b"),
    ("\f", "\\f"),
    ("</", "<\\/"),
)


def escape_js(value: str) -> str:
    """Escape a string for inclusion as a JS string literal.

    Targets the ``bz-*`` attribute use case where the runtime evaluates the
    attribute value as a JS expression. After this function the result is
    safe to wrap in single or double quotes inside a JS context.
    """
    out = value
    for char, entity in _JS_ESCAPES:
        out = out.replace(char, entity)
    return out


def escape_inline_json(payload: str) -> str:
    """Make a JSON payload inert as the TEXT of an HTML element.

    ``<bz-envelope>`` and ``<bz-patch>`` are ordinary elements, not
    ``<script>``: the HTML tokenizer reads their content as markup. A
    ``<`` in a string value therefore opens a REAL tag — a ``ClientState``
    field holding ``<img src=x onerror=…>`` would run its script — and an
    ``&amp;`` is decoded by ``textContent`` before ``JSON.parse`` sees it,
    so the data would change on the way.

    ``json.dumps`` escapes none of the three (``json.dumps('<a>')`` is
    ``"<a>"``). ``\\u003c``, ``\\u003e`` and ``\\u0026`` are the JSON
    spellings of the same characters: ``JSON.parse`` gives them back
    unchanged, the tokenizer sees no markup and no entity. They only
    ever occur inside string values — ``json.dumps`` writes none of them
    outside one. Used by :mod:`bretzel.runtime.envelope` and the
    notification patch.
    """
    return payload.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


# ───────────────────────────────────────────────────────────────────────────
# Attribute-dict serialization
# ───────────────────────────────────────────────────────────────────────────


#: Attributes that name a RESOURCE TO LOAD, and for which an empty value
#: is never an intention — it is a bug.
#:
#: An empty attribute resolves against the document URL: ``<img src="">``
#: re-downloads THE CURRENT PAGE believing it loads an image, and
#: ``<iframe src="">`` puts the page inside itself. Nothing breaks on
#: screen, so it only shows in the server logs.
#:
#: ⚠️ ``href`` and ``action`` are DELIBERATELY absent: ``<a href="">`` and
#: ``<form action="">`` point at the current page, which is a legitimate
#: and common use. The rule only covers *loading* attributes, not
#: navigation ones.
_EMPTY_IS_A_BUG: Final[frozenset[str]] = frozenset(
    {"src", "poster", "srcset", "background", "data", "cite"}
)


#: Attributes whose value is a URL the browser FOLLOWS or LOADS. A
#: ``javascript:`` URL there is script: ``ui.link("Site", href=website)``
#: with a website a user typed would run it on click. ``data-bz-href`` is
#: the address a table row follows on click (``rowLink``, ``bridge.js``).
URL_ATTRS: Final[frozenset[str]] = frozenset(
    {"href", "src", "action", "formaction", "xlink:href", "poster", "data",
     "background", "cite", "data-bz-href"}
)
#: The characters up to the space: browsers drop them from a URL before
#: reading its scheme (``java\tscript:`` is ``javascript:``).
_URL_BLANKS = re.compile(r"[\x00-\x20]")


#: The ``data:`` URLs that hold no document: a picture, a sound, a video.
#: Any other (``data:text/html,<script>…``) is a page the browser builds
#: and may run.
_INERT_DATA: Final[tuple[str, ...]] = ("data:image/", "data:video/", "data:audio/")


def is_script_url(value: str) -> bool:
    """``javascript:``, ``vbscript:``, or a ``data:`` URL holding a
    document, as the browser reads the scheme.

    Mirrored by ``scriptUrl`` in ``runtime/_src/directives.js``, for a
    URL a ``bz-attr:`` sets in the browser."""
    url = _URL_BLANKS.sub("", value).lower()
    if url.startswith(("javascript:", "vbscript:")):
        return True
    return url.startswith("data:") and not url.startswith(_INERT_DATA)


#: What ends an attribute's name for an HTML parser (whitespace, a quote,
#: ``>``, ``/``, ``=``, a control character): written inside a name, it
#: starts a new attribute.
_NOT_IN_A_NAME = re.compile(r"[\s\"'>/=\x00-\x1f\x7f]")


@lru_cache(maxsize=1024)
def _check_name(name: str) -> None:
    """Refuse ``name`` unless it is one — remembered: an app writes the
    same few names on every element (a refused one is not cached)."""
    if not name or _NOT_IN_A_NAME.search(name):
        raise ValueError(f"{name!r} is not an HTML attribute name.")


def serialize_attrs(attrs: Mapping[str, Any]) -> str:
    """Serialize HTML attributes into a leading-space string.

    A URL attribute holding a script URL is left out: an ``<a>`` without
    ``href`` is not a link, the honest rendering of one that must not be
    followed. A ``srcdoc`` is cleaned (:func:`~bretzel.core.sanitize.clean_html`).

    A name is refused when it is not one: built from a value
    (``attrs={f"data-{col}": v}`` over a CSV header), ``x onmouseover=…``
    would write a live handler — the reason ``serialize`` checks tag
    names."""
    parts: list[str] = []
    base = _base_path.current()
    for name, value in attrs.items():
        _check_name(name)
        if value is None or value is False:
            continue
        if value is True:
            parts.append(name)
            continue
        # Judged as written: a URL object (pydantic ``AnyUrl``,
        # ``httpx.URL``) is the same ``javascript:`` once in the page.
        text = str(value)
        if base and name in _base_path.BASED_ATTRS:
            text = _base_path.with_base(text, base)
        if text == "" and name in _EMPTY_IS_A_BUG:
            continue
        if name in URL_ATTRS and is_script_url(text):
            continue
        if name == "srcdoc":
            # A document of its own, run with the page's origin unless the
            # frame's sandbox says otherwise: cleaned like ``ui.html``.
            from bretzel.core.sanitize import clean_html  # casse un cycle

            text = clean_html(text, document=True)
        parts.append(f'{name}="{escape_attr(text)}"')
    if not parts:
        return ""
    return " " + " ".join(parts)
