"""The page a :class:`~bretzel.testing.Visitor` holds: a small DOM.

Parsed with the standard library's :class:`html.parser.HTMLParser` — the
server writes well-formed markup (every element closed, void elements
self-closed), so a tree builder that pops to the matching open tag is
enough. Three readings sit on top of it, each the browser's rule cut down
to what a server-rendered page needs:

- :func:`select` — the CSS selectors htmx reads in ``hx-include``: ids,
  classes, tags, attributes, descendant and child combinators,
  ``:not()`` and ``:has()``;
- :func:`is_hidden` — what ``innerText`` leaves out: a ``hidden``
  element, an inline ``display:none``, a ``<template>``, a script;
- :func:`visible_text` — the text a person reads, whitespace collapsed.

No style sheet is evaluated, and no ``bz-*`` directive: the client's
rendering is a browser's. Of the classes, only Tailwind's display
utilities are read — ``hidden``, ``flex``, ``grid``, ``block`` and their
``sm:``…``xl:`` variants, as on a desktop screen — because they decide
what is shown and where a line breaks.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import lru_cache
from html.parser import HTMLParser
from typing import Any

from bretzel.core import VOID_ELEMENTS, is_phrasing

#: Elements whose content is never read as page text.
_NEVER_SHOWN = frozenset({"script", "style", "template", "head", "noscript", "title"})
_DISPLAY_NONE = re.compile(r"(?:^|;)\s*display\s*:\s*none\s*(?:!important\s*)?(?:;|$)")
#: Tailwind display utilities that make an element a block, and those
#: whose children are blocks (flex and grid items are blockified).
_BLOCK_CLASSES = frozenset({"block", "flex", "grid", "table", "flow-root", "list-item"})
_BLOCKIFYING = frozenset({"flex", "inline-flex", "grid", "inline-grid"})
#: The breakpoints a desktop screen (1280 px) reaches.
_DESKTOP = ("sm:", "md:", "lg:", "xl:")


class Text:
    """A text node."""

    __slots__ = ("data", "parent")

    def __init__(self, data: str) -> None:
        self.data = data
        self.parent: Element | None = None


class Element:
    """An element: its tag, its attributes, its children."""

    __slots__ = ("attrs", "children", "parent", "tag")

    def __init__(self, tag: str, attrs: dict[str, str] | None = None) -> None:
        self.tag = tag
        self.attrs: dict[str, str] = attrs or {}
        self.children: list[Element | Text] = []
        self.parent: Element | None = None

    # ── Tree ────────────────────────────────────────────────────────
    def append(self, node: Element | Text) -> None:
        node.parent = self
        self.children.append(node)

    def iter(self) -> Iterator[Element]:
        """This element and every element under it, in document order."""
        stack: list[Element] = [self]
        while stack:
            el = stack.pop()
            yield el
            stack.extend(c for c in reversed(el.children) if isinstance(c, Element))

    def ancestors(self) -> Iterator[Element]:
        """This element, then its parents up to the root."""
        el: Element | None = self
        while el is not None:
            yield el
            el = el.parent

    def contains(self, other: Element) -> bool:
        return any(a is self for a in other.ancestors())

    def replace_with(self, nodes: list[Element | Text]) -> None:
        parent = self.parent
        if parent is None:
            return
        i = next(i for i, c in enumerate(parent.children) if c is self)
        for node in nodes:
            node.parent = parent
        parent.children[i:i + 1] = nodes
        self.parent = None

    def remove(self) -> None:
        self.replace_with([])

    def set_children(self, nodes: list[Element | Text]) -> None:
        for old in self.children:
            old.parent = None
        self.children = []
        for node in nodes:
            self.append(node)

    # ── Reading ─────────────────────────────────────────────────────
    @property
    def id(self) -> str:
        return self.attrs.get("id", "")

    def find_id(self, element_id: str) -> Element | None:
        return next((el for el in self.iter() if el.attrs.get("id") == element_id), None)

    def raw_text(self) -> str:
        """Every text node under this element, hidden or not (the DOM's
        ``textContent``: what a ``<template>`` holds is not in its parent)."""
        out: list[str] = []
        stack: list[Element | Text] = [self]
        while stack:
            node = stack.pop()
            if isinstance(node, Text):
                out.append(node.data)
            elif node.tag != "template" or node is self:
                stack.extend(reversed(node.children))
        return "".join(out)

    def describe(self) -> str:
        """``<button id="x">`` — the opening tag, short, for a message."""
        keep = [f'{k}="{v}"' for k, v in self.attrs.items()
                if k in ("id", "name", "type", "role", "aria-label", "href", "placeholder")]
        return f"<{self.tag}{''.join(' ' + k for k in keep)}>"


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("#document")
        self.stack: list[Element] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        el = Element(tag, {k: ("" if v is None else v) for k, v in attrs})
        self.stack[-1].append(el)
        if tag not in VOID_ELEMENTS:
            self.stack.append(el)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID_ELEMENTS:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].append(Text(data))


def parse(html: str) -> Element:
    """The document (or fragment) ``html`` describes, under a ``#document`` root."""
    builder = _Builder()
    builder.feed(html)
    builder.close()
    return builder.root


