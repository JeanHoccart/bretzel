"""``ui.spacer`` — empty room that takes what its siblings leave."""

from __future__ import annotations

from bretzel.components.base.testing import render_isolated
from bretzel.components.layout.spacer import Spacer
from bretzel.core.serialize import serialize


def test_it_renders_an_empty_flex_item_hidden_from_readers() -> None:
    with render_isolated():
        html = serialize(Spacer().render())
    assert 'class="flex-1"' in html, html
    assert 'aria-hidden="true"' in html, html
    assert "></div>" in html, html


def test_it_takes_no_children() -> None:
    assert Spacer.IS_CONTAINER is False
