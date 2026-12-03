"""Zones rendered side by side answer exactly as zones rendered in turn.

An action that redraws several zones renders the ones known apart side by
side (``render/parallel_zones.py``), each in its own context, then walks
them in document order as before. The response must not tell the
difference: same fragments, same fingerprints, same notifications in the
same order — even when the nesting it learned is stale and a zone it
rendered apart turns out to be inside another one (it is dropped, and
leaves no trace).
"""

from __future__ import annotations

import re
import time

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, page, refreshable, ui
from bretzel.render.context import RenderContext
from bretzel.render.parallel_zones import ZoneNesting, fork, merge
from bretzel.runtime.protocol import HEADER_ZONES
from bretzel.server.handlers import encode_action_id, encode_args, sign_action
from bretzel.state import SessionState, field
from tests._session import proven, session_of

app = Bretzel(secret_key="side-by-side-secret-key-0123456789", mode="prod")


class Count(SessionState):
    n: int = field(default=0)


def note(zone: str) -> None:
    ui.notification(f"note-{zone} {Count().n}")


@refreshable
def zone_a() -> None:
    note("a")
    ui.text(f"a {Count().n}")


@refreshable
def zone_b() -> None:
    note("b")
    with ui.vstack():
        for i in range(Count().n % 3 + 1):
            ui.badge(f"b{i}")


@refreshable
def zone_d() -> None:
    note("d")
    ui.text(f"d {Count().n}")


@refreshable
def zone_c() -> None:
    note("c")
    with ui.card():
        ui.text(f"c {Count().n}")
        zone_d()


def bump() -> None:
    Count().n += 1


@page("/")
def home() -> None:
    zone_a()
    zone_b()
    zone_c()


app.include(__name__)

