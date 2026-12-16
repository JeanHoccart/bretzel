"""``Card`` polymorphic root : ``<div>`` by default, ``<a>`` when ``href=``
is passed. Setting ``href=`` also auto-enables the hover lift affordance.
"""

from __future__ import annotations

from bretzel.components.base.testing import render_isolated
from bretzel.components.layout.card.card import Card
from bretzel.core.serialize import serialize


class TestCardHref:
    def test_default_renders_as_div(self) -> None:
        with render_isolated():
            rendered = Card().render()
        assert rendered.tag == "div"

    def test_href_swaps_root_to_anchor(self) -> None:
        with render_isolated():
            rendered = Card(href="/foo").render()
        assert rendered.tag == "a"
        assert rendered.attrs.get("href") == "/foo"

    def test_href_auto_enables_hoverable(self) -> None:
        """An anchor card without a hover affordance reads as static —
        ``href=`` flips ``hoverable`` on implicitly. Detected via the
        ``hover:`` Tailwind classes the theme injects."""
        with render_isolated():
            out = serialize(Card(href="/foo").render())
        assert "hover:" in out

    def test_explicit_hoverable_false_still_wins_over_href(self) -> None:
        """``hoverable=False`` explicit overrides the implicit
        ``href`` enable — the caller knows best."""
        with render_isolated():
            out = serialize(Card(href="/foo", hoverable=False).render())
        # The implicit auto-enable only fires when ``hoverable`` is None ;
        # an explicit False keeps the card flat.
        assert "hover:-translate-y" not in out

    def test_an_explicit_tag_that_cannot_carry_the_link_is_refused(self) -> None:
        """``tag=`` with ``href=``: kept when it can carry the link,
        refused otherwise — the address would land where it does nothing
        (the socle's one rule, ``attrs.tag_for_href``)."""
        import pytest

        from bretzel.components.base.attrs import ComponentUsageError

        with render_isolated():
            assert Card(href="/foo", tag="a").render().tag == "a"
            with pytest.raises(ComponentUsageError, match='tag="section"'):
                Card(href="/foo", tag="section")
