"""``Mark`` — the HTML ``<mark>``: a run of text highlighted in its line.

A primitive like :class:`Text`, and meant to sit inside one::

    with ui.text():
        ui.text("Invoice for ")
        ui.mark("Dupont")

Splitting a search result into plain and marked runs is the app's own
code: what matches, and how, is not the framework's to decide.
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component
from bretzel.components.primitives.mark.theme import MARK_THEME
from bretzel.core.tree import Element
from bretzel.state.scopes.client import ClientBinding


class Mark(Component):
    """A highlighted run of words inside a line of text, such as a search match.

    Pass the text positionally; a ``ClientBinding`` follows the client
    state live, as on :class:`Text`. Size, weight and colour come from
    the line around it.

    Args:
        text: The words to highlight; a ``ClientState`` field updates them
            live.
    """

    THEME: ClassVar[dict[str, Any]] = MARK_THEME
    THEME_KEY: ClassVar[str] = "mark"
    DEFAULT_TAG: ClassVar[str] = "mark"
    IS_CONTAINER: ClassVar[bool] = False
    # Same surface as ``Text``: the text is the first positional argument,
    # and a binding there is read live through ``bz-text``.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()

    def __init__(
        self,
        text: str | Component | ClientBinding | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        # ``ClientBinding.__bool__`` raises → explicit ``is None`` check.
        self._text = "" if text is None else text

    def render(self) -> Element:
        attrs = self.emit_attrs()
        cls = self.compose_class("root", apply_variant_size_modifiers=False)
        if cls:
            attrs = {**attrs, "class": cls}
        text_node = self.emit_text_slot(self._text)
        children = (text_node,) if text_node is not None else ()
        return Element(tag=self._tag, attrs=attrs, children=children)
