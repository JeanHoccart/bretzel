"""``@background`` — fire-and-forget after-response work.

Wraps Starlette's :class:`BackgroundTasks` with a tiny typed handle. A
handler calls ``my_task.schedule(**kwargs)`` and the task runs **after**
the current request's HTTP response has shipped. Starlette awaits async
functions and runs synchronous functions in its threadpool.

The current request's :class:`BackgroundTasks` is exposed through a
request-scoped :class:`~contextvars.ContextVar` that the action route
binds for the duration of handler dispatch (:func:`bind_background_tasks`)
— no global mutable state, the queue is per-request like the state
registry. Out-of-context ``schedule`` raises
:class:`BackgroundContextError`, pointing at the direct-await escape for
contexts with no live request (cron, startup hooks, external workers).

A task is a request of its own for the typed state: it runs in a FRESH
registry (the request's was committed with the response). A
``@writes(TOPIC)`` reaches the screens as soon as it returns, so a
streamed answer shows as it goes; a state field the task writes is
diffed, saved and broadcast when the task returns, as an action's would
be. The tab that
scheduled it is NOT excluded: its response left before the task wrote.
Before, the writes landed in the request's committed registry
and were lost without a word — a chat stayed on « thinking… » until a
reload, and two apps rang every topic from a ``ui.interval`` to see them.

What this is **not**: not a job queue with retries / persistence, not
scheduled / periodic by itself. It is best-effort after-response work
(emails, analytics, cache warmup, an assistant's answer). A raising task
is logged by Starlette but never crashes the worker — the response
already shipped — and its state writes are dropped, as a failed action's
are.

"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from starlette.background import BackgroundTasks

from bretzel.core import call_without_blocking
from bretzel.render.context import maybe_current_context
from bretzel.render.decorators.refreshable import after_the_response, commit_then_broadcast
from bretzel.state.registry import StateRegistry, current_registry, use_registry
from bretzel.state.topic import Topic, ring_through

# Per-request background queue. ``None`` outside a request → ``schedule``
# raises rather than silently dropping the task.
_CURRENT: ContextVar[BackgroundTasks | None] = ContextVar(
    "bretzel_current_background", default=None
)


class BackgroundContextError(RuntimeError):
    """Raised when ``.schedule()`` runs with no live request bound."""


@contextmanager
def bind_background_tasks(tasks: BackgroundTasks) -> Iterator[None]:
    """Bind ``tasks`` as the current request's background queue.

    Called by the action route around handler dispatch ; the bound
    queue is attached to the response so Starlette drains it after the
    body is sent.
    """
    token = _CURRENT.set(tasks)
    try:
        yield
    finally:
        _CURRENT.reset(token)


class BackgroundHandle:
    """Returned by :func:`background`. ``.schedule(**kwargs)`` enqueues the
    wrapped function onto the current request's background queue ; calling
    the handle directly (``await handle(**kwargs)``) just runs the
    function — the escape for contexts with no request."""

    def __init__(self, fn: Callable[..., Any]) -> None:
        self.fn = fn
        self.__name__ = getattr(fn, "__name__", "background_task")
        self.__qualname__ = getattr(fn, "__qualname__", self.__name__)
        self.__doc__ = fn.__doc__

    def schedule(self, **kwargs: Any) -> None:
        """Enqueue this task on the current request.

        Must run inside a request (an ``on_click`` handler). Out of
        context raises :class:`BackgroundContextError`.
        """
        tasks = _CURRENT.get()
        if tasks is None:
            raise BackgroundContextError(
                f"{self.__qualname__}.schedule() needs a live request — "
                "call it from inside an action / on_click handler. Outside "
                "a request (cron, startup, external worker) await the "
                f"function directly: await {self.__qualname__}(**kwargs)."
            )
        tasks.add_task(_as_its_own_request, self.fn, kwargs, _task_origin())

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Direct invocation — runs the wrapped function as-is."""
        return self.fn(*args, **kwargs)


@dataclass(frozen=True)
class _Audience:
    """Who hears what a task wrote: the app (its zones, its broker) and the
    visitor — what ``broadcast_changes`` reads of a request. No tab is
    excluded and nothing is deferred: the scheduling tab's response left
    before the task wrote, and the broadcast follows the commit."""

    app: Any
    session_id: str
    user_id: str | None
    tab_id: str = ""
    deferred_broadcasts: None = None


def _task_origin() -> tuple[StateRegistry, _Audience] | None:
    """A fork of the scheduling request's registry and its audience —
    taken NOW, while the request is live."""
    registry, ctx = current_registry(), maybe_current_context()
    if registry is None or ctx is None:
        return None
    return registry.fork(), _Audience(ctx.app, ctx.session_id, ctx.user_id)


async def _as_its_own_request(fn: Callable[..., Any], kwargs: dict[str, Any],
                              origin: tuple[StateRegistry, _Audience] | None) -> None:
    """Run ``fn``, then save and broadcast what it wrote — the action
    pipeline's tail, without a response to fill."""
    if origin is None:
        with after_the_response():
            await call_without_blocking(fn, **kwargs)
        return
    registry, audience = origin
    loop = asyncio.get_running_loop()
    pending: set[asyncio.Task[None]] = set()
    with (use_registry(registry), after_the_response(),
          ring_through(_ring_now(registry, audience, loop, pending))):
        await call_without_blocking(fn, **kwargs)
        if pending:
            await asyncio.gather(*pending)
        await commit_then_broadcast(registry, audience)


def _ring_now(registry: StateRegistry, audience: _Audience, loop: asyncio.AbstractEventLoop,
              pending: set[asyncio.Task[None]]) -> Callable[[Topic], None]:
    """A ``@writes`` in a task reaches the screens as soon as it returns.

    The task's own registry is saved when the task ends — an answer
    streamed by a ``progress()`` written every half second stayed frozen
    until then (Kairos). Each ring is therefore saved and broadcast on its
    own, in a fork of its own: the revision is additive, so nothing is
    counted twice. From a worker thread it waits for the store (the next
    write then finds this one saved); on the loop it cannot wait, so it is
    scheduled, and the task's end waits for it.
    """
    async def publish(topic: Topic) -> None:
        fresh = registry.fork()
        with use_registry(fresh), ring_through(None):
            revision = await topic._revision.load()
            revision.rev += 1
            await commit_then_broadcast(fresh, audience)

    def ring(topic: Topic) -> None:
        try:
            on_loop = asyncio.get_running_loop() is loop
        except RuntimeError:
            on_loop = False
        if on_loop:
            task = loop.create_task(publish(topic))
            pending.add(task)
            task.add_done_callback(pending.discard)
        else:
            asyncio.run_coroutine_threadsafe(publish(topic), loop).result()

    return ring


def background(fn: Callable[..., Any]) -> BackgroundHandle:
    """Run slow work after the answer is sent, so that nobody waits for
    it.

    Usage ::

        from bretzel import background

        @background
        async def send_welcome_email(user_id: str):
            await email_client.send(...)

        def signup_handler():
            user = save_to_db(...)
            send_welcome_email.schedule(user_id=user.id)
            # returns immediately ; the email runs after the response ships.
    """
    return BackgroundHandle(fn)
