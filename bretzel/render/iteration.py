"""Iteration key context — the stable-key stack consumed by components.

Used in place of a bare ``for`` whenever a loop produces components that hold
client state (popovers, tabs, dropdowns, dialogs…). :func:`each` pushes a
stable key onto the render context's iteration stack ; components created
inside the loop pick this key up automatically and use it as their stable
identifier.

Without a stable key, an item inserted at position 0 would shift every
following item's positional ID by one. Idiomorph then sees them as "moved"
nodes, tears them down, and remounts them — which destroys their ``bz-data``
scope and any UI state they were holding (open menus, active tabs, focus,
in-flight animations).

"""

from __future__ import annotations

import hashlib
import re
import warnings
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

# ───────────────────────────────────────────────────────────────────────────
# Iteration key stack — context-var, supports nesting
# ───────────────────────────────────────────────────────────────────────────


# A stack rather than a single value : nested ``each(...)`` calls compose
# (e.g. categories → items inside each category). The "effective" key
# exposed to components is the joined stack — so child IDs encode the
# outer iteration's identity too. Without that, an item inside category X
# at position 0 collides with the same-positioned item inside category Y.
_KEY_STACK: ContextVar[tuple[str, ...]] = ContextVar(
    "bretzel_each_key_stack", default=()
)

#: The key of the innermost item, as the app knows it — what a move handler
#: receives. The stack above holds the DOM ids made from the keys.
_ITEM_KEY: ContextVar[str] = ContextVar("bretzel_each_item_key", default="")


def current_iteration_value() -> str:
    """The key of the item being built, as the app wrote it; ``""`` outside
    any loop. ``current_iteration_key()`` is an id made from it: joined with
    the loops around, and hashed for a text or a key holding a space."""
    return _ITEM_KEY.get()


def current_iteration_key() -> str | None:
    """Return the joined iteration key (or ``None`` outside any ``each`` loop).

    Components consult this when their own ``key=`` kwarg is absent — that
    way a developer who just writes ``ui.popover(...)`` inside ``each``
    still gets stable identity for free.
    """
    stack = _KEY_STACK.get()
    if not stack:
        return None
    # ``_`` separator avoids collisions with single-segment keys that
    # happen to contain dots, slashes, etc.
    return "_".join(stack)


def iteration_key_for(key: Any) -> str:
    """The joined key an ``each`` loop running here would give the item
    keyed ``key`` — the id of a row that is not in the list any more."""
    return "_".join((*_KEY_STACK.get(), _id_segment(str(key))))


@contextmanager
def key_segment(segment: str, item_key: str | None = None) -> Iterator[None]:
    """Push an identity segment onto the stack, outside any loop.

    ``each`` pushes an ELEMENT's key; this helper pushes a CONTAINER's.
    It is the same composition, applied one notch higher, and for the
    reason this module already states: "without it, an element at
    position 0 of category X collides with the one of category Y".

    Without it, two ``ui.table`` showing the same rows would give their
    cells IDENTICAL identities. A component born inside a
    cell's ``render=`` has no parent on the stack (it is built during the
    render, outside any ``with``), so its id is
    ``root_<kind>_<row key>`` — and two tables on the same data repeat
    exactly the same sequence.

    It matters because ``bz-id`` is the key of TWO mechanisms: the one
    idiomorph pairs nodes with after a swap, and the one
    ``scope.absorb`` finds a client scope with. Several candidates for one
    target mean a menu opening instead of another and a subtree replaced
    instead of merged.

    ``item_key``: the key itself, when the segment is an item's
    (:func:`current_iteration_value`).
    """
    previous = _KEY_STACK.get()
    token = _KEY_STACK.set((*previous, segment))
    held = _ITEM_KEY.set(item_key) if item_key is not None else None
    try:
        yield
    finally:
        _KEY_STACK.reset(token)
        if held is not None:
            _ITEM_KEY.reset(held)


# ───────────────────────────────────────────────────────────────────────────
# Key extraction — the v1 cascade, preserved
# ───────────────────────────────────────────────────────────────────────────


#: What a key may keep as it is. A DOM id holds no whitespace, and the
#: zone diff names the children it keeps in a space-separated list
#: (``<bz-at list="#a #b n">``): a row keyed by a name holding a space
#: would split in two there, and its patch would miss.
_SAFE_SEGMENT = re.compile(r"[\w.:-]+")


def _id_segment(key: str) -> str:
    """``key`` as a piece of DOM id: itself when it is one already — an
    integer, a code, a slug keep the id they always had —, else a digest
    of it, stable across processes like the one of rule 5 below."""
    if _SAFE_SEGMENT.fullmatch(key):
        return key
    return "k" + hashlib.blake2b(key.encode(), digest_size=8).hexdigest()


def _of_key(key: Any) -> tuple[str, str]:
    text = str(key)
    return _id_segment(text), text


def item_identity(
    item: Any,
    key_arg: str | Callable[[Any], Any] | None,
    fallback_index: int,
    *,
    debug: bool = False,
) -> tuple[str, str]:
    """``(segment, key)`` of ``item``: a stable piece of DOM id, and the key
    it is made from as text — what a handler receives.

    Cascade :

    1. Explicit ``key_arg`` — callable applied to the item, or attribute /
       dict-key name to look up.
    2. ``item.id`` — the most common ORM convention.
    3. ``item.pk`` — Django / SQLAlchemy primary key.
    4. ``item["id"]`` if ``item`` is a mapping.
    5. Hashable primitives: an ``int`` / ``bool`` gives its number,
       a ``str`` / ``tuple`` a digest of its ``repr``.
    6. Positional fallback — the loop index. Emits a warning in debug mode
       so the developer notices and supplies an explicit key when needed.

    The segment is a valid piece of DOM id (:func:`_id_segment`), so it can
    be embedded in an id without further escaping.
    """
    # 1. Explicit key argument
    if key_arg is not None:
        if callable(key_arg):
            return _of_key(key_arg(item))
        if isinstance(item, dict):
            return _of_key(item[key_arg])
        return _of_key(getattr(item, key_arg))

    # 2-3. Conventional attributes
    for attr in ("id", "pk"):
        if hasattr(item, attr):
            return _of_key(getattr(item, attr))

    # 4. Dict with "id" key
    if isinstance(item, dict) and "id" in item:
        return _of_key(item["id"])

    # 5. Hashable primitive. ``hash()`` is NOT stable for a ``str`` (nor a
    # ``tuple`` holding one): Python salts it per process
    # (``PYTHONHASHSEED``), so the same list rendered after a restart, or
    # by another worker, would get other DOM ids, and a partial from one
    # worker would no longer morph onto the page another one rendered. An
    # ``int`` is written as it is: ``hash(-1)`` is ``hash(-2)``.
    if isinstance(item, (int, bool)):
        return str(int(item)), str(item)
    if isinstance(item, (str, tuple)):
        return hashlib.blake2b(repr(item).encode(), digest_size=8).hexdigest(), str(item)

    # 6. Positional fallback — last resort. Warn so the dev catches it
    # before a bug report rolls in about disappearing menu state.
    if debug:
        warnings.warn(
            f"each(): no stable key found for item of type "
            f"{type(item).__name__}, falling back to positional "
            f"(index={fallback_index}). Pass key=... explicitly if this "
            "list can be reordered or mutated.",
            RuntimeWarning,
            stacklevel=4,  # surface in the user's loop, not deep in this helper
        )
    return str(fallback_index), str(fallback_index)
