"""Default :class:`Spacer` theme — one class: take what the line leaves."""

from __future__ import annotations

from typing import Any

SPACER_THEME: dict[str, Any] = {
    "slots": {
        # ``flex-1``: grow from a zero basis, so the spacer takes exactly
        # the room its siblings leave on the main axis — a row's width, a
        # column's height — and nothing when there is none.
        "root": "flex-1",
    },
}
