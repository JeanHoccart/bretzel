"""The contract of the open-driven overlays: modal and anchored.

Rendering is shared by ``_modal.py`` and ``_anchored.py``; this module holds
what they declare. Each overlay keeps its theme and its ``render()``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.overlay_wiring import (
    FLOATING_ALIGNS,
    FLOATING_POSITIONS,
    install_open_close_toggle,
)
from bretzel.components.base.scope_wiring import bound_wire_name


class Overlay(Component):
    """A panel that opens and closes, from a binding or from its commands."""

    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("open",)
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("open", "close", "toggle")
    EVENTS: ClassVar[tuple[str, ...]] = ("open", "close")
    # ``open`` AND ``close`` both fire on the root, so one overlay can wire
    # on_open + on_close to the server (the second rides a hidden carrier).
    ALLOW_MULTI_SERVER_EVENTS: ClassVar[bool] = True

    open: Any = reactive_prop(default=False, emit_attr=False, writes=True)
    dismissible: bool = reactive_prop(default=True, emit_attr=False)

    def __init__(
        self,
        *,
        on_open: Callable[..., Any] | str | None = None,
        on_close: Callable[..., Any] | str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(on_open=on_open, on_close=on_close, **kwargs)
        _refuse_a_close_the_server_never_hears(self, on_close)
        # Instance attributes, shadowing the ``open`` descriptor; after
        # ``super().__init__``, which fills ``_binding_metadata``.
        install_open_close_toggle(self)


def _refuse_a_close_the_server_never_hears(overlay: Overlay, on_close: object) -> None:
    """``open=`` a server field, closable in the browser, and no server
    ``on_close=`` to write it back (a client expression does not reach the
    server): the field keeps ``True``, and setting it again reopens
    nothing."""
    if on_close is not None and not isinstance(on_close, str):
        return
    if not overlay._reactive_values.get("dismissible") or not overlay._value_server_backed("open"):
        return
    named = bound_wire_name(overlay._reactive_values.get("open")) or "open"
    raise ComponentUsageError(
        f"ui.{type(overlay).__name__.lower()}(open={named}) without on_close=: "
        f"Escape, the close button and a click outside close it in the browser only, "
        f"{named} stays True on the server, and setting it to True again "
        f"reopens nothing. Write the field back with on_close= (a handler that sets it "
        f"to False), or pass dismissible=False."
    )


class ModalOverlay(Overlay):
    """An overlay above the page, with a backdrop."""

    title: str | Component | None = reactive_prop(default=None, emit_attr=False)
    width: str = reactive_prop(default="md", emit_attr=False)
    persistent: bool = reactive_prop(default=False, emit_attr=False)

    def __init__(
        self,
        *,
        open: Any = None,
        title: str | Component | None = None,
        width: str | None = None,
        dismissible: bool | None = None,
        persistent: bool | None = None,
        on_open: Callable[..., Any] | str | None = None,
        on_close: Callable[..., Any] | str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            open=open,
            title=title,
            width=width,
            dismissible=dismissible,
            persistent=persistent,
            on_open=on_open,
            on_close=on_close,
            **kwargs,
        )


class AnchoredOverlay(Overlay):
    """An overlay floating next to its trigger."""

    # ``auto`` = best-fit (``$bz.helpers.floating`` picks the roomiest side
    # that fits); pin a side to override.
    position: str = reactive_prop(default="auto", emit_attr=False, steps=FLOATING_POSITIONS)
    align: str = reactive_prop(default="start", emit_attr=False, steps=FLOATING_ALIGNS)

    def __init__(
        self,
        *,
        trigger: Component | None = None,
        open: Any = None,
        position: str | None = None,
        align: str | None = None,
        dismissible: bool | None = None,
        on_open: Callable[..., Any] | str | None = None,
        on_close: Callable[..., Any] | str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            open=open,
            position=position,
            align=align,
            dismissible=dismissible,
            on_open=on_open,
            on_close=on_close,
            **kwargs,
        )
        self._trigger: Component | None = trigger
