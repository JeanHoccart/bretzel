"""``IconButton`` — square button whose only content is an icon.

Same visual identity as :class:`Button` but the size axis controls
``h × w`` together (``size="md"`` → ``h-10 w-10``). The icon is positional
(``ui.icon_button("trash-2", on_click=…)``) and accepts a string Iconify
name (auto-wrapped in :class:`Icon`). The visible content being an icon
with no fallback text, the button needs an **accessible name** —
``aria_label="…"`` gives it, and failing that the ``tooltip=`` supplies
it (cf. :meth:`IconButton.render`).

``href=`` makes it a link, exactly as it makes ``ui.button`` one — an
``<a>``, with ``external=True`` for a new tab. The same rule, shared in
``actions/_wiring``: the two were one button with and without text, and
only one of them could navigate.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.actions._wiring import (
    apply_loading_disabled,
    build_loading_spinner,
    finish_anchor,
    loading_leading_children,
    refuse_type_on_a_link,
)
from bretzel.components.actions.icon_button.theme import ICON_BUTTON_THEME
from bretzel.components.base import Component, reactive_prop
from bretzel.components.primitives.spinner import Spinner
from bretzel.core.tree import Element, Node
from bretzel.state.scopes.client import ClientAction, ClientBinding


class IconButton(Component):
    """A square button that shows only an icon, such as a delete or edit button.

    Pass the icon name positionally, and an ``aria_label`` or a
    ``tooltip`` so a screen reader can name it.

    Args:
        icon: The icon: an icon name such as ``"trash-2"``, sized with the
            button, or a ``ui.icon``.
        type: The HTML button type: ``button`` (the default), ``submit`` to
            send its form, or ``reset``. Refused with ``href=``.
        loading: Shows a spinner in place of the icon and blocks clicks;
            takes ``True``, a ``ClientState`` field or ``ui.pending()``.
        href: An address to open: the button becomes a link. With
            ``on_click=`` too, a plain click runs the action instead.
        external: With ``href=``, opens the address in a new tab.
    """

    THEME: ClassVar[dict[str, Any]] = ICON_BUTTON_THEME
    THEME_KEY: ClassVar[str] = "icon_button"
    DEFAULT_TAG: ClassVar[str] = "button"
    #: ``href=`` makes it an ``<a>`` (the socle switches it).
    HREF_MAKES_A_LINK: ClassVar[bool] = True
    IS_CONTAINER: ClassVar[bool] = False
    EVENTS: ClassVar[tuple[str, ...]] = (
        "click", "focus", "blur", "mouseenter", "mouseleave",
    )
    # ``autofocus=`` only: ``.focus()`` would put an id on every
    # button of every page (cf. ``components/base/focus.py``).
    FOCUS_TARGET: ClassVar[tuple[str, ...] | None] = ()
    # Same shape as Button — disabled / loading change during async ;
    # icon is design-time. (No ``label``-equivalent — IconButton's icon
    # IS the content, and icon changes via conditional render.)
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("disabled", "loading", "href")

    variant: str = reactive_prop(default="ghost", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    type: str = reactive_prop(default="button", steps=("button", "submit", "reset"))
    disabled: bool = reactive_prop(default=False)
    loading: bool = reactive_prop(default=False, emit_attr=False)
    href: str | None = reactive_prop(default=None)

    def __init__(
        self,
        icon: str | Component | None = None,
        *,
        variant: str | None = None,
        size: str | None = None,
        color: str | None = None,
        type: str | None = None,
        disabled: Any = None,
        loading: Any = None,
        href: str | ClientBinding | None = None,
        external: bool = False,
        on_click: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_focus: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_blur: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_mouseenter: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_mouseleave: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive ``None`` kwargs
        # (keeps the default).
        super().__init__(
            variant=variant,
            size=size,
            color=color,
            type=type,
            disabled=disabled,
            loading=loading,
            href=href,
            on_click=on_click,
            on_focus=on_focus,
            on_blur=on_blur,
            on_mouseenter=on_mouseenter,
            on_mouseleave=on_mouseleave,
            **kwargs,
        )
        # ``adopt_slot`` does the string→Icon conversion + detaches the icon
        # from the active parent if it auto-registered there. Pre-wrap string
        # shortcuts with the button's size so the inner glyph scales with the
        # button (Icon's ``text-{size}`` sets the glyph font-size). A fully-
        # built Component flows through untouched — its explicit size wins.
        if isinstance(icon, str):
            from bretzel.components.primitives.icon import Icon

            icon = Icon(icon, size=self._reactive_values.get("size") or "md")
        self._icon: Component | None = Component.adopt_slot(
            icon, icon_shortcut=True
        )

        self._external = external
        refuse_type_on_a_link(href=href, type=type, name="icon_button")

        self._loading_spinner: Spinner | None = build_loading_spinner(self)

    def render(self) -> Element:
        attrs = self.emit_attrs()
        self.apply_class_attrs(attrs)

        # No text: the ``tooltip=`` names the button — for every control,
        # in the tooltip that wraps it (``overlay.tooltip.name_from_tooltip``).

        loading_binding = self._binding_metadata.get("loading")
        loading = bool(self._reactive_values.get("loading"))
        if loading:
            attrs["disabled"] = True

        children: list[Node] = []
        icon_comp = self._icon

        # Reactive: ``disabled`` follows ``(loading || disabled)`` so
        # the button stays unclickable during the async window.
        if loading_binding is not None:
            apply_loading_disabled(
                self, attrs, self.path_of(loading_binding),
            )
        children.extend(loading_leading_children(
            self,
            loading=loading,
            loading_path=(
                self.path_of(loading_binding)
                if loading_binding is not None else None
            ),
            spinner=self._loading_spinner,
            icon=icon_comp,
        ))

        finish_anchor(self._tag, attrs, external=self._external)

        return Element(tag=self._tag, attrs=attrs, children=tuple(children))


__all__ = ["IconButton"]
