"""The zones of one response, rendered side by side.

Why
---
An action that changes a ticket's status redraws four zones — the list,
the panel, the status counters, the views' counters — and each one runs
its own queries. Rendered one after the other, the response waits for
the sum. Python's lock lets one zone build its components at a time, but
a zone waiting on its database (SQLite and its driver release the lock, a
network database even more) leaves the others to work — on a page of
four zones over SQLite, half their time was spent in the database.

How
---
:func:`render_zones` (``render/partials.py``) renders first, side by
side, the zones of its queue that are known apart: none of them was seen
inside another one of the queue (:class:`ZoneNesting`, learned from the
fingerprints of earlier responses — a zone never seen renders in turn,
as before). Then it goes through the queue in document order, exactly as
it did: a zone covered by its parent is dropped, the others are
fingerprinted, diffed and shipped.

Each zone rendered side by side gets its own context
(:func:`fork`): a copy of the request's, whose collections — the actions
met, the notifications, the shared parts, the headers, the cookies, the
upload limits — are its own copies. What it added goes into the request
only when the walk in document order takes the zone (:func:`merge`): a
zone dropped because its parent covers it leaves no trace, and the
request ends up with what the sequential render gave it, in the same
order. The state registry is shared, and obtains a state under a lock
(``state/registry.py``).

What it does not change
-----------------------
The work of a zone, and so the memory: four zone trees live at once
instead of one after the other, for the time of the response. The pool
of threads that already ran each zone's body bounds how many run at
once.
"""

from __future__ import annotations

import copy
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import fields
from typing import Any

from bretzel.render.context import RenderContext

#: Zones whose nesting is remembered, for the whole app.
MAX_ZONES = 4096

#: The collections a zone keeps for itself while it renders apart, and
#: hands over when it is taken (:func:`merge`): every list, dict and set
#: of the context.
_OWN = tuple(
    f.name for f in fields(RenderContext)
    if f.default_factory in (list, dict, set)
)
#: Rendered into a fresh list by ``_render_one`` and restored: never
#: handed over.
_SCRATCH = frozenset({"root_children", "parent_stack", "pending_async_zones"})
#: The first one set wins, as when the zones rendered in turn: a later
#: zone found the part already shared (``render/shared_parts.py``).
_FIRST_WINS = frozenset({"shared_parts"})


class ZoneNesting:
    """Which zones each zone was seen to hold, learned from the responses.

    Owned by the application (``Bretzel.zone_nesting``)."""

    def __init__(self, max_zones: int = MAX_ZONES) -> None:
        self._inside: OrderedDict[str, frozenset[str]] = OrderedDict()
        self._max = max_zones

    def learn(self, zone_id: str, inside: Iterable[str]) -> None:
        """``zone_id`` holds the zones ``inside`` (itself left out)."""
        self._inside[zone_id] = frozenset(inside) - {zone_id}
        self._inside.move_to_end(zone_id)
        while len(self._inside) > self._max:
            self._inside.popitem(last=False)

    def parents_first(self, handles: list[Any]) -> list[Any]:
        """``handles`` reordered so that a zone known to hold another one of
        them comes before it; the rest keep their order (a stable sort on
        how many of them are known to hold each)."""
        ids = [h.id for h in handles]
        depth = {z: sum(1 for other in ids if other != z
                        and z in self._inside.get(other, frozenset()))
                 for z in ids}
        return sorted(handles, key=lambda h: depth[h.id])

    def apart(self, zone_ids: Iterable[str]) -> list[str]:
        """The zones of ``zone_ids`` to render side by side: those not seen
        inside another one of them — that one renders them, and the walk
        drops them. Empty when one of those is unknown (never seen: its
        nesting is not known), or when fewer than two remain — rendering in
        turn then costs nothing more."""
        queued = list(dict.fromkeys(zone_ids))
        held = {z: self._inside.get(z, frozenset()) for z in queued}
        nested = {z for z in queued for other in queued if other != z and z in held[other]}
        chosen = [z for z in queued if z not in nested]
        if any(z not in self._inside for z in chosen):
            return []
        return chosen if len(chosen) >= 2 else []


def fork(ctx: RenderContext) -> tuple[RenderContext, dict[str, Any]]:
    """A context for one zone rendered apart, and what each of its own
    collections held when it started (to know, on :func:`merge`, what it
    added)."""
    zone_ctx = copy.copy(ctx)
    before: dict[str, Any] = {}
    for name in _OWN:
        value = getattr(ctx, name)
        # A snapshot, not the request's collection: other zones merged in
        # before this one will have grown that one.
        before[name] = copy.copy(value)
        if name in _SCRATCH:
            setattr(zone_ctx, name, type(value)())
        else:
            setattr(zone_ctx, name, copy.copy(value))
    for f in fields(RenderContext):
        if f.name not in before:
            before[f.name] = getattr(ctx, f.name)
    return zone_ctx, before


def merge(ctx: RenderContext, zone_ctx: RenderContext, before: dict[str, Any]) -> None:
    """Hand what ``zone_ctx`` added over to the request's context, as if the
    zone had rendered in it."""
    for f in fields(RenderContext):
        name = f.name
        if name in _SCRATCH:
            continue
        mine, start = getattr(zone_ctx, name), before[name]
        if name not in _OWN:
            # A plain value the zone set (a title, a target): the last
            # zone to set one wins, as when they rendered in turn.
            if mine is not start and mine != start:
                setattr(ctx, name, mine)
            continue
        shared = getattr(ctx, name)
        if isinstance(mine, list):
            shared.extend(mine[len(start):])
        elif isinstance(mine, dict):
            for key, value in mine.items():
                if name in _FIRST_WINS:
                    shared.setdefault(key, value)
                elif key not in start or start[key] is not value:
                    shared[key] = value
        elif isinstance(mine, set):
            shared |= mine


__all__ = ["MAX_ZONES", "ZoneNesting", "fork", "merge"]