_VOLATILE_HEADERS = {"date", "set-cookie", "server-timing", "content-length"}
#: What changes from one run to the next and says nothing of the render:
#: the signatures and timestamps of the actions, a zone's proof (bound to
#: the session) and fingerprint (it
#: counts the timestamp's window), the page's identity, and the refetch
#: URLs, signed for the session — each run of :func:`answers` has its own.
_VOLATILE = [
    (re.compile(r'data-bz-sig="[0-9a-f]+"'), 'data-bz-sig="·"'),
    (re.compile(r'data-bz-ts="\d+"'), 'data-bz-ts="·"'),
    (re.compile(r'data-bz-h="[0-9a-f]+"'), 'data-bz-h="·"'),
    (re.compile(r"(refresh_[0-9a-f]+):[0-9a-f]{16}"), r":·"),
    (re.compile(r'data-bz-zp="[0-9a-f]+"'), 'data-bz-zp="·"'),
    (re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"), "·"),
    (re.compile(r"\?sig=[0-9a-f]+"), "?sig=·"),
]


def _mask(html: str) -> str:
    for pattern, repl in _VOLATILE:
        html = pattern.sub(repl, html)
    return html


def act(client: TestClient, *, ordered: bool = True):
    action_id, blob = encode_action_id(bump), encode_args(bump)
    ts = str(int(time.time()))
    response = client.post(f"/_bretzel/action/{action_id}", headers={
        "X-Bz-Sig": sign_action(app.config._action_key, action_id, blob, ts=ts,
                                session_id=session_of(client)),
        "X-Bz-Ts": ts,
        # What the browser shows, in document order: zone_d inside zone_c.
        # ``ordered=False``: a client that proves no zone (no header).
        **({HEADER_ZONES: proven(client, ",".join(
            z.id for z in (zone_a, zone_b, zone_c, zone_d)))} if ordered else {})},
        data={"_args": blob})
    assert response.status_code == (200 if ordered else 204), response.text[:300]
    headers = {k: _mask(v) if k.lower() == "x-bretzel-zone-hashes" else v
               for k, v in response.headers.items() if k.lower() not in _VOLATILE_HEADERS}
    return _mask(response.text), headers


def answers(*, side_by_side: bool, stale: bool = False) -> list:
    """Three actions on a fresh session; the first one teaches the nesting.
    ``side_by_side=False``: no zone is ever apart, every zone renders in
    turn — the reference the side-by-side answer must equal."""
    nesting = app.zone_nesting
    if not side_by_side:
        nesting.apart = lambda zone_ids: []
    seen = []
    with TestClient(app) as client:
        client.get("/")
        seen.append(act(client))
        if stale:
            # As if zone_c had been seen holding nothing, and zone_d alone:
            # zone_d renders apart, then turns out to be inside zone_c.
            nesting.learn(zone_c.id, ())
            nesting.learn(zone_d.id, ())
        seen.append(act(client))
        seen.append(act(client))
    return seen


@pytest.fixture(autouse=True)
def _fresh_nesting():
    app._zone_nesting = ZoneNesting()
    yield


def test_side_by_side_answers_as_in_turn() -> None:
    assert answers(side_by_side=True) == answers(side_by_side=False)


def test_side_by_side_did_happen(monkeypatch) -> None:
    import bretzel.render.partials as partials

    went: list[int] = []
    real = partials._render_apart

    async def counting(*args, **kwargs):
        out = await real(*args, **kwargs)
        went.append(len(out))
        return out

    monkeypatch.setattr(partials, "_render_apart", counting)
    answers(side_by_side=True)
    # The first action learns; then zone_a, zone_b and zone_c go side by
    # side — zone_d is inside zone_c, which renders it.
    assert went[0] == 0 and went[1:] == [3, 3], went


def test_a_zone_rendered_apart_then_covered_leaves_no_trace() -> None:
    assert answers(side_by_side=True, stale=True) == answers(side_by_side=False)


def test_apart_takes_only_known_zones_none_inside_another() -> None:
    nesting = ZoneNesting()
    assert nesting.apart(["a", "b"]) == [], "unknown zones render in turn"
    nesting.learn("a", ["a"])
    nesting.learn("b", [])
    nesting.learn("c", ["d"])
    nesting.learn("d", [])
    assert nesting.apart(["a", "b", "c", "d"]) == ["a", "b", "c"], "d is inside c"
    assert nesting.apart(["a", "c"]) == ["a", "c"]
    assert nesting.apart(["a", "e"]) == [], "e was never seen: its nesting is unknown"
    assert nesting.apart(["c", "e2"]) == [], "e2, unknown, is not inside c"
    assert nesting.apart(["a"]) == [], "one zone alone renders in turn"


def test_merge_hands_over_in_order() -> None:
    ctx = RenderContext(app=app, request=None)
    ctx.notifications.append({"m": "before"})
    ctx.shared_parts["p"] = ("first", ())
    one, one_start = fork(ctx)
    two, two_start = fork(ctx)
    one.notifications.append({"m": "one"})
    two.notifications.append({"m": "two"})
    one.shared_parts["p"] = ("one", ())
    two.shared_parts["q"] = ("two", ())
    one.response_headers["X-H"] = "one"
    two.response_headers["X-H"] = "two"
    one.head_title = "one"
    merge(ctx, one, one_start)
    merge(ctx, two, two_start)
    assert [n["m"] for n in ctx.notifications] == ["before", "one", "two"]
    assert ctx.shared_parts == {"p": ("first", ()), "q": ("two", ())}
    assert ctx.response_headers["X-H"] == "two"
    assert ctx.head_title == "one"
    assert ctx.root_children == [] and one.root_children is not ctx.root_children




def test_a_client_that_proves_no_zone_gets_no_notification() -> None:
    """The old "client that does not say where its zones sit" is gone: a
    client that proves no zone is rendered none, so zone_d's notification
    cannot go out, twice or once. The client that does prove them lists them
    in document order, zone_c before zone_d, and zone_c covers zone_d."""
    with TestClient(app) as client:
        client.get("/")
        body, _ = act(client, ordered=False)
        assert body.count("note-d") == 0, body.count("note-d")
        act(client)  # learns that zone_c holds zone_d
        body, _ = act(client)
    assert body.count("note-d") == 1, body.count("note-d")
