"""HTML's phrasing content: the elements that sit inside a line of text.

One table for every question the framework asks of a tag's flow: may it
sit in a ``<p>`` or a ``<span>`` (a block there is invalid markup — the
parser closes the paragraph before it, and the next morph no longer
matches the server's tree), and does it size itself to its content
without a class saying so (an element in a line is inline-level by
nature; a ``<div>`` with no display class fills its row).

The list is the WHATWG content model's phrasing category, less the
elements that are phrasing only under a condition (``area`` inside a
``map``, ``link`` and ``meta`` with ``itemprop``). An autonomous custom
element — a hyphen in its name, ``iconify-icon`` — is phrasing too.
A TRANSPARENT element (``<a>``, ``<ins>``, ``<del>``…) takes the content
model of its parent: an ``<a>`` holding a ``<div>`` is no longer in a
line, which :func:`in_a_line` reads from the tree.
"""

from __future__ import annotations

from bretzel.core.tree import Element, FragmentNode, Node, TextNode

PHRASING_TAGS: frozenset[str] = frozenset({
    "a", "abbr", "audio", "b", "bdi", "bdo", "br", "button", "canvas",
    "cite", "code", "data", "datalist", "del", "dfn", "em", "embed", "i",
    "iframe", "img", "input", "ins", "kbd", "label", "map", "mark", "math",
    "meter", "noscript", "object", "output", "picture", "progress", "q",
    "ruby", "s", "samp", "script", "select", "slot", "small", "span",
    "strong", "sub", "sup", "svg", "template", "textarea", "time", "u",
    "var", "video", "wbr",
})


#: The phrasing elements whose content counts as their parent's.
TRANSPARENT_TAGS: frozenset[str] = frozenset({"a", "del", "ins", "map", "slot"})


def is_phrasing(tag: str) -> bool:
    """Whether an element ``tag`` may sit inside a line of text."""
    return tag in PHRASING_TAGS or "-" in tag


def in_a_line(node: Node) -> bool:
    """Whether a rendered ``node`` may sit inside a line of text, its
    transparent elements judged by what they hold. Raw HTML is not read:
    it does not count as in a line."""
    if isinstance(node, TextNode):
        return True
    if isinstance(node, FragmentNode):
        return all(in_a_line(child) for child in node.children)
    if not isinstance(node, Element) or not is_phrasing(node.tag):
        return False
    return node.tag not in TRANSPARENT_TAGS or all(in_a_line(c) for c in node.children)
