"""``ui.limit_each`` — client-side "first N" iteration.

Like :func:`ui.each`, but each item is wrapped in a ``bz-show`` that keeps
it visible only while its index is below ``limit``. Bumping a bound limit
(e.g. a "Show more" button — see :func:`ui.show_more`) reveals more rows
**in the browser**, no server round-trip.

    class Reveal(ClientState):
        count: int = field(default=5)

    r = Reveal()
    with ui.vstack(gap="xs"):
        for row in ui.limit_each(rows, limit=r.count):
            render_row(row)
    ui.button("Show more", on_click=r.count.increment(5))

``limit`` is a ``ClientBinding`` (reactive) or a plain ``int`` (fixed cap).
Each row carries ``bz-show="index < limit"``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Any

from bretzel.components.meta.iteration._window import shown_while, window_ref
from bretzel.state.scopes.client import ClientBinding


def limit_each(
    items: Iterable[Any],
    *,
    limit: ClientBinding | int,
    key: str | Callable[[Any], Any] | None = None,
) -> Iterator[Any]:
    """Iterate ``items``, showing only the first ``limit`` ones, in the
    browser.

    See the module docstring. ``limit`` is a ``ClientBinding`` (reactive)
    or an ``int`` (fixed cap).

    Args:
        items: The items to loop over.
        limit: How many items show: an ``int``, or a ``ClientState`` field
            a button can raise to show more without a request.
        key: The attribute or dict key, or a function of the item, that
            identifies each item. Without it, its ``id`` or ``pk``, else
            its value or its position.
    """
    lref = window_ref(limit)
    yield from shown_while(items, key, lambda index, _: f"{index} < {lref}")
