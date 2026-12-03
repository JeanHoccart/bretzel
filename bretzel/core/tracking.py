"""Observer-pattern reactivity engine.

The trio :py:meth:`DependencyTracker.track_access`,
:py:meth:`~DependencyTracker.notify_change` and
:py:meth:`~DependencyTracker.observing` powers ``@computed`` properties,
auto re-render on state mutation, and any other "this depends on that"
relationship the framework needs.

Async-only by design : isolation between concurrent requests is provided
by :class:`~contextvars.ContextVar`, which propagates through ``await``
points but stops at thread boundaries.
"""

from __future__ import annotations

import weakref
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from typing import Protocol


class Observer(Protocol):
    """Anything that can be invalidated when one of its dependencies changes.

    Implementations must be hashable (used as set members) and should make
    :py:meth:`invalidate` idempotent — multiple calls before re-evaluation
    must not double-count work.
    """

    def invalidate(self) -> None: ...


class CircularDependencyError(RuntimeError):
    """Raised when an observer is detected at two levels of the eval stack."""


class Reads:
    """What one :meth:`DependencyTracker.recording` block read.

    ``fields`` maps each state class obtained or read to the field names
    read through their descriptor ; ``whole`` holds the classes read in
    one go (a bulk read, ``@reads``), which count as every field.
    ``owner`` is whoever the reads are for — a zone being rendered.
    """

    __slots__ = ("fields", "owner", "whole")

    def __init__(self, owner: object = None) -> None:
        self.fields: dict[type, set[str]] = {}
        self.whole: set[type] = set()
        self.owner = owner


