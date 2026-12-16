"""Default :class:`Mark` theme.

The highlight is the warning colour's MARK step (``bg-warning-mark``): a
generated step dosed per mode by the ink — as much of the colour as
keeps the text at 7:1 and the muted text at 4.5:1 on it, between the
wash and the border (``bridges._MARK_INK``). The wash, measured for a
tinted panel, read as nothing behind a word on a dark page.
``text-inherit`` keeps the parent's ink — the browser's own ``<mark>``
paints black text, which disappears on a dark page. ``w-fit`` is a
no-op inside a line (an inline box has no width) and keeps a mark set
alone in a stack from stretching into a bar.
"""

from __future__ import annotations

from typing import Any

MARK_THEME: dict[str, Any] = {
    "slots": {
        "root": "w-fit rounded-selector bg-warning-mark text-inherit",
    },
}
