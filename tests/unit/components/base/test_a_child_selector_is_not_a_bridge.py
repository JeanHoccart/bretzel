"""``classes="[&_.bz-c-muted]:…"`` dresses the children of a component: it is not the
component's own colour. Read as one, the card lost ``bz-c-surface`` and, inside a coloured
block, took the block's colour (seen in an app, 2026-12-21)."""

from __future__ import annotations

import pytest

from bretzel import ui
from bretzel.components.base.testing import render_isolated
from bretzel.core.serialize import serialize


def classes_of(written: str) -> list[str]:
    with render_isolated():
        html = serialize(ui.card(classes=written).render())
    return html.split('class="', 1)[1].split('"', 1)[0].split()


@pytest.mark.parametrize("written", [
    "", "[&_.bz-c-muted]:[--bz-text:#575d67]!", "[&_.bz-c-secondary]:opacity-50"])
def test_the_component_keeps_its_colour(written: str) -> None:
    assert "bz-c-surface" in classes_of(written)


@pytest.mark.parametrize("written", ["bz-c-error", "p-2 bz-c-error", "md:bz-c-error"])
def test_a_colour_the_page_writes_still_wins(written: str) -> None:
    assert "bz-c-surface" not in classes_of(written)
