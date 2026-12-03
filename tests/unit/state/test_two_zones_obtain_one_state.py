"""Two zones rendered side by side obtain one instance of a state, not two.

The zones of one response may render side by side, in two threads, on
one registry (``render/parallel_zones.py``). Without a lock, both find no
instance, both build one, and the second registered replaces the first —
what the first zone wrote in its own is lost at the commit. The registry
obtains a state for the first time under a lock (``StateRegistry.obtaining``).
"""

from __future__ import annotations

import threading
import time

from bretzel.state import SessionState, field
from bretzel.state.persistence.memory import MemoryBackend
from bretzel.state.registry import StateRegistry, use_registry


class Basket(SessionState):
    items: int = field(default=0)


def _obtained_by_two_threads(registry: StateRegistry) -> list[object]:
    real = registry.try_sync_resolve

    def slow(cls, key):  # widen the window between "not cached" and "registered"
        time.sleep(0.05)
        return real(cls, key)

    registry.try_sync_resolve = slow  # type: ignore[method-assign]
    got: list[object] = []
    start = threading.Barrier(2)

    def zone() -> None:
        with use_registry(registry):
            start.wait()
            got.append(Basket())

    threads = [threading.Thread(target=zone) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return got


def test_two_threads_get_the_same_instance() -> None:
    registry = StateRegistry(MemoryBackend(), session_id="s1")
    first, second = _obtained_by_two_threads(registry)
    assert first is second
    assert registry.obtained_count() == 1


def test_without_the_lock_they_would_not(monkeypatch) -> None:
    """The proof that the test above bites: with a lock that locks nothing,
    the two threads build one instance each."""
    import contextlib

    registry = StateRegistry(MemoryBackend(), session_id="s1")
    monkeypatch.setattr(registry, "obtaining", contextlib.nullcontext)
    first, second = _obtained_by_two_threads(registry)
    assert first is not second
