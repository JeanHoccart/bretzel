"""``on_visible=`` — an event like ``on_click``, fired when the element
comes on screen.

Every component takes it, in the three shapes of any ``on_<event>=``: a
server function, a client expression, or a list of both. The canonical
use is the "Load more" row of an infinite list, which the person can also
click::

    ui.button("Load more", on_click=load_more, on_visible=load_more)

The runtime watches the element with an ``IntersectionObserver``
(``visible.js``) and fires ``visible`` on it each time it ENTERS the
screen: when it arrives already on screen, then after each time it went
off. An element that stays on screen does not fire again — the sentinel
the new rows did not push away waits for the next scroll, it does not
loop — and the morph keeps the node of a redrawn sentinel, so the
watching goes on through a redraw.

The watched element is the one carrying the component's id (the root
when none does, given that id if it has none): the same element as
``autofocus=``'s. The client part listens there (``bz-on:visible``); the
server part rides a hidden carrier that listens FROM there, so it never
competes with the root's own ``hx-post`` (``events.carrier_attrs``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.events import (
    carrier_attrs,
    client_event_attr,
    split_handlers,
)
from bretzel.components.base.focus import amend_own_element
from bretzel.components.base.scope_wiring import own_field
from bretzel.core.tree import Element, Node
from bretzel.runtime.protocol import DATA_BZ_VISIBLE

#: The DOM event the runtime fires (``visible.js``), and the event's name.
VISIBLE_EVENT = "visible"


@dataclass(frozen=True)
class OnVisible:
    """An ``on_visible=`` read at construction: its client expression and
    its registered server action (``action_id, args_blob, sig``)."""

    client: str | None
    action: tuple[str, str, str] | None


def accept_on_visible(component: Any, value: Any, ctx: Any) -> OnVisible | None:
    """``on_visible=`` split and its server part registered — at
    construction, so a lambda is refused at the call site."""
    if value is None:
        return None
    server, client = split_handlers(type(component).__name__, "on_visible", value)
    action = None
    if server is not None:
        action = ctx.register_action(server, component.id, VISIBLE_EVENT, own_field(component))
    return OnVisible(client, action)


def watch_on_visible(component: Any, node: Node) -> tuple[Element, str]:
    """``node`` with the watched element marked (:data:`DATA_BZ_VISIBLE`
    and the client part), and that element's id. Refused when the render
    has no element of its own."""
    wiring: OnVisible = component._on_visible
    if not isinstance(node, Element):
        name = type(component).__name__
        raise ComponentUsageError(
            f"{name}(on_visible=…): {name} renders no element of its own here, "
            "so nothing can come on screen. Put `on_visible=` on a component "
            "around it."
        )
    add: dict[str, Any] = {DATA_BZ_VISIBLE: ""}
    if wiring.client:
        add[client_event_attr(VISIBLE_EVENT)] = wiring.client
    # The root, when no element carries the id, is given it if it has none:
    # the carrier needs an id to listen from.
    marked, watched_id = amend_own_element(component, node, add, give_id=True)
    return marked, str(watched_id)


def visible_carriers(component: Any, watched_id: str | None) -> list[Element]:
    """The hidden carrier of ``on_visible=``'s server part, listening from
    the element :func:`watch_on_visible` marked — none without a server
    part. Placed with the component's other carriers (``finish_render``)."""
    if watched_id is None or component._on_visible.action is None:
        return []
    return [Element("span", carrier_attrs(
        VISIBLE_EVENT, *component._on_visible.action, root_id=watched_id,
        modifier=component._trigger_modifier,
    ), ())]
