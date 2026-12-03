"""Default :class:`Breadcrumb` theme.

A flat row of links separated by a chevron (or a custom marker).
The last item is rendered as plain text (current location, no link)
and gets a slightly stronger color to read as the "you are here"
landmark.

Slots :
- ``root``      : the ``<nav>`` flex row
- ``item``      : the clickable parents
- ``current``   : the last segment (rendered as ``<span>``)
- ``separator`` : the chevron / slash between items
"""

from __future__ import annotations

from typing import Any

BREADCRUMB_THEME: dict[str, Any] = {
    "slots": {
        "root": "flex items-center leading-none",
        # Items stay muted at rest (universal "non-active link" grey),
        # tinted to ``color=`` on hover. The focus ring picks up the
        # same color for consistency.
        "item": (
            "inline-flex items-center text-muted "
            "max-w-[12rem] truncate "
            "transition-colors duration-150 hover:text-(--bz-text) "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-(--bz-focus) focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-background rounded-selector"
        ),
        # Current segment ("you are here") tinted to ``color=`` so
        # the breadcrumb's trail accent matches the page / section
        # palette. Bold weight already makes it stand out as the
        # landmark ; the colour is the secondary signal.
        "current": (
            "inline-flex items-center "
            "text-(--bz-text) font-medium"
        ),
        "separator": "text-faint shrink-0",
    },
    # The text floor is ``text-xs``, so ``xs`` and ``sm``
    # share their text: ``xs`` is the TIGHTER one, as a button's ``xs``
    # is the shorter one. The gap rides with the size, on the row and
    # inside each segment (icon to label).
    # Written once per step and laid on the three slots that carry it:
    # ``compose_class(slot)`` poses each entry and merges the app's
    # ``slots=`` last, so ``slots={"item": "text-base"}`` wins. A string
    # row is the root's alone — glued by the render onto the segments, it
    # was out of the merge and the app's class lost.
    "sizes": {
        step: {"root": row, "item": row, "current": row}
        for step, row in (
            ("xs", "text-xs gap-1"),
            ("sm", "text-xs gap-1.5"),
            ("md", "text-sm gap-1.5"),
            ("lg", "text-base gap-1.5"),
            ("xl", "text-lg gap-1.5"),
        )
    },
}
