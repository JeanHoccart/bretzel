"""Markup from data, made inert: a whitelist cleaner on the standard parser.

``ui.html`` and ``ui.markdown`` put markup in the page that the framework
did not build, and the page must run none of it — with the strict CSP off,
which is the default, an ``<img onerror=…>`` or an
``<a href="javascript:…">`` from a comment, a CMS or a pasted document
would run. :func:`clean_html` keeps what it knows and drops the rest:

- an element off :data:`ALLOWED_TAGS` loses its tag and keeps its text;
  one of :data:`DROPPED_WITH_CONTENT` (``<script>``, ``<object>``…) goes
  whole;
- an attribute off the list goes — every ``on…`` handler, the runtime's
  ``bz-*`` and htmx's ``hx-*`` with it; a URL attribute holding a script
  URL (:func:`~bretzel.core.escape.is_script_url`) goes; a ``srcdoc`` is a
  document of its own, cleaned the same way;
- comments, declarations and processing instructions go.

The output is rebuilt, not filtered: every text is escaped again, every
attribute value is double-quoted and escaped, and every element it opens
it closes. What reaches the page is therefore only what this module
writes — a construct the standard parser reads differently from a
browser ends up as escaped text, never as a tag (the ``mXSS`` family).
That markup enters the page past ``serialize_attrs``, so an address of the
app gets its ``base_path`` here as well.

:func:`removed_markup` names what the cleaning drops; ``bretzel check``
reports it for markup written in the app's code (``handler-script``).
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from html import unescape
from html.parser import HTMLParser
from typing import Final

from bretzel.core.base_path import attr_with_base, current
from bretzel.core.escape import URL_ATTRS, escape_attr, escape_html, is_script_url
from bretzel.core.serialize import VOID_ELEMENTS

#: The elements kept: text-level and grouping content, tables, media,
#: frames (their ``srcdoc`` cleaned), disclosure and inline SVG drawing.
ALLOWED_TAGS: Final[frozenset[str]] = frozenset({
    "a", "abbr", "address", "article", "aside", "audio", "b", "bdi", "bdo",
    "blockquote", "br", "caption", "center", "cite", "code", "col",
    "colgroup", "data", "dd", "del", "details", "dfn", "div", "dl", "dt",
    "em", "figcaption", "figure", "font", "footer", "h1", "h2", "h3", "h4",
    "h5", "h6", "header", "hgroup", "hr", "i", "iframe", "img", "ins", "kbd",
    "li", "main", "mark", "meter", "nav", "ol", "p", "picture", "pre",
    "progress", "q", "rp", "rt", "ruby", "s", "samp", "section", "small",
    "source", "span", "strike", "strong", "sub", "summary", "sup", "table",
    "tbody", "td", "tfoot", "th", "thead", "time", "tr", "track", "tt", "u",
    "ul", "var", "video", "wbr",
    # Inline SVG, lowercased as the parser gives them; the browser puts
    # the camel case back (``lineargradient`` → ``linearGradient``).
    "svg", "g", "path", "circle", "ellipse", "line", "polyline", "polygon",
    "rect", "text", "tspan", "textpath", "defs", "lineargradient",
    "radialgradient", "stop", "clippath", "mask", "pattern", "marker",
    "symbol", "use", "image", "title", "desc",
})

#: What a whole document keeps (a ``srcdoc``): its own ``<html>``,
#: ``<head>``, ``<body>`` — in a fragment, ``<body>``
#: would hand its attributes to the PAGE's body.
_DOCUMENT_TAGS: Final[frozenset[str]] = ALLOWED_TAGS | {"html", "head", "body"}

#: The elements whose CONTENT goes with them: code, plugins, documents
#: parsed apart from the page.
DROPPED_WITH_CONTENT: Final[frozenset[str]] = frozenset({
    "script", "style", "object", "applet", "noscript", "noembed",
    "noframes", "template", "frameset", "xmp", "plaintext",
})

#: The attributes kept, on any allowed element. ``aria-*`` and ``data-*``
#: are kept too (:func:`_kept_name`).
ALLOWED_ATTRS: Final[frozenset[str]] = frozenset({
    # Global.
    "class", "dir", "hidden", "id", "lang", "role", "style", "tabindex",
    "title", "translate",
    # Links, media, frames.
    "alt", "allow", "allowfullscreen", "autoplay", "cite", "controls",
    "crossorigin", "datetime", "decoding", "default", "download", "height",
    "href", "hreflang", "kind", "label", "loading", "loop", "media", "muted",
    "playsinline", "poster", "preload", "referrerpolicy", "rel", "sandbox",
    "sizes", "src", "srcdoc", "srclang", "srcset", "target", "type", "width",
    # Lists, tables, forms of measure, disclosure.
    "abbr", "align", "border", "cellpadding", "cellspacing", "colspan",
    "headers", "high", "low", "max", "min", "open", "optimum", "reversed",
    "rowspan", "scope", "span", "start", "valign", "value", "color", "face",
    "size",
    # SVG.
    "xmlns", "xmlns:xlink", "xlink:href", "version", "viewbox",
    "preserveaspectratio", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy",
    "r", "rx", "ry", "fx", "fy", "d", "points", "dx", "dy", "offset",
    "transform", "fill", "fill-opacity", "fill-rule", "stroke",
    "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray",
    "stroke-dashoffset", "stroke-opacity", "stroke-miterlimit", "opacity",
    "text-anchor", "dominant-baseline", "font-family", "font-size",
    "font-weight", "font-style", "letter-spacing", "stop-color",
    "stop-opacity", "gradientunits", "gradienttransform", "spreadmethod",
    "clip-path", "clip-rule", "clippathunits", "mask", "maskunits",
    "marker-start", "marker-mid", "marker-end", "markerwidth",
    "markerheight", "markerunits", "refx", "refy", "orient",
    "patternunits", "patterncontentunits", "patterntransform",
    "vector-effect", "visibility", "display", "pathlength", "textlength",
    "lengthadjust", "shape-rendering", "paint-order", "focusable",
    "overflow",
})

#: The ``data-*`` the page's own scripts read, after ``data-``: the
#: runtime's (``bz-``) and htmx's (``hx-``, its other spelling of ``hx-*``).
_RUNTIME_DATA: Final[tuple[str, ...]] = ("bz-", "hx-")


#: How deep the elements may nest, and the ``srcdoc`` documents in each
#: other: past it a tag goes and its text stays. A browser stops at 512.
_MAX_DEPTH: Final[int] = 512
_MAX_DOCUMENTS: Final[int] = 4


def _kept_name(name: str) -> bool:
    if name in ALLOWED_ATTRS or name.startswith("aria-"):
        return True
    return name.startswith("data-") and not name[5:].startswith(_RUNTIME_DATA)


class _Cleaner(HTMLParser):
    """Rebuilds the markup it reads from what it keeps; ``removed``
    names what it dropped."""

    def __init__(self, document: int, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        #: How many ``srcdoc`` this markup is inside of; 0 for a fragment.
        self.document = document
        self.tags = _DOCUMENT_TAGS if document else ALLOWED_TAGS
        self.out: list[str] = []
        self.removed: list[str] = []
        self.open: list[str] = []
        #: How many of each tag are open: asked at every tag, and reading
        #: the list each time would cost a deep markup its square.
        self.opened: Counter[str] = Counter()
        #: The dropped element whose content is being skipped, and how
        #: deep its own name is nested in it.
        self.skipping: str | None = None
        self.depth = 0

    def _attrs(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        kept: list[str] = []
        for name, value in attrs:
            if not _kept_name(name):
                self.removed.append(f"`{name}=` on <{tag}>")
                continue
            if value is None:
                kept.append(f" {name}")
                continue
            # An SVG ``<use>`` points only at a ``#fragment``: a document
            # it loads (``data:image/svg+xml,<svg onload=…>``) may run.
            if name in URL_ATTRS and (is_script_url(value) or (
                    tag == "use" and not value.startswith("#"))):
                self.removed.append(f"a script URL in `{name}=` on <{tag}>")
                continue
            if name == "srcdoc":
                if self.document >= _MAX_DOCUMENTS:
                    self.removed.append(f"a `srcdoc` nested over {_MAX_DOCUMENTS} deep")
                    continue
                value, inner = _cleaned(value, document=self.document + 1, base=self.base)
                self.removed += [f"{item} in a `srcdoc`" for item in inner]
            kept.append(f' {name}="{escape_attr(attr_with_base(name, value, self.base))}"')
        return "".join(kept)

    def _start(self, tag: str, attrs: list[tuple[str, str | None]], closed: bool) -> None:
        if self.skipping is not None:
            self.depth += tag == self.skipping and not closed
            return
        if tag not in self.tags:
            self.removed.append(f"<{tag}>")
            if tag in DROPPED_WITH_CONTENT and not closed:
                self.skipping, self.depth = tag, 1
            return
        if len(self.open) >= _MAX_DEPTH and not closed and tag not in VOID_ELEMENTS:
            self.removed.append(f"<{tag}> nested over {_MAX_DEPTH} deep")
            return
        written = f"<{tag}{self._attrs(tag, attrs)}"
        if tag in VOID_ELEMENTS:
            self.out.append(written + ">")
        elif closed and self.opened["svg"]:
            self.out.append(written + "/>")
        elif closed:
            # ``<div/>`` leaves a div OPEN in HTML: written closed here so
            # it cannot swallow what follows the markup.
            self.out.append(f"{written}></{tag}>")
        else:
            self.out.append(written + ">")
            self.open.append(tag)
            self.opened[tag] += 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, closed=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, closed=True)

    def handle_endtag(self, tag: str) -> None:
        if self.skipping is not None:
            if tag == self.skipping:
                self.depth -= 1
                if not self.depth:
                    self.skipping = None
            return
        # An end tag closes what it opened, and what was left open inside;
        # one that opened nothing is dropped — a ``</div>`` cannot close
        # the element around the markup.
        if self.opened[tag]:
            last = ""
            while last != tag:
                last = self.open.pop()
                self.opened[last] -= 1
                self.out.append(f"</{last}>")

    def handle_data(self, data: str) -> None:
        if self.skipping is None:
            self.out.append(escape_html(data))

    # Comments, declarations and processing instructions: the parser's
    # default handlers drop them.

    def parse_html_declaration(self, i: int) -> int:
        # ``<![…`` is a comment up to the next ``>``, as in a browser. The
        # standard parser of Python 3.12 raises on one it does not know
        # (``<![foo]>``).
        if self.rawdata.startswith("<![", i):
            return self.parse_bogus_comment(i)
        return super().parse_html_declaration(i)

    def result(self) -> str:
        # What the parser is still holding is a construct the markup never
        # ended (``<a href=…`` with no ``>``), which runs to the end: text.
        # Not ``close()``: it tries every ``<`` of that rest again, each to
        # the end, so the square of its length.
        rest, self.rawdata = self.rawdata, ""
        if rest and self.cdata_elem is None:
            self.handle_data(unescape(rest))
        return "".join(self.out) + "".join(f"</{tag}>" for tag in reversed(self.open))


def _cleaned(markup: str, *, document: int = 0, base: str = "") -> tuple[str, list[str]]:
    cleaner = _Cleaner(document, base)
    cleaner.feed(markup)
    return cleaner.result(), cleaner.removed


def clean_html(markup: str, *, document: bool = False) -> str:
    """``markup`` with nothing the page would run, and nothing it does not
    know — remembered: a page draws the same documents again.
    ``document=True`` for a whole document (a ``srcdoc``), which keeps its
    ``<html>``, ``<head>`` and ``<body>``."""
    return _remembered(markup, document, current())


@lru_cache(maxsize=512)
def _remembered(markup: str, document: bool, base: str) -> str:
    """``base`` in the key: read in here, the first app's prefix would be
    served to every other app of the process."""
    if "<" not in markup:
        # No tag: only text, which the parser would hand back escaped.
        return escape_html(unescape(markup))
    return _cleaned(markup, document=int(document), base=base)[0]


def removed_markup(markup: str) -> list[str]:
    """What :func:`clean_html` drops from ``markup``, in reading order."""
    return _cleaned(markup)[1]