class DependencyTracker:
    """Coordinates dependency registration and invalidation.

    The dependency map lives as long as its sources: ``id(source)`` →
    ``field → observers``, and the entry leaves with the source (a weak
    reference's callback): a state instance lives one request, and its
    observers go with it. :class:`~contextvars.ContextVar` scopes the "currently recording"
    observer per async task.
    """

    __slots__ = ("_current", "_deps", "_reads", "_stack", "_tracking_enabled")

    def __init__(self) -> None:
        self._deps: dict[int, dict[str, set[Observer]]] = {}
        self._current: ContextVar[Observer | None] = ContextVar(
            "bretzel_tracker_current", default=None
        )
        self._reads: ContextVar[Reads | None] = ContextVar(
            "bretzel_tracker_reads", default=None
        )
        self._stack: ContextVar[tuple[Observer, ...]] = ContextVar(
            "bretzel_tracker_stack", default=()
        )
        self._tracking_enabled: ContextVar[bool] = ContextVar(
            "bretzel_tracker_enabled", default=True
        )

    # ── Recording side ───────────────────────────────────────────────────

    def track_access(self, source: object, key: str) -> None:
        """Register the active observer as dependent on ``(source, key)``,
        and note the read in the active :meth:`recording`, if any.

        No-op if neither is active or if tracking has been suspended via
        :py:meth:`untracked`.
        """
        if not self._tracking_enabled.get():
            return
        reads = self._reads.get()
        if reads is not None:
            names = reads.fields.get(type(source))
            if names is None:
                reads.fields[type(source)] = {key}
            else:
                names.add(key)
        observer = self._current.get()
        if observer is None:
            return
        sid = id(source)
        fields = self._deps.get(sid)
        if fields is None:
            fields = self._deps[sid] = {}
            # The entry leaves with its source; ``finalize`` keeps itself alive.
            with suppress(TypeError):  # a source with no weak reference
                weakref.finalize(source, self._deps.pop, sid, None)
        observers = fields.get(key)
        if observers is None:
            observers = fields[key] = set()
        observers.add(observer)

    def note_obtained(self, state_cls: type) -> None:
        """Record that ``state_cls`` was obtained inside a :meth:`recording`
        block. Called by ``MyState()`` itself, so a zone follows every
        state it reaches, directly or through any helper — by the fields
        it then reads, or whole if it reads none through a descriptor."""
        reads = self._reads.get()
        if reads is not None:
            reads.fields.setdefault(state_cls, set())

    def note_whole(self, state_cls: type) -> None:
        """Record that every field of ``state_cls`` was read at once — a
        read that does not go through the descriptors (``to_dict()``,
        ``errors``) or a ``@reads``."""
        reads = self._reads.get()
        if reads is not None:
            reads.whole.add(state_cls)

    def replay(self, recorded: Reads) -> None:
        """Add a recording made earlier to the active one — what a
        ``@computed`` served from its cache read when it was computed."""
        reads = self._reads.get()
        if reads is None:
            return
        for cls, names in recorded.fields.items():
            mine = reads.fields.get(cls)
            if mine is None:
                reads.fields[cls] = set(names)
            else:
                mine |= names
        reads.whole |= recorded.whole

    def recording_owner(self) -> object:
        """Whose reads are being recorded right now — ``None`` if nobody's."""
        reads = self._reads.get()
        return None if reads is None else reads.owner

    @contextmanager
    def recording(self, owner: object = None) -> Iterator[Reads]:
        """Collect what is read within the block: classes obtained, fields
        read through their descriptor, classes read whole.

        Separate from :meth:`observing`: nothing lands in ``_deps``, which
        is keyed by ``id()`` and would keep one entry per rendered
        instance forever. A nested block records for itself only — what a
        nested zone reads belongs to it.
        """
        reads = Reads(owner)
        token = self._reads.set(reads)
        try:
            yield reads
        finally:
            self._reads.reset(token)

    # ── Notification side ────────────────────────────────────────────────

    def notify_change(self, source: object, key: str) -> None:
        """Invalidate every observer that registered against ``(source, key)``.

        The dependency set is **cleared** as part of the call : invalidated
        observers are expected to re-record their dependencies on next
        evaluation. This means a single notification can never cause the
        same observer to be invalidated twice for the same key.
        """
        fields = self._deps.get(id(source))
        observers = fields.pop(key, None) if fields else None
        if not observers:
            return
        # Snapshot to a list — invalidation callbacks may mutate the map.
        for observer in list(observers):
            observer.invalidate()

    # ── Scope management ─────────────────────────────────────────────────

    @contextmanager
    def observing(self, observer: Observer) -> Iterator[None]:
        """Bind ``observer`` as the recipient of any ``track_access`` made
        within the ``with`` block.

        Nested ``observing`` calls compose : on exit, the previous observer
        (if any) is restored. The active stack is also tracked so that
        :py:meth:`cycle_check` can detect re-entrancy.
        """
        current_token = self._current.set(observer)
        stack_token = self._stack.set((*self._stack.get(), observer))
        try:
            yield
        finally:
            self._stack.reset(stack_token)
            self._current.reset(current_token)

    @contextmanager
    def untracked(self) -> Iterator[None]:
        """Suspend dependency recording for the duration of the block.

        ``track_access`` becomes a no-op ; ``notify_change`` is **not**
        affected (it must always reach observers regardless of who is
        observing).
        """
        token = self._tracking_enabled.set(False)
        try:
            yield
        finally:
            self._tracking_enabled.reset(token)

    def cycle_check(self, observer: Observer) -> None:
        """Raise :class:`CircularDependencyError` if ``observer`` is already
        present on the active evaluation stack.

        Call this at the entry of an evaluator (e.g., the ``@computed``
        getter) before opening an :py:meth:`observing` scope, so that
        mutual recursion is detected before infinite loop.
        """
        if observer in self._stack.get():
            raise CircularDependencyError(
                f"Circular dependency detected on {observer!r} : "
                "the observer is already on the evaluation stack."
            )

    # ── Introspection (for tests / debug) ────────────────────────────────

    def has_dependents(self, source: object, key: str) -> bool:
        """True iff at least one observer is currently registered against
        ``(source, key)``."""
        return bool(self._deps.get(id(source), {}).get(key))

    def observer_count(self) -> int:
        """Every observer registered, all sources together (tests / debug)."""
        return sum(len(o) for fields in self._deps.values() for o in fields.values())


# Module-level singleton. Per-task isolation is guaranteed by ContextVar.
TRACKER = DependencyTracker()
