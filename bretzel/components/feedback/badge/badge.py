"""``Badge`` — small inline label / status / count pill.

Three variants (``soft`` / ``solid`` / ``outline``), all theme
colors, optional inline icon left or right, optional ``×`` close
button when the caller wants the badge dismissible ::

    # Static label / status flag.
    ui.badge("New",    color="primary")
    ui.badge("3",      color="error", variant="solid")
    ui.badge("Active", color="success", icon_left="check")

    # Dismissible — filter chip, applied tag, user-managed entry.
    ui.badge(
        "React",
        color="info",
        on_close=partial(remove_filter, "react"),
    )

``dismissible=True`` **or** ``on_close`` is the only structural
difference between "static indicator" and "user-managed entry" —
without it, the badge is a leaf span ; with it, the framework appends a
real ``<button>`` with ``aria-label="Remove"``. The button dispatches a
bubbling ``close`` CustomEvent that the root's ``on_close=`` wiring
catches (``hx-trigger="close"`` for a server callable,
``bz-on:close`` for a client expression) — only the × triggers it,
a click on the badge body itself doesn't dismiss.

The pill is softly-rounded (``rounded-selector``) to read as "label / chip"
and pair with the form components, not as a "tracker / counter" capsule.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.base.dismiss import close_handler_wired, dismiss_button, dismiss_local_scope
from bretzel.components.feedback.badge.theme import BADGE_THEME
from bretzel.core.tree import Element, Node
from bretzel.render import text
from bretzel.state.scopes.client import ClientAction, ClientBinding


class Badge(Component):
    """A short label for a count, a status or a removable tag.

    Args:
        label: The text of the badge, such as a status or a count.
        icon_left: An icon before the text: an icon name or a ``ui.icon``,
            sized with the badge.
        icon_right: An icon after the text; on a dismissible badge the ×
            takes its place.
        dismissible: Adds a × that hides the badge, as on a filter chip.
        on_close: What runs after the × hides the badge: a Python function
            on the server, a client action, or a list of them. Giving one
            shows the × even without ``dismissible``.
    """

    THEME: ClassVar[dict[str, Any]] = BADGE_THEME
    THEME_KEY: ClassVar[str] = "badge"
    DEFAULT_TAG: ClassVar[str] = "span"
    IS_CONTAINER: ClassVar[bool] = False
    # Only ``label`` carries live text (bz-text). variant / size / color /
    # icons / dismissible are design-time.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    EVENTS: ClassVar[tuple[str, ...]] = ("close",)

    variant: str = reactive_prop(default="soft", emit_attr=False)
    size: str = reactive_prop(default="sm", emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    dismissible: bool = reactive_prop(default=False, emit_attr=False)

    def __init__(
        self,
        label: str | Component | ClientBinding | None = None,
        *,
        variant: str | None = None,
        size: str | None = None,
        color: str | None = None,
        icon_left: str | Component | ClientBinding | None = None,
        icon_right: str | Component | ClientBinding | None = None,
        dismissible: bool | None = None,
        on_close: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            variant=variant, size=size,
            color=color, dismissible=dismissible,
            on_close=on_close,
            **kwargs,
        )
        self._label = label

        # Icons scale with the badge size : resolve the matching
        # ``icon_size`` HERE and let ``adopt_slot`` build the shortcut
        # Icon (a name or a binding) at that size. Caller-passed Icon
        # instances are left alone (explicit choice).
        size_key = self._reactive_values.get("size") or "sm"
        # ``_resolved_theme()``, NOT ``self.THEME`` (the shipped dict
        # ignores a ``Theme(components={"badge": …})``) — otherwise the
        # icon does not follow the size table the app overrode.
        size_map = self._resolved_theme().get("sizes", {}).get(size_key, {})
        icon_size = size_map.get("icon_size", "sm")

        self._icon_left: Component | None = Component.adopt_slot(
            icon_left, icon_shortcut=True, icon_size=icon_size,
        )
        self._icon_right: Component | None = Component.adopt_slot(
            icon_right, icon_shortcut=True, icon_size=icon_size,
        )

    def render(self) -> Element:
        slots = self._resolved_theme().get("slots", {})
        # The row's settings (``close_icon_size``); its classes reach
        # the slots through ``compose_class``.
        size_map = self._size_row() or {}
        dismissible_lit = bool(self._reactive_values.get("dismissible"))

        # ── Peek at the wired close handler on the root ─────────────
        # Resolve ``emit_attrs`` early to peek at the listeners. The
        # ``on_close=`` wiring stays on the root ; the × button's
        # ``$dispatch('close')`` bubbles up to it. The peek decides
        # whether to show the × when ``dismissible`` wasn't set.
        root_attrs = self.emit_attrs()
        close_wired = close_handler_wired(root_attrs)

        # ── Dismiss UI: the × takes ``icon_right``'s place ───────────
        # Two shapes, not three: the × appears on a literal true
        # ``dismissible`` OR a wired ``on_close=``, and it OCCUPIES the
        # right-hand slot (``icon_right`` is then dropped). Otherwise no
        # ×, and ``icon_right`` renders normally.
        #
        # ⚠️ ``dismissible=<ClientBinding>`` is not a third, reactive
        # shape: the constructor refuses that binding (``dismissible`` is
        # not in ``BINDABLE_PROPS``).
        show_close = dismissible_lit or close_wired

        # ── Root classes : slot base + variant.root + size.root ─────
        root_class = self.compose_class("root")

        # ── Children ─────────────────────────────────────────────────
        children: list[Node] = []

        if self._icon_left is not None:
            children.append(self._icon_left.render())

        # Label : str / Component / ClientBinding via the standard
        # text-slot emission so all three shapes work uniformly.
        label_node = self.emit_text_slot(self._label)
        if label_node is not None:
            label_class = slots.get("label", "")
            if label_class:
                children.append(
                    Element(
                        tag="span",
                        attrs={"class": label_class},
                        children=(label_node,),
                    )
                )
            else:
                children.append(label_node)

        # ``icon_right`` renders ONLY with no × — the two compete for
        # the same right-hand slot.
        if self._icon_right is not None and not show_close:
            children.append(self._icon_right.render())

        # ── × button + local close flag ─────────────────────────────
        # Close is client-side : local ``open`` flag drives root
        # ``bz-show``, the × flips it false. If a handler is wired,
        # ``$dispatch('close')`` fires AFTER the visual close and bubbles
        # to the root listener.
        if show_close:
            close_class = self.compose_class("close")
            # Emission + detach single-sourced in ``dismiss_button``.
            children.append(dismiss_button(
                button_class=close_class,
                aria_label=text("badge.remove"),
                icon_size=size_map.get("close_icon_size", "xs"),
                extra_attrs={"tabindex": "0"},
            ))

        # ── Root assembly ───────────────────────────────────────────
        root_attrs["class"] = root_class
        if show_close:
            # Local bz-data ``open`` scope. No FOUC pre-stamp — ``open:
            # true`` paints visible. The × click sets ``open = false`` and
            # the root ``bz-show`` hides the badge; with a server
            # ``on_close``, the next render re-seeds ``open`` (the helper
            # says why).
            root_attrs.update(dismiss_local_scope(root_attrs))
        return Element(
            tag=self._tag,
            attrs=root_attrs,
            children=tuple(children),
        )
