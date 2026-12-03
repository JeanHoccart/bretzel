"""``Spacer`` — empty room that pushes what follows to the end of a stack.

::

    with ui.hstack(align="center"):
        ui.text("Ticket #42", weight="medium")
        ui.spacer()
        ui.button("Close")            # at the right edge

    with ui.vstack(classes="h-full"):
        ui.text("Menu")
        ui.spacer()
        ui.button("Sign out")         # at the bottom

Every layout library has one (SwiftUI, Flutter, Reflex, Chakra), so it is
the word one reaches for: without it, helpdesk wrote ``ui.flex(grow=True)``
— an empty box that pushed nothing. It is a flex item: inside a stack, a
pane or a viewport it takes the room its siblings leave on the main axis;
elsewhere it is an empty ``<div>``. ``justify="between"`` remains the way
to spread EVERY child; the spacer splits a line at one place.
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component
from bretzel.components.layout.spacer.theme import SPACER_THEME
from bretzel.core.tree import Element


class Spacer(Component):
    """Takes the free room of its row or column. Pushes what follows to the end."""

    THEME: ClassVar[dict[str, Any]] = SPACER_THEME
    THEME_KEY: ClassVar[str] = "spacer"
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    IS_CONTAINER: ClassVar[bool] = False

    # Declared although it only forwards: the signature is what
    # ``describe`` and the playground read — without it they see the
    # base class's internals.
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

    def render(self) -> Element:
        attrs = self.emit_attrs()
        attrs["class"] = self.compose_class("root")
        # Room, not content: nothing for a screen reader to announce.
        attrs["aria-hidden"] = "true"
        return Element(tag=self._tag, attrs=attrs, children=())
