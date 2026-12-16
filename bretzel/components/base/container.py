"""Hiding by the room an element HAS, not by the screen.

The server knows the screen (``Screen``), not the width a component ends
up with: a chart's plot is a percentage of its container, a list narrows
when a panel opens beside it. What has to give way to that width is said
with a container query — the element hides itself, in the browser, with
no request and no state read. ``Screen`` stays the way to choose a
structure (a sidebar or a top bar); this is for a part that no longer
fits where it stands (a chart label, a table column).

The classes are WRITTEN OUT: the Tailwind compiler reads the source, and
an assembled ``@max-[{w}px]:hidden`` would exist in dev only.
"""

from __future__ import annotations

#: The container widths, in px, under which an element may hide, with
#: their class, narrowest first. The element's container carries the
#: ``@container`` class.
HIDDEN_BELOW: dict[int, str] = {
    240: "@max-[240px]:hidden",
    320: "@max-[320px]:hidden",
    400: "@max-[400px]:hidden",
    480: "@max-[480px]:hidden",
    560: "@max-[560px]:hidden",
    640: "@max-[640px]:hidden",
    768: "@max-[768px]:hidden",
    896: "@max-[896px]:hidden",
    1024: "@max-[1024px]:hidden",
    1280: "@max-[1280px]:hidden",
    1536: "@max-[1536px]:hidden",
}
