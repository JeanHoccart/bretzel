"""``ui.each`` — keyed iteration generator (the base of the *_each family).

Iterate items while pushing a stable per-item key onto the render context's
key stack, so components created in the loop body get stable identity (and
survive idiomorph reorders). ``filter_each`` / ``paginate_each`` /
``limit_each`` build on this.

The key-stack machinery itself — ``_KEY_STACK`` / ``current_iteration_key``
/ ``item_identity`` — lives in :mod:`bretzel.render.iteration` : it's a
render-layer primitive the component base reads for identity, so it stays
below this package in the DAG. ``each`` is just one consumer of it, like
the reactive wrappers sitting next to it here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Any

from bretzel.render.iteration import item_identity, key_segment


def each(
    items: Iterable[Any],
    key: str | Callable[[Any], Any] | None = None,
) -> Iterator[Any]:
    """Loop over items, giving what each turn builds a stable identity, so
    a redraw that reorders the list keeps each item's components.

    Args:
        items: The items to loop over.
        key: The attribute or dict key, or a function of the item, that
            identifies each item. Without it, its ``id``, ``pk`` or
            ``["id"]``, the value itself for a number or a string, else
            its position.
    """
    # ``debug=True`` only when a render context is active and asked for it.
    # Lazy import avoids a circular import at module load time.
    from bretzel.render.context import maybe_current_context

    ctx = maybe_current_context()
    debug = bool(ctx and getattr(ctx.app, "debug", False))

    for index, item in enumerate(items):
        with key_segment(*item_identity(item, key, index, debug=debug)):
            yield item
