"""The contract of a navigation row, shared by the sidebar, navbar and bottom bar.

Same props, same event, same wiring (``navigation/_wiring.wire_nav_item``).
Only the theme and the drawing differ, and those stay with each item.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.navigation._wiring import capture_layout
from bretzel.state.scopes.client import ClientAction


class NavItem(Component):
    """A navigation row: icon, label, optional badge, link or action.

    Args:
        label: The text of the item.
        icon: An icon before the label: a name such as ``"home"``, or a
            ``ui.icon(...)``.
        href: The page it leads to. Inside a layout a click swaps only the
            page's content; an address on another site opens in a new tab.
        active: Lights the item as the current page. Without it, the item
            lights by itself when the address is its ``href`` or a page
            below it; ``True`` or ``False`` force it, a ``ClientState``
            field follows it live.
        badge: A count or short text in a small chip, such as unread
            items; bound to a ``ClientState`` field it stays live and hides
            at ``0``. A ``ui.badge(...)`` keeps its own look.
        disabled: Greys the item out; it neither navigates nor runs its
            action until it is enabled again.
        color: The color that marks the active item, ``primary`` by
            default; any color of the theme.
    """

    IS_CONTAINER: ClassVar[bool] = False
    #: An item that navigates is an anchor (the socle switches it).
    HREF_MAKES_A_LINK: ClassVar[bool] = True
    EVENTS: ClassVar[tuple[str, ...]] = ("click",)
    NAMED_SLOTS: ClassVar[tuple[str, ...]] = ("icon",)
    ICON_SLOTS: ClassVar[tuple[str, ...]] = ("icon",)
    # ``active`` is derived from ``current_path`` when nothing is passed;
    # ``disabled`` and ``active`` follow a client state. ``label`` and
    # ``href`` are design-time: routes do not change live.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("active", "disabled")

    label: str | Component = reactive_prop(default="", emit_attr=False)
    href: str | None = reactive_prop(default=None, emit_attr=False)
    active: Any = reactive_prop(default=None, emit_attr=False)
    badge: str | int | Component | None = reactive_prop(default=None, emit_attr=False)
    disabled: bool = reactive_prop(default=False, emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)

    def __init__(
        self,
        label: str | Component = "",
        *,
        icon: str | Component | None = None,
        href: str | None = None,
        active: Any = None,
        badge: str | int | Component | None = None,
        disabled: bool | None = None,
        color: str | None = None,
        on_click: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            label=label,
            href=href,
            active=active,
            badge=badge,
            disabled=disabled,
            color=color,
            icon=icon,
            on_click=on_click,
            **kwargs,
        )
        # The enclosing layout, for the partial navigation: the
        # ``with @layout(): ...`` block is open here, and ``layout_stack``
        # is empty by the time ``render()`` runs.
        self._captured_layout: str | None = capture_layout()
