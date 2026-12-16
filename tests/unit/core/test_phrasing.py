"""HTML's phrasing content (``bretzel.core.phrasing``): one table for what
may sit in a line of text, read by ``ui.text``'s composed line, the
tooltip's anchor and the overlays' width verdict."""

from __future__ import annotations

from bretzel.core import in_a_line, is_phrasing
from bretzel.core.tree import Element, FragmentNode, TextNode


def test_the_table_holds_the_phrasing_elements() -> None:
    for tag in ("span", "a", "mark", "kbd", "img", "time", "button", "svg"):
        assert is_phrasing(tag)
    for tag in ("div", "p", "ul", "li", "section", "table"):
        assert not is_phrasing(tag)


def test_a_custom_element_is_phrasing() -> None:
    assert is_phrasing("iconify-icon")


def test_a_transparent_element_is_judged_by_what_it_holds() -> None:
    word = Element("span", {}, (TextNode("x"),))
    assert in_a_line(Element("a", {}, (word,)))
    assert not in_a_line(Element("a", {}, (Element("div", {}, ()),)))
    # Only the transparent ones: a <button>'s content is its own business.
    assert in_a_line(Element("button", {}, (Element("div", {}, ()),)))


def test_text_and_fragments_are_in_a_line() -> None:
    assert in_a_line(TextNode("x"))
    assert in_a_line(FragmentNode((TextNode("x"), Element("em", {}, ()))))
    assert not in_a_line(FragmentNode((Element("p", {}, ()),)))