# ─── Selectors ─────────────────────────────────────────────────────────


class SelectorError(ValueError):
    """A selector this reader does not understand."""


_TOKEN = re.compile(
    r"""\s*(?:
        (?P<comb>[>+~](?=\s*\S))
      | (?P<tag>\*|[a-zA-Z][\w-]*)
      | \#(?P<id>[\w\u00a0-\uffff-]+)
      | \.(?P<cls>[\w\u00a0-\uffff-]+)
      | \[\s*(?P<attr>[\w:.-]+)\s*(?:(?P<op>[~^$*|]?=)\s*(?:"(?P<dq>[^"]*)"|'(?P<sq>[^']*)'|(?P<bare>[^\]\s]+)))?\s*\]
      | :(?P<pseudo>not|has|is)\(
    )""",
    re.VERBOSE,
)


def split_top(text: str) -> list[str]:
    """``text`` cut on commas outside parentheses and brackets."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return [p.strip() for p in parts if p.strip()]


def _closing(text: str, start: int) -> int:
    depth = 1
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    raise SelectorError(f"unbalanced parenthesis in {text!r}")


@lru_cache(maxsize=256)
def _compile(selector: str) -> list[list[tuple[str, list]]]:
    """A selector list → per complex selector, ``[(combinator, tests), …]``."""
    out = []
    for complex_sel in split_top(selector):
        steps: list[tuple[str, list]] = []
        comb, tests, pos = " ", [], 0
        while pos < len(complex_sel):
            if complex_sel[pos].isspace():
                if tests:
                    steps.append((comb, tests))
                    comb, tests = " ", []
                pos += 1
                continue
            m = _TOKEN.match(complex_sel, pos)
            if not m or m.end() == pos:
                raise SelectorError(f"unsupported selector {selector!r} (at {complex_sel[pos:]!r})")
            if m["comb"]:
                if tests:
                    steps.append((comb, tests))
                    tests = []
                if m["comb"] != ">":
                    raise SelectorError(f"unsupported combinator {m['comb']!r} in {selector!r}")
                comb = ">"
                pos = m.end()
                continue
            if m["pseudo"]:
                end = _closing(complex_sel, m.end())
                tests.append((m["pseudo"], _compile(complex_sel[m.end():end])))
                pos = end + 1
                continue
            if m["tag"]:
                tests.append(("tag", m["tag"].lower()))
            elif m["id"]:
                tests.append(("id", m["id"]))
            elif m["cls"]:
                tests.append(("cls", m["cls"]))
            else:
                value = m["dq"] if m["dq"] is not None else m["sq"] if m["sq"] is not None else m["bare"]
                tests.append(("attr", (m["attr"], m["op"], value)))
            pos = m.end()
        if tests:
            steps.append((comb, tests))
        out.append(steps)
    return out


_ATTR_OPS = {
    "=": lambda have, value: have == value,
    "~=": lambda have, value: value in have.split(),
    "|=": lambda have, value: have == value or have.startswith(value + "-"),
    "^=": lambda have, value: have.startswith(value),
    "$=": lambda have, value: have.endswith(value),
    "*=": lambda have, value: value in have,
}


def _passes(el: Element, tests: list) -> bool:
    return all(_passes_one(el, kind, arg) for kind, arg in tests)


def _passes_one(el: Element, kind: str, arg: Any) -> bool:
    if kind == "tag":
        return arg == "*" or el.tag == arg
    if kind == "id":
        return el.attrs.get("id") == arg
    if kind == "cls":
        return arg in el.attrs.get("class", "").split()
    if kind == "attr":
        name, op, value = arg
        have = el.attrs.get(name)
        if have is None or not op:
            return have is not None
        return _ATTR_OPS[op](have, value)
    if kind == "not":
        return not any(_matches(el, c) for c in arg)
    if kind == "is":
        return any(_matches(el, c) for c in arg)
    # ``:has``: a strict descendant matches.
    return any(_matches(d, c) for d in el.iter() if d is not el for c in arg)


def _matches(el: Element, steps: list[tuple[str, list]]) -> bool:
    """Whether ``el`` matches a complex selector, read right to left."""
    if not steps or not _passes(el, steps[-1][1]):
        return False
    if len(steps) == 1:
        return True
    comb = steps[-1][0]
    parent = el.parent
    if comb == ">":
        return parent is not None and parent.tag != "#document" and _matches(parent, steps[:-1])
    while parent is not None and parent.tag != "#document":
        if _matches(parent, steps[:-1]):
            return True
        parent = parent.parent
    return False


def matches(el: Element, selector: str) -> bool:
    return any(_matches(el, c) for c in _compile(selector))


def select(root: Element, selector: str) -> list[Element]:
    """The elements under ``root`` that ``selector`` designates, in document order."""
    compiled = _compile(selector)
    return [el for el in root.iter() if el is not root and any(_matches(el, c) for c in compiled)]


# ─── What is shown ─────────────────────────────────────────────────────


def hides_itself(el: Element) -> bool:
    """Whether ``el`` alone takes itself and its subtree off the screen."""
    if el.tag in _NEVER_SHOWN or "hidden" in el.attrs:
        return True
    if is_hidden_input(el):
        return True
    if _DISPLAY_NONE.search(el.attrs.get("style", "").lower()):
        return True
    if el.tag != "summary" and _closed_details(el.parent):
        return True
    return _display(el) in ("hidden", "invisible")


def _closed_details(el: Element | None) -> bool:
    """A ``<details>`` without ``open`` shows its ``<summary>`` alone."""
    return el is not None and el.tag == "details" and "open" not in el.attrs


def _display(el: Element) -> str:
    """The display utility that wins on a desktop screen: the last
    breakpoint variant that applies, else the bare class."""
    won = ""
    for token in el.attrs.get("class", "").split():
        bare = token
        for prefix in _DESKTOP:
            if token.startswith(prefix):
                bare = token[len(prefix):]
                break
        else:
            if ":" in token:
                continue
        if bare in _BLOCK_CLASSES or bare in _BLOCKIFYING or bare in ("hidden", "invisible", "inline",
                                                                       "inline-block", "contents"):
            if bare == token and won:
                continue  # a breakpoint variant already beat the bare class
            won = bare
    return won


def _breaks_line(el: Element, in_svg: bool) -> bool:
    """A block starts its own line: an element out of the phrasing flow
    (``<div>``, ``<td>``…, except inside an ``<svg>``), a block display
    class, a flex or grid item."""
    if (not in_svg and not is_phrasing(el.tag)) or _display(el) in _BLOCK_CLASSES:
        return True
    return el.parent is not None and _display(el.parent) in _BLOCKIFYING


def input_type(el: Element) -> str:
    """An ``<input>``'s ``type``, as the browser reads it."""
    return el.attrs.get("type", "text").lower()


