"""Default :class:`Banner` theme.

Full-width status strip — visually distinct from :class:`Alert`
(which is inline, rounded, padded). Banner spans edge-to-edge of
its parent so it reads as a page-level chrome announcement
(trial expiring, maintenance window, new feature toast).

Slots :
- ``root``      : the full-width strip
- ``icon`` : the leading icon wrapper
- ``content``   : the flex-1 column holding title + message
- ``title``     : optional bold headline
- ``message``   : the body text
- ``actions``   : the right-aligned action slot (button(s))
- ``close``     : the dismiss × button
"""

from __future__ import annotations

from typing import Any

BANNER_THEME: dict[str, Any] = {
    "slots": {
        # Full-width row — no border-radius, edge-to-edge by default
        # so the Banner looks anchored to its container. Apps that
        # want a rounded Banner inside a Card can override via
        # ``classes="rounded-box"``.
        # The vertical padding is the STEP's (``sizes``), not the slot's:
        # a ``py-3`` on the slot, beside the step's ``py-2`` / ``py-4`` on
        # the same element, would win at ``sm`` by Tailwind's sheet order.
        "root": (
            "relative flex items-center gap-3 w-full "
            "px-4 "
            "border-b-(length:--bz-stroke)"
        ),
        "icon": "shrink-0 self-start mt-0.5",
        "content": "flex-1 min-w-0 flex flex-col gap-0.5",
        "title": "font-medium leading-tight",
        "message": "leading-relaxed",
        "actions": "shrink-0 inline-flex items-center gap-2 ms-auto",
        "close": (
            # Its height comes from ``sizes``: that of the control a
            # banner's actions take at that step, so the × lines up with
            # the button beside it.
            "shrink-0 inline-flex items-center justify-center "
            "rounded-selector cursor-pointer "
            "outline-none focus-visible:ring-2 "
            "focus-visible:ring-(--bz-focus) "
            # ``/80`` at rest, full colour on hover — the same
            # pair Badge writes on its three close buttons. A
            # dismiss affordance is muted, never invisible.
            "text-(--bz-text-muted) hover:text-(--bz-text) "
            "hover:bg-(--bz-bg) "
            "transition-colors duration-150"
        ),
    },
    # Color-flavoured backgrounds — softer than Alert's so the banner
    # doesn't overwhelm the page chrome above it. A ``/8`` wash for
    # the wash and a hairline of the colour along its foot. The words take
    # the colour's TEXT step (the root carries the bridge of ``color=``):
    # the fill colour does not read on its own wash (1.8 for ``warning``).
    "variants": {
        "info":    {"root": "bg-info-wash border-info-edge text-(--bz-text)"},
        "success": {"root": "bg-success-wash border-success-edge text-(--bz-text)"},
        "warning": {"root": "bg-warning-wash border-warning-edge text-(--bz-text)"},
        "error":   {"root": "bg-error-wash border-error-edge text-(--bz-text)"},
        # Neutral / muted variants for generic info that doesn't need
        # a semantic flag.
        "muted":   {"root": "bg-tint border-line-strong text-text"},
        "primary": {"root": "bg-primary-wash border-primary-edge text-(--bz-text)"},
    },
    "sizes": {
        # ``close``: an ``xs`` / ``sm`` / ``md`` control's height.
        "sm": {"root": "py-2 text-xs", "title": "text-sm", "close": "size-7"},
        "md": {"root": "py-3 text-sm", "title": "text-base", "close": "size-8"},
        "lg": {"root": "py-4 text-base", "title": "text-lg", "close": "size-10"},
    },
    # An auto-icon per semantic colour (like Alert's ``color_icons``) —
    # in the theme so it is overridable through ``Theme(components=…)``,
    # not a frozen module constant. ``muted`` / ``primary`` have no
    # icon.
    "color_icons": {
        "info":    "info",
        "success": "check-circle-2",
        "warning": "alert-triangle",
        "error":   "octagon-alert",
    },
}
