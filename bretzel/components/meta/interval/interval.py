"""``Interval`` — recurring client timer that fires a server action.

``ui.interval(on_tick=advance, seconds=1, disabled=~play.running)`` fires
the ``on_tick`` action every ``seconds`` unless ``disabled`` is truthy.
``disabled`` accepts a :class:`ClientBinding` (``~`` negates one), so
flipping it — from the server (a mutated ClientState syncs to the page)
or the client — **stops the timer instantly**. No held connection, no
background loop, no orphan requests :
this is the controllable replacement for a server-driven polling loop.

The element renders hidden ; the runtime owns the ``setInterval`` via
``$bz._tick`` (``helpers.js``) and dispatches the ``tick`` event htmx
fires the action on. The ``on_tick`` action is signed + wired exactly
like any ``on_<event>`` callable — it just rides a ``tick`` trigger
instead of a DOM event.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, ComponentUsageError
from bretzel.core.tree import Element
from bretzel.state.scopes.client import ClientAction, ClientBinding


class Interval(Component):
    """A hidden timer that runs an action every few seconds, and that a
    client value can stop and start again.

    Args:
        on_tick: What runs at every tick: a Python function on the server,
            a client action in the browser, or a list of them.
        seconds: The time between two ticks, in seconds.
        disabled: Stops the timer while true; a ``ClientState`` field
            (``~field`` for its opposite) stops and restarts it as soon as
            it changes.
    """
    IS_CONTAINER: ClassVar[bool] = False
    #: ``disabled`` takes a ``ClientBinding`` — the whole point of the
    #: component. Undeclared, ``bretzel describe interval`` did not say so.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("disabled",)
    EVENTS: ClassVar[tuple[str, ...]] = ("tick",)
    #: Retired names, refused with the new one (``attrs.split_kwargs``).
    RENAMED_PROPS: ClassVar[dict[str, str]] = {
        "active": "write ``disabled=`` with the opposite value — "
                  "``active=x`` is ``disabled=~x`` for a binding, "
                  "``disabled=not x`` for a literal.",
    }

    def __init__(
        self,
        *,
        on_tick: Callable[..., Any] | ClientAction | list[Any] | None = None,
        seconds: float = 1.0,
        disabled: ClientBinding | bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(on_tick=on_tick, **kwargs)
        if not seconds > 0:
            raise ComponentUsageError(
                f"ui.interval(seconds={seconds!r}): the time between two ticks "
                f"must be above 0. To stop the timer, pass ``disabled=True``.")
        self._seconds = seconds
        self._disabled = disabled

    def render(self) -> Element:
        attrs = self.emit_attrs()  # hx-post + hx-trigger="tick" + data-bz-sig
        ms = max(1, int(self._seconds * 1000))
        if isinstance(self._disabled, ClientBinding):
            active_js = f"!({self.path_of(self._disabled)})"
        else:
            active_js = "false" if self._disabled else "true"
        attrs["bz-effect"] = f"$bz._tick($el, ({active_js}), {ms})"
        attrs["hidden"] = True
        attrs["aria-hidden"] = "true"
        return Element(tag=self._tag, attrs=attrs, children=())


__all__ = ["Interval"]
