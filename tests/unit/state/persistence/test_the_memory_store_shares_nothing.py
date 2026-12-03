"""The memory store — the default one — shares nothing with a request.

It kept the objects a request handed over and gave them back to the next:
a nested edit wrote into the stored row before any commit, so an action
that raised kept it (« CART Ax99 » on memory, « CART Ax1 » on SQLite); a
value read during a render, a ``_BoundStr`` holding the state instance
that read it, went to another session as that object. It now keeps JSON
text, as SQLite and Redis do.
"""

from __future__ import annotations

import pytest

from bretzel.state import SessionState, field
from bretzel.state.persistence.memory import MemoryBackend
from bretzel.state.registry import StateRegistry
from bretzel.state.scopes.server import _BoundStr


class Cart(SessionState):
    items: list[dict] = field(default_factory=list)


def _filled(backend: MemoryBackend) -> StateRegistry:
    registry = StateRegistry(backend=backend, session_id="s1")
    cart = Cart()
    registry.register(cart)
    cart.items = [{"sku": "A", "qty": 1}]
    return registry


async def _committed(backend: MemoryBackend) -> None:
    await _filled(backend).commit()


@pytest.mark.anyio
async def test_a_nested_edit_of_a_failed_action_is_not_kept() -> None:
    backend = MemoryBackend()
    await _committed(backend)
    row = await backend.load("session", next(iter(backend._data)).split(":", 1)[1])
    row_before = repr(row)
    # A request reads the row and edits it in place, then fails: no save.
    row["items"][0]["qty"] = 99
    again = await backend.load("session", next(iter(backend._data)).split(":", 1)[1])
    assert repr(again) == row_before, f"the store kept an edit nobody saved: {again!r}"


@pytest.mark.anyio
async def test_a_value_stamped_by_a_render_comes_back_as_a_plain_string() -> None:
    backend = MemoryBackend()
    stamped = _BoundStr("Draft title", "title", owner=object())
    await backend.save("app", "Shared:default", {"last": stamped})
    row = await backend.load("app", "Shared:default")
    assert row == {"last": "Draft title"}
    assert type(row["last"]) is str, f"another session gets {type(row['last']).__name__}"
