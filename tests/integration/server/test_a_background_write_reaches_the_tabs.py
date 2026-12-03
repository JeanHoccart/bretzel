"""What a ``@background`` task writes is saved and reaches the open tabs.

The task runs after the response, and its request's registry has been
committed by then. Until 2026-11-24 the task wrote into it anyway: a
``@writes(CHAT)`` rang a revision nobody diffed nor saved, and the
assistant's thread stayed on « Il réfléchit… » until a reload (Kairos;
another app too, which rang every topic from a ``ui.interval`` to cope).
Measured by a reproduction: store revision 1 → 1, nothing published —
for an async task and a threaded one alike.

Now the task runs in a fork of the registry, and its writes are diffed,
committed, then broadcast — the scheduling tab included, since its
response left before the task wrote. A ``@writes`` goes out as soon as it
returns, DURING the task: an answer streamed by a ``progress()`` every
half second stayed frozen until the task's end (Kairos).
"""

from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from bretzel import Bretzel, background, refreshable, ui
from bretzel.server.handlers import encode_action_id, sign_action
from bretzel.state import AppState, Topic, field, reads, writes
from tests._session import session_of

CHAT = Topic("bg_chat")


class Flag(AppState):
    n: int = field(default=0, merge="add")


@reads(CHAT)
def read_chat() -> int:
    return 0


@writes(CHAT)
def answer_written() -> None:
    """The row is in the database; the topic says so."""


@refreshable
def thread() -> None:
    read_chat()
    ui.text(f"flag {Flag().n}")


@background
async def answer_async() -> None:
    answer_written()
    flag = await Flag.load()
    flag.n += 1


@background
def answer_threaded() -> None:
    answer_written()
    Flag().n += 1


#: What the task saw published right after its first ring, before ending.
SEEN_MID_TASK: list[list[str]] = []
PUBLISHED: list[str] = []


@background
async def stream_async() -> None:
    answer_written()
    await asyncio.sleep(0.05)          # a streamed answer awaits its next chunk
    SEEN_MID_TASK.append(list(PUBLISHED))
    await asyncio.sleep(0.05)


@background
def stream_threaded() -> None:
    answer_written()
    SEEN_MID_TASK.append(list(PUBLISHED))
    time.sleep(0.05)


def ask_stream_async() -> None:
    stream_async.schedule()


def ask_stream_threaded() -> None:
    stream_threaded.schedule()


def ask_async() -> None:
    answer_async.schedule()


def ask_threaded() -> None:
    answer_threaded.schedule()


@pytest.fixture
def rig():
    app = Bretzel(secret_key="x" * 32, mode="dev")

    @app.fastapi.get("/rev")
    def rev() -> dict:
        return {"rev": CHAT._revision().rev, "flag": Flag().n}

    published = PUBLISHED
    published.clear()
    with TestClient(app) as client:
        app.zones.add(thread)
        broker = app.sse_broker
        original = broker.publish

        def spy(qualname: str, **kw):
            published.append(qualname.rsplit(":", 1)[-1])
            return original(qualname, **kw)

        broker.publish = spy
        yield app, client, published


def _post(app: Bretzel, client: TestClient, handler) -> int:
    action_id = encode_action_id(handler)
    sig = sign_action(app.config._action_key, action_id, "", session_id=session_of(client))
    return client.post(f"/_bretzel/action/{action_id}", headers={"X-Bz-Sig": sig},
                       data={"_args": ""}).status_code


@pytest.mark.parametrize("ask", [ask_async, ask_threaded], ids=["async", "threaded"])
def test_the_task_writes_are_saved_and_broadcast(rig, ask) -> None:
    app, client, published = rig
    before = client.get("/rev").json()
    published.clear()
    assert _post(app, client, ask) in (200, 204)
    after = client.get("/rev").json()
    assert after["rev"] == before["rev"] + 1, (before, after)
    assert after["flag"] == before["flag"] + 1, (before, after)
    assert any("bg_chat" in q for q in published), published


@pytest.mark.parametrize("ask", [ask_stream_async, ask_stream_threaded],
                         ids=["async", "threaded"])
def test_a_ring_goes_out_before_the_task_ends(rig, ask) -> None:
    app, client, published = rig
    published.clear()
    SEEN_MID_TASK.clear()
    assert _post(app, client, ask) in (200, 204)
    assert SEEN_MID_TASK, "the task did not run"
    assert any("bg_chat" in q for q in SEEN_MID_TASK[0]), (
        f"the ring waited for the task's end: {SEEN_MID_TASK[0]}")
    assert sum("bg_chat" in q for q in published) == 1, (
        f"one ring, one broadcast — not a second one at the end: {published}")
