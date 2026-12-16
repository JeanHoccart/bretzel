"""Default :class:`AnyWidget` theme.

The root is the module's ``el``: a block, so ``classes="w-full h-full"``
sizes it like any box. Nothing else — what the module draws inside is
its own, styled by its ``_css``.
"""

from __future__ import annotations

from typing import Any

ANYWIDGET_THEME: dict[str, Any] = {
    "slots": {
        "root": "block",
    },
}