def is_hidden_input(el: Element) -> bool:
    return el.tag == "input" and input_type(el) == "hidden"


def shown_elements(root: Element) -> Iterator[Element]:
    """The elements under ``root`` (itself included) that are on the
    screen, a hidden subtree skipped whole; ``root`` assumed shown."""
    stack = [root]
    while stack:
        el = stack.pop()
        if el is not root and hides_itself(el):
            continue
        yield el
        stack.extend(c for c in reversed(el.children) if isinstance(c, Element))


def is_hidden(el: Element) -> bool:
    """Whether ``el`` is off the screen: it or an ancestor hides itself."""
    return any(hides_itself(a) for a in el.ancestors())


def visible_text(el: Element) -> str:
    """The text a person reads in ``el``, lines kept, spaces collapsed."""
    out: list[str] = []

    def walk(node: Element | Text, in_svg: bool) -> None:
        if isinstance(node, Text):
            if not _closed_details(node.parent):
                out.append(node.data)
            return
        if hides_itself(node):
            return
        block = _breaks_line(node, in_svg)
        if block:
            out.append("\n")
        for child in node.children:
            walk(child, in_svg or node.tag == "svg")
        if block:
            out.append("\n")

    if not is_hidden(el):
        walk(el, any(a.tag == "svg" for a in el.ancestors() if a is not el))
    lines = (" ".join(line.split()) for line in "".join(out).split("\n"))
    return "\n".join(line for line in lines if line)


def normalise(text: str) -> str:
    """``text`` with every run of whitespace made one space."""
    return " ".join(text.split())
