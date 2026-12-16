"""SSE broker — per-session message queues + state subscription tracking.

The broker is the single point through which ``_publish_broadcast`` → ``broker.publish``
fans out a "state X is dirty" signal to every browser tab currently
viewing a zone that subscribed to X. Two responsibilities:

1. **Subscription bookkeeping** — at render time, each refreshable
   zone that read a session, user or app state (a ``Topic`` included)
   records the request's session_id against that state's
   ``State.__module__::State.__qualname__`` identifier. Re-renders
   refresh the bookkeeping; idle sessions age out via TTL.

   ⚠️ There is **only one** way to subscribe: reading the state in a
   refreshable zone. Nothing is declared.

2. **Event dispatch** — :meth:`publish` walks the subscribers for the
   target State and pushes a tiny ``state-dirty`` SSE event onto each
   one's queue. The HTTP route ``/_bretzel/sse`` drains the queue and
   formats it into the wire format the browser's ``EventSource``
   expects. The **payload is empty**: the runtime, on receiving the
   event, fires an HTTP GET against ``/_bretzel/refetch/<zone>``
   to re-render the zone in the **client's own RenderContext** — auth
   cookies and everything else come along naturally. No data ever
   travels through the SSE pipe except the State identifier.

**Scaling.** Two implementations behind the :class:`SSEBroker` protocol:
the in-process :class:`MemoryBroker` (single process — subscriber state
lives on the worker that rendered the page) and the :class:`RedisBroker`,
which fans the ``state-dirty`` signal across workers over a Redis Pub/Sub
channel. The lifecycle picks the Redis-backed one whenever ``state_url``
is a Redis URL (``server/lifecycle.py``), so **realtime works across
``workers>1`` and across replicas**.
Otherwise you get the single-process broker — fine for single-worker
deployments (the config already demands a Redis ``state_url`` when
``workers>1``).

**One stream per browser, not per tab.** The tabs of one browser share a
single stream (``index.js``, ``ensureSse``): HTTP/1.1 gives a browser six
connections per host, and a stream per tab held all six from the sixth
tab on — every navigation then waited for one to free. So a connection
is a BROWSER's, and the tab that has just written cannot be skipped here:
its signal is MARKED with its tab id, for its own session's stream only,
and that tab drops its own echo (cf. :meth:`MemoryBroker.publish`).

**Backpressure.** Each connection's queue is bounded
(:data:`_MAX_QUEUE_CHUNKS`, drop-oldest) and each session is capped to
:data:`_MAX_CONNS_PER_SESSION` tabs (oldest evicted) so a slow consumer
or a tab-spamming client can't pin unbounded memory. NOT yet bounded:
the GLOBAL connection/session count — a genuine flood still needs a
front-door limit (tracked separately).

"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any, Protocol, runtime_checkable

from bretzel.runtime.protocol import SSE_EVENT_STATE_DIRTY

_log = logging.getLogger("bretzel.sse")

# Heartbeat cadence — 20s matches what most reverse proxies (nginx,
# Cloudflare) tolerate before timing out an idle SSE connection. Tune
# down if your stack is more aggressive.
_HEARTBEAT_INTERVAL_SECONDS = 20.0

# How long an idle session-subscription survives before the broker
# drops it. Anything beyond this is presumed disconnected (browser
# closed without firing ``beforeunload``, network drop, etc.) ; the
# next ``publish()`` won't waste a queue push on it.
_SESSION_TTL_SECONDS = 600.0  # 10 minutes

# How often a ``subscribe`` may sweep the expired sessions. Far below the
# TTL, so the tables stay bounded; far above a render, so a page of zones
# does not walk every session once per zone.
_SWEEP_INTERVAL_SECONDS = 30.0

# Per-connection backlog cap. Each open tab's queue holds at most this many
# pending ``state-dirty`` chunks ; beyond it the OLDEST is dropped (see
# ``MemoryBroker._enqueue``). A state-dirty signal is idempotent — the tab
# re-fetches the zone on receipt — so discarding a stale one when a fresher
# arrives loses nothing, and it bounds the memory a slow/stalled consumer
# can pin.
_MAX_QUEUE_CHUNKS = 64

# Max simultaneous SSE connections (tabs) per session. A client opening
# dozens of tabs — or a buggy reconnect loop — can't allocate unbounded
# streams : opening the (N+1)-th evicts the OLDEST. Generous for real
# multi-tab use.
_MAX_CONNS_PER_SESSION = 8

# Sentinel wire chunk. Pushing it onto a connection's queue makes that
# connection's ``connect`` loop return and unwind its cleanup — used to
# force-close an evicted tab. The NUL bytes guarantee it never collides with
# a real event (always ``event: …\ndata: …\n\n``) nor a heartbeat comment.
_CLOSE = "\x00bretzel-sse-close\x00"


@runtime_checkable
class SSEBroker(Protocol):
    """Backend-agnostic protocol the framework holds at runtime.

    ``Bretzel._sse_broker`` is set at startup according to
    ``state_url`` — in-process :class:`MemoryBroker` for a single
    process, :class:`RedisBroker` (cross-worker Pub/Sub) when it is a
    Redis URL.
    """

    async def connect(
        self, session_id: str, user_id: str = ""
    ) -> AsyncIterator[str]:
        """Open a long-lived SSE stream for ``session_id`` — signed in as
        ``user_id``, which ``publish(only_user=…)`` filters on.

        Yields wire-format strings ready to be ``yield``-ed straight
        from a Starlette ``StreamingResponse`` body. The generator
        must end when the client disconnects (Starlette raises
        ``CancelledError`` on the next ``await``) ; cleanup is the
        implementation's responsibility.
        """
        ...

    def subscribe(self, session_id: str, state_qualname: str) -> None:
        """Record that ``session_id`` rendered a zone subscribing to
        ``state_qualname``.

        Idempotent — same session re-rendering the same zone over the
        course of a session won't double-deliver.
        """
        ...

    def publish(
        self, state_qualname: str, *, except_tab: str = "", writer_session: str = "",
        only_session: str = "", only_user: str = "",
    ) -> None:
        """Push a ``state-dirty`` signal to every CONNECTION subscribed
        to ``state_qualname`` (one per open browser). Returns immediately;
        delivery is async via per-connection queues.

        ``except_tab`` is the tab that has just written, ``writer_session``
        its session: that session's streams carry the tab id with the
        signal, and the tab drops its own echo — it already received its
        zones in its action's response. ``only_session``, when set,
        restricts delivery to that session's streams (the scope of a
        ``SessionState``).
        """
        ...

    async def start(self) -> None:
        """Start any background machinery (e.g. the Redis Pub/Sub
        listener). Called once per worker at startup. The in-process
        :class:`MemoryBroker` has nothing to start — its default is a
        no-op — so the lifecycle can call this uniformly on any broker.
        """
        ...

    async def aclose(self) -> None:
        """Release resources at app shutdown. Idempotent, and a no-op on
        the in-process :class:`MemoryBroker` (it holds no external
        connection), so the lifecycle tears down any broker uniformly.
        """
        ...


class MemoryBroker:
    """In-process :class:`SSEBroker` implementation.

    Suitable for single-process deployments (``workers=1``, no extra
    replicas) and any dev setup. Multi-worker / multi-replica prod needs
    the Redis-backed :class:`RedisBroker` because subscriber state lives
    on the worker that rendered the page, not the worker that handles a
    future POST mutation.
    """

    def __init__(self) -> None:
        # connection_id → asyncio.Queue of pending SSE wire chunks. ONE
        # queue per open EventSource, NOT per session — the tabs of a
        # browser share one, but a browser without Web Locks (an insecure
        # context) opens one per tab, and two streams of a session must
        # never fight over a queue nor tear each other down on reconnect.
        # ``asyncio.Queue`` (not ``deque``) lets the connect-loop await
        # new items without a polling sleep.
        self._queues: dict[int, asyncio.Queue[str]] = {}
        # connection_id → the user the stream was opened for (empty when
        # anonymous). ``only_user`` filters on it: a ``UserState`` signal
        # tells WHEN another user acts — it is theirs alone.
        self._conn_users: dict[int, str] = {}
        # session_id → the live connection ids opened by that session's
        # tabs. ``publish`` fans a session's signal to every one of them.
        self._session_conns: dict[str, set[int]] = {}
        # state_qualname → set of session_ids that have rendered a zone
        # subscribed to that state. Reverse-indexed so ``publish`` is
        # O(subscribers of this state) instead of O(all sessions).
        self._subscribers: dict[str, set[str]] = {}
        # session_id → last touched timestamp ; drives the subscription
        # TTL sweep so tables don't grow unbounded if browsers vanish.
        self._last_seen: dict[str, float] = {}
        # When ``_sweep_stale`` last ran; see ``subscribe``.
        self._last_sweep: float = 0.0
        # Monotonic connection-id counter. asyncio is single-threaded, so
        # an increment between awaits needs no lock.
        self._conn_seq: int = 0

    # ── Connection lifecycle ──────────────────────────────────────────

    async def connect(
        self, session_id: str, user_id: str = ""
    ) -> AsyncIterator[str]:
        """Open a stream for one browser of ``session_id`` and yield
        wire-format events as they arrive on this connection's queue.

        The stream names no tab: the tabs of a browser share it
        (:meth:`publish` says how the writer's tab still skips its echo).

        First yields a small comment line so the browser's EventSource
        transitions from CONNECTING to OPEN before the first publish —
        without it, browsers leave the connection pending and don't fire
        onopen.
        """
        # Cap tabs per session : evict the oldest connection(s) so a client
        # opening dozens of tabs can't pin unbounded streams (§ backpressure).
        self._enforce_session_cap(session_id)

        self._conn_seq += 1
        conn_id = self._conn_seq
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=_MAX_QUEUE_CHUNKS)
        self._queues[conn_id] = queue
        if user_id:
            self._conn_users[conn_id] = user_id
        self._session_conns.setdefault(session_id, set()).add(conn_id)
        self._last_seen[session_id] = time.monotonic()

        # Wrap EVERY yield in the try/finally — including the hello —
        # so an ``aclose()`` from the response-side teardown reliably
        # runs the cleanup even if the client disconnects before the
        # first real event.
        try:
            # SSE comment — server hello, ignored by EventSource
            # parsers but flushes the HTTP headers so the browser
            # fires `onopen`.
            yield ": bretzel-sse-open\n\n"
            while True:
                try:
                    chunk = await asyncio.wait_for(
                        queue.get(), timeout=_HEARTBEAT_INTERVAL_SECONDS
                    )
                except TimeoutError:
                    # No traffic for HEARTBEAT — emit a comment line
                    # to keep the connection alive through proxies.
                    yield ": heartbeat\n\n"
                    continue
                if chunk == _CLOSE:
                    # Evicted by the per-session tab cap — unwind cleanly
                    # (the ``finally`` drops this connection).
                    return
                yield chunk
        finally:
            self._drop_connection(session_id, conn_id)

    def publish_every_followed(self) -> None:
        """Signal every state a tab follows: after a gap in what reached
        this worker, each subscribed zone refetches once."""
        for state_qualname in list(self._subscribers):
            self.publish(state_qualname)

    def _drop_connection(self, session_id: str, conn_id: int) -> None:
        """Tear down ONE connection (tab). Idempotent.

        Only removes this connection's queue — a tab closing must NOT
        unsubscribe its sibling tabs, so subscriptions are left intact
        (they age out via the TTL sweep). This isolation is what stops
        one tab's reconnect from resetting the others.
        """
        self._queues.pop(conn_id, None)
        self._conn_users.pop(conn_id, None)
        conns = self._session_conns.get(session_id)
        if conns is not None:
            conns.discard(conn_id)
            if not conns:
                self._session_conns.pop(session_id, None)

    def _enforce_session_cap(self, session_id: str) -> None:
        """Evict the oldest connection(s) of ``session_id`` until there's
        room for one more, honouring :data:`_MAX_CONNS_PER_SESSION`.

        Connection ids are monotonic, so ``min(conns)`` is the oldest tab.
        """
        conns = self._session_conns.get(session_id)
        while conns and len(conns) >= _MAX_CONNS_PER_SESSION:
            self._evict_connection(session_id, min(conns))
            conns = self._session_conns.get(session_id)

    def _evict_connection(self, session_id: str, conn_id: int) -> None:
        """Force-close ONE connection : wake its stream with the close
        sentinel, then drop it from the tables.

        Idempotent with the stream's own ``finally`` — pushing ``_CLOSE``
        makes the ``connect`` loop ``return``, whose ``finally`` calls
        ``_drop_connection`` again (a no-op the second time). The stream
        holds its own queue reference, so dropping it from ``_queues`` here
        doesn't strand the pending sentinel.
        """
        queue = self._queues.get(conn_id)
        if queue is not None:
            self._enqueue(queue, _CLOSE)
        self._drop_connection(session_id, conn_id)

    @staticmethod
    def _enqueue(queue: asyncio.Queue[str], chunk: str) -> None:
        """``put_nowait`` with drop-oldest backpressure.

        On a full queue, discard the OLDEST pending chunk and enqueue the
        newest — a ``state-dirty`` signal is idempotent (the tab re-fetches),
        so freshness beats completeness and a stalled consumer can't grow its
        queue past :data:`_MAX_QUEUE_CHUNKS`.
        """
        try:
            queue.put_nowait(chunk)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(chunk)

    # ── Subscription bookkeeping ──────────────────────────────────────

    def subscribe(self, session_id: str, state_qualname: str) -> None:
        if not session_id or not state_qualname:
            return
        self._subscribers.setdefault(state_qualname, set()).add(session_id)
        now = time.monotonic()
        self._last_seen[session_id] = now
        # Every zone reading a shared state subscribes on every render:
        # sweeping each time would walk every session as many times.
        if now - self._last_sweep >= _SWEEP_INTERVAL_SECONDS:
            self._last_sweep = now
            self._sweep_stale()

    def _sweep_stale(self) -> None:
        """Drop subscriptions for sessions that haven't checked in
        within :data:`_SESSION_TTL_SECONDS`.

        Called from ``subscribe``, at most every
        :data:`_SWEEP_INTERVAL_SECONDS`, so tables don't grow
        unbounded if browsers vanish without firing disconnect. The TTL
        is permissive — leak protection, not strict GC.
        """
        now = time.monotonic()
        threshold = now - _SESSION_TTL_SECONDS
        stale = [sid for sid, ts in self._last_seen.items() if ts < threshold]
        for sid in stale:
            # A session with a live connection is fresh by definition —
            # an idle long-poll still holds a queue open. Only prune
            # sessions whose tabs have all gone.
            if self._session_conns.get(sid):
                self._last_seen[sid] = now
                continue
            self._drop_session_subscriptions(sid)

    def _drop_session_subscriptions(self, session_id: str) -> None:
        """Forget a session entirely (TTL-expired, no live tabs)."""
        self._last_seen.pop(session_id, None)
        self._session_conns.pop(session_id, None)
        for subscribers in self._subscribers.values():
            subscribers.discard(session_id)

    # ── Lifecycle (Protocol conformance) ──────────────────────────────

    async def start(self) -> None:
        """No background machinery — the in-process broker is ready on
        construction. Present so the lifecycle starts any broker uniformly."""

    async def aclose(self) -> None:
        """Nothing to release — no external connection is held. Present so
        the lifecycle tears down any broker uniformly."""

    # ── Maintenance ───────────────────────────────────────────────────

    def reset(self) -> None:
        """Wipe every internal table. Test-only hook.

        Production code should never call this — connection teardown
        and TTL-driven cleanup keep the broker tidy. Test fixtures
        use it to isolate per-test state without reaching for the
        private dicts directly (which would lock the tests to the
        current schema).
        """
        self._queues.clear()
        self._conn_users.clear()
        self._session_conns.clear()
        self._subscribers.clear()
        self._last_seen.clear()
        self._conn_seq = 0

    # ── Publish ───────────────────────────────────────────────────────

    def publish(
        self, state_qualname: str, *, except_tab: str = "", writer_session: str = "",
        only_session: str = "", only_user: str = "",
    ) -> None:
        """Push a ``state-dirty`` event to every CONNECTION of every
        session subscribed to ``state_qualname``.

        The wire payload carries the State identifier — each tab
        re-fetches the affected zone over HTTP so the re-render runs in
        the right per-client context.

        ``except_tab`` is the tab that has just written. It already
        received its zones in its action's response, so its re-read
        returns exactly what it is displaying: one round trip PER ZONE
        for an identical render. Its browser's stream is shared by all
        its tabs, so it cannot be skipped: the signal goes out as
        ``"<qualname> <tab>"`` on the streams of ``writer_session``, and
        the runtime drops it in the tab of that id.

        ⚠️ Marked for the writer's SESSION only. A tab id read on another
        session's stream would let its reader forge it in an
        ``X-Bretzel-Tab`` header, and the victim's tabs would then drop
        the forger's changes as their own echo.

        ⚠️ We exclude the TAB, not the session. Two tabs of the same
        person must keep seeing each other.

        ``only_session`` narrows delivery to ONE session: a
        ``SessionState`` belongs to its session, so its change concerns
        that session's other tabs and nobody else. Without it, every
        visitor's tab refetches its own, unchanged zone on each gesture
        of each other visitor: on the public Kanban, a board per visitor,
        one drag would cost one re-render per connected tab.

        ``only_user`` narrows delivery to the tabs opened by ONE user, on
        any of their sessions: a ``UserState`` is that user's data, and its
        signal would otherwise tell every other visitor when they act.
        """
        if not state_qualname:
            return
        sessions = self._subscribers.get(state_qualname)
        if not sessions:
            return
        if only_session:
            sessions = {only_session} & sessions
        plain = _format_event(SSE_EVENT_STATE_DIRTY, state_qualname)
        marked = (_format_event(SSE_EVENT_STATE_DIRTY, f"{state_qualname} {except_tab}")
                  if except_tab and writer_session else plain)
        # Snapshot with ``list(...)`` : a put_nowait below could race a
        # concurrent teardown mutating these sets.
        for session_id in list(sessions):
            chunk = marked if session_id == writer_session else plain
            for conn_id in list(self._session_conns.get(session_id, ())):
                if only_user and self._conn_users.get(conn_id) != only_user:
                    continue
                queue = self._queues.get(conn_id)
                if queue is None:
                    continue
                # Bounded queue with drop-oldest backpressure — a slow tab
                # can't pin unbounded memory (cf. ``_enqueue``).
                self._enqueue(queue, chunk)


class RedisBroker:
    """Cross-worker :class:`SSEBroker` — a local queue engine plus a Redis
    Pub/Sub fanout of the ``state-dirty`` signal.

    **Why a second broker.** An SSE socket is intrinsically local to the
    worker holding it, so its per-tab queue can't be shared. But in a
    multi-process deployment (``workers>1``, or several replicas behind a
    load balancer) the mutation that dirties a State often lands on a
    *different* worker than the one streaming to a given tab. The
    in-process :class:`MemoryBroker` never sees it. This broker closes the
    gap: each worker keeps its OWN subscriber/queue bookkeeping (a private
    ``MemoryBroker``) and only the tiny ``state_qualname`` string crosses
    workers, over one shared Redis Pub/Sub channel.

    **The one delivery path.** ::

        publish(q)  →  redis PUBLISH channel q
                          ↓  (Redis fans out to EVERY worker, self included)
        _listen loop on each worker  →  self._local.publish(q)  →  local queues

    ``publish`` NEVER fans out locally by itself — it only PUBLISHes. The
    listener (which receives the worker's own message too, since Redis
    delivers to the publisher's connection) is the single path to local
    delivery, so a signal is applied exactly once per worker. Dropping the
    direct-local shortcut is what keeps the publishing worker from
    double-delivering to its own tabs.

    **Loss model.** Pub/Sub is fire-and-forget: a worker not connected at
    the instant of a publish misses the signal. That's acceptable here —
    ``state-dirty`` is idempotent (the tab refetches its zone), and a
    freshly (re)connected tab re-renders from scratch anyway, so no state
    is lost, only a redundant refetch is skipped.
    """

    _CHANNEL = "bretzel:sse:state-dirty"

    def __init__(self, client: Any, *, channel: str = _CHANNEL) -> None:
        self._client = client
        self._channel = channel
        # The local engine owns the queue + subscription mechanics unchanged
        # — this broker only adds the cross-worker signal on top.
        self._local = MemoryBroker()
        self._pubsub: Any = None
        self._listener_task: asyncio.Task[None] | None = None
        # Strong refs to in-flight publish tasks : asyncio holds only a weak
        # ref to a bare ``create_task`` result, so without this the task can
        # be GC'd mid-flight before the PUBLISH round-trip completes.
        self._publish_tasks: set[asyncio.Task[None]] = set()

    @classmethod
    def from_url(cls, url: str, *, channel: str = _CHANNEL) -> RedisBroker:
        """Build a broker from a ``redis://`` / ``rediss://`` URL.

        Redis is imported lazily so an app running on the in-memory broker
        never needs the ``redis`` package installed.
        """
        from bretzel.state.persistence.redis import require_redis

        redis_asyncio = require_redis().asyncio  # an extra: bretzel[redis]

        return cls(redis_asyncio.from_url(url), channel=channel)

    # ── Connection + subscription : purely local ──────────────────────

    async def connect(
        self, session_id: str, user_id: str = ""
    ) -> AsyncIterator[str]:
        # Delegate the whole stream lifecycle to the local engine — the
        # socket lives on this worker, so does its queue.
        async for chunk in self._local.connect(session_id, user_id):
            yield chunk

    def subscribe(self, session_id: str, state_qualname: str) -> None:
        # Bookkeeping stays local : this worker records the tabs it holds,
        # and filters incoming signals against them on receipt.
        self._local.subscribe(session_id, state_qualname)

    # ── Publish : cross-worker via Redis Pub/Sub ──────────────────────

    def publish(
        self, state_qualname: str, *, except_tab: str = "", writer_session: str = "",
        only_session: str = "", only_user: str = "",
    ) -> None:
        """PUBLISH the signal to the shared channel. Returns immediately;
        every worker's listener (this one included) does the local fanout.

        Must be called from within the running event loop — the framework
        always publishes from the async action pipeline. The PUBLISH is
        fired as a background task so this stays non-blocking, matching the
        :class:`SSEBroker` contract.

        The filters travel WITH the signal: the tab to exclude, the session
        or user to target may hold its connection on a different worker
        from the publishing one, so no filter can be applied here. They
        ride as a JSON array — the tab id comes from a request header and
        the session id from a cookie, so a separator character would be
        theirs to write (a tab-joined charge let a forged tab id erase the
        session filter). A bare qualname, the common case, stays bare.
        """
        if not state_qualname:
            return
        fields = [except_tab, writer_session, only_session, only_user]
        charge = json.dumps([state_qualname, *fields]) if any(fields) else state_qualname
        task = asyncio.create_task(
            self._client.publish(self._channel, charge)
        )
        self._publish_tasks.add(task)
        task.add_done_callback(self._publish_tasks.discard)

    # ── Listener lifecycle ────────────────────────────────────────────

    async def start(self) -> None:
        """Subscribe to the channel and spin up the background listener.

        Called once per worker at startup (``lifecycle.bretzel_startup``).
        Idempotent — a second call is a no-op.
        """
        if self._listener_task is not None:
            return
        await self._subscribe()
        self._listener_task = asyncio.create_task(self._listen())

    async def _subscribe(self) -> None:
        self._pubsub = self._client.pubsub()
        await self._pubsub.subscribe(self._channel)

    async def _listen(self) -> None:
        """Drain the Pub/Sub channel, doing a LOCAL fanout for each received
        ``state_qualname``, until cancelled on shutdown.

        Supervised: a dropped connection (Redis restarted, a failover, a
        proxy closing an idle socket) is logged once, then the listener
        subscribes again, backing off from 0.5 s to 30 s. What was
        published during the gap is lost: on the way back, every state a
        tab of this worker follows is signalled locally, and those tabs
        refetch."""
        delay = _RECONNECT_MIN_SECONDS
        while True:
            try:
                if self._pubsub is None:
                    await self._subscribe()
                    _log.warning("SSE relay: Redis Pub/Sub is back on %s", self._channel)
                    self._local.publish_every_followed()
                async for message in self._pubsub.listen():
                    delay = _RECONNECT_MIN_SECONDS
                    self._deliver(message)
                raise ConnectionError("the Pub/Sub stream ended")
            except Exception as exc:  # the connection, whatever redis-py calls it
                if self._pubsub is not None:
                    _log.warning("SSE relay: Redis Pub/Sub dropped (%s), reconnecting", exc)
                    await _close_quietly(self._pubsub)
                    self._pubsub = None
                await asyncio.sleep(delay)
                delay = min(delay * 2, _RECONNECT_MAX_SECONDS)

    def _deliver(self, message: dict[str, Any]) -> None:
        # ``listen`` also yields the subscribe confirmation and any
        # control frames — only ``message`` carries a payload.
        if message.get("type") != "message":
            return
        data = message.get("data")
        if isinstance(data, bytes):
            data = data.decode("utf-8")
        if not data:
            return
        try:
            charge = json.loads(data) if data.startswith("[") else [data]
            qualname, except_tab, writer_session, only_session, only_user = (
                *charge, "", "", "", "")[:5]
        except ValueError:
            return  # not one of ours — the listener must outlive it
        self._local.publish(qualname, except_tab=except_tab, writer_session=writer_session,
                            only_session=only_session, only_user=only_user)

    async def aclose(self) -> None:
        """Cancel the listener, unsubscribe, and close the client. Called on
        app shutdown. Safe to call more than once, and quiet: a connection
        that is already gone has nothing left to close."""
        if self._listener_task is not None:
            self._listener_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._listener_task
            self._listener_task = None
        await _close_quietly(self._pubsub)
        self._pubsub = None
        await _close_quietly(self._client)


async def close_resource(resource: Any) -> None:
    """``aclose()`` (redis-py >=5, a backend) or else ``close()``, awaited
    when it returns a coroutine. ``None`` has nothing to close."""
    for closer in ("aclose", "close"):
        fn = getattr(resource, closer, None)
        if callable(fn):
            result = fn()
            if asyncio.iscoroutine(result):
                await result
            return


async def _close_quietly(resource: Any) -> None:
    """:func:`close_resource`, ignoring a connection already broken."""
    with contextlib.suppress(Exception):
        await close_resource(resource)


_RECONNECT_MIN_SECONDS = 0.5
_RECONNECT_MAX_SECONDS = 30.0


# ───────────────────────────────────────────────────────────────────────────
# Wire format helper
# ───────────────────────────────────────────────────────────────────────────


def _format_event(event_name: str, data: str) -> str:
    """Build one SSE event in the text/event-stream wire format.

    Multi-line data is split into one ``data:`` line per source line
    per the EventSource spec ; trailing blank line terminates the
    event. ``event:`` is always emitted so the client can dispatch
    to the right ``addEventListener(name, ...)``.
    """
    lines = data.split("\n") if data else [""]
    body = "".join(f"data: {line}\n" for line in lines)
    return f"event: {event_name}\n{body}\n"
