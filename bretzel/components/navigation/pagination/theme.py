"""Default :class:`Pagination` theme.

The visual language — rounded squares, subtle hover, the active page in
the colour's solid fill, at the size of its neighbours.

Slots :
- ``root``     : the ``<nav>`` flex container, items + ellipsis spaced
- ``item``     : the page-number / prev / next buttons
- ``active``   : extra classes layered on the currently-selected page
- ``ellipsis`` : the "…" pseudo-buttons (non-interactive)
- ``nav``      : the prev / next chevron buttons (extra padding)

Per-size dicts carry one entry per slot that needs its own dimension —
``item`` and ``nav``. **Not** ``ellipsis``: that layer is composed ON TOP
of ``item``, which already carries the size.

⚠️ The ``active`` / ``ellipsis`` layers must NEVER repeat a token of
``item``. They leave as ``bz-class`` on the same ``<button>`` as the
static layer, and the runtime only removes what the expression stops
producing: a shared token is removed from the static ``class=`` at the
same time. ``ellipsis`` re-declared ``flex items-center justify-center``
+ ``w-10 text-sm`` — the button that stopped being an ellipsis collapsed
from 40 px to 8 px, its height intact. The runtime now protects its
baseline (``directives.js``), and
``test_bz_class_never_repeats_static_tokens`` keeps the rule on the theme
side.
"""

from __future__ import annotations

from typing import Any

PAGINATION_THEME: dict[str, Any] = {
    "slots": {
        "root": (
            "flex items-center justify-center gap-1.5 select-none"
        ),
        # One line: the box is a fixed square, and its text is written
        # by the client (``bz-text``).
        "item": (
            "flex items-center justify-center whitespace-nowrap rounded-field font-medium "
            "transition duration-200 ease-out cursor-pointer "
            "not-disabled:hover:bg-hover not-disabled:active:scale-95 "
            "focus-visible:ring-2 focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-background "
            "focus-visible:ring-(--bz-focus) "
            "disabled:opacity-50 disabled:cursor-not-allowed"
        ),
        # The ``!``: this layer arrives by ``bz-class``, in the browser,
        # over ``item``'s ``not-disabled:hover:bg-text/5`` — the server's
        # class merge never sees the two together.
        "active": (
            "bg-(--bz-solid) text-(--bz-on-solid) z-10 "
            "not-disabled:hover:!bg-(--bz-solid-hover)"
        ),
        # Composed on top of ``item``: no flex/centring and no size here.
        "ellipsis": "text-muted pointer-events-none",
        "nav": "text-faint not-disabled:hover:text-(--bz-text)",
    },
    "sizes": {
        "xs": {
            "item": "w-7 h-7 text-xs",
            "nav": "p-1",
        },
        "sm": {
            "item": "w-8 h-8 text-sm",
            "nav": "p-1.5",
        },
        "md": {
            "item": "w-10 h-10 text-sm",
            "nav": "p-2",
        },
        "lg": {
            "item": "w-12 h-12 text-base",
            "nav": "p-2.5",
        },
        "xl": {
            "item": "w-14 h-14 text-lg",
            "nav": "p-3",
        },
    },
}
