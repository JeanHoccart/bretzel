"""A value bound to a server state, with no ``on_change=``, writes what
the user gave into the state, and the zones reading it follow
(``components/base/sent_value.py``).

A real render, a real round trip: the request is the one htmx sends from
the carrier the page holds — its signed blob, the control's field.
"""

from __future__ import annotations

import re

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, page, refreshable, ui
from bretzel.server.handlers import _decode_payload
from bretzel.state import SessionState, field
from bretzel.state.submission import keep_sent_value
from tests._carriers import blob_of, carriers_of, post
from tests._session import zones_header

_app = Bretzel(secret_key="s" * 32, mode="dev")


class Board(SessionState):
    status: str = field(default="new")
    owner: str | None = field(default=None)   # read raw: no stamp to carry it
    role: str = field(default="member")       # written by the server alone
    title: str = field(default="")
    urgent: bool = field(default=False)


class Lane(SessionState):
    """A keyed state: the value goes to the instance the control read."""

    name: str = field(default="")


@refreshable
def shown() -> None:
    board = Board()
    ui.text(f"board:status={board.status}|owner={board.owner}|role={board.role}"
            f"|title={board.title}|urgent={board.urgent}"
            f"|lane={Lane(key='b').name}")


@page("/")
def home() -> None:
    board = Board()
    ui.toggle_group(value=board.status, options=[("new", "New"), ("kept", "Kept")])
    ui.select(["ann", "bob"], value=board.owner, attrs={"aria-label": "Owner"})
    ui.input(value=board.title, placeholder="Title")
    ui.checkbox(checked=board.urgent, label="Urgent")
    ui.input(value=Lane(key="b").name, placeholder="Lane")
    shown()


_app.include(home)


@pytest.fixture
def client():
    with TestClient(_app) as c:
        yield c


def state_of(html: str) -> dict[str, str]:
    text = re.search(r"board:([^<]*)", html).group(1)
    return dict(pair.split("=", 1) for pair in text.split("|"))


def carriers(html: str) -> dict[str, dict]:
    """The page's own-value carriers, by the field each one writes."""
    return {
        _decode_payload(blob_of(c["hx-vals"]))["kwargs"]["bz_field"]: c
        for c in carriers_of(html, keep_sent_value)
    }


def test_the_value_picked_reaches_the_state_and_the_zone(client) -> None:
    html = client.get("/").text
    answer = post(client, carriers(html)["status"], headers=zones_header(html),
                  **{"Board.status": "kept"})
    assert answer.status_code == 200
    assert "status=kept" in answer.text            # the zone came back with it
    assert state_of(client.get("/").text)["status"] == "kept"


def test_a_field_read_as_none_is_written_too(client) -> None:
    post(client, carriers(client.get("/").text)["owner"], **{"Board.owner": "bob"})
    assert state_of(client.get("/").text)["owner"] == "bob"


def test_a_text_field_and_a_box_write_theirs(client) -> None:
    sent = carriers(client.get("/").text)
    post(client, sent["title"], **{"Board.title": "Ship it"})
    post(client, sent["urgent"], **{"Board.urgent": "true"})
    state = state_of(client.get("/").text)
    assert (state["title"], state["urgent"]) == ("Ship it", "True")
    post(client, sent["urgent"], **{"Board.urgent": "false"})
    assert state_of(client.get("/").text)["urgent"] == "False"


def test_a_keyed_state_gets_it_under_its_key(client) -> None:
    post(client, carriers(client.get("/").text)["name"], **{"Lane[b].name": "Backlog"})
    assert state_of(client.get("/").text)["lane"] == "Backlog"


def test_it_writes_its_own_field_and_no_other(client) -> None:
    post(client, carriers(client.get("/").text)["status"],
         **{"Board.status": "kept", "Board.role": "admin"}, role="admin")
    state = state_of(client.get("/").text)
    assert (state["status"], state["role"]) == ("kept", "member")
