"""In ``debug``, an action that re-renders a zone for nothing says so.

Measured on 2026-12-08 on the comparison Helpdesk: opening a ticket
redrew the list of fifty tickets, and the browser's copy was already
right — three quarters of the click, paid for nothing, with no word
anywhere. The zone had read a field that moved (``View.ticket``, through
a ``form_field`` reading the view's ``errors``); nothing it showed
depended on it.

What these tests hold, both ways:

- a zone whose read field moved and whose output did not is named, with
  the field and the line of the app that read it;
- a zone whose output moved says nothing: the render was needed.
"""

from __future__ import annotations

import sys
import time
import warnings

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, page, refreshable, ui
from bretzel.runtime.protocol import HEADER_ZONES
from bretzel.server.handlers import encode_action_id, sign_action
from bretzel.state import AppState, Topic, field, reads, writes
from tests._carriers import zone_stamp
from tests._session import proven, session_of

_SECRET = "x" * 32
_app = Bretzel(secret_key=_SECRET, mode="dev")

#: The line of ``shelf`` that reads ``Shelf.hidden`` — what the warning names.
_READ_AT: dict[str, int] = {}


class Shelf(AppState):
    label: str = field(default="books")
    hidden: int = field(default=0, merge="add")


BOOKS, LOANS = Topic("books"), Topic("loans")


@reads(BOOKS, LOANS)
def nothing_new() -> int:
    return 0


@writes(BOOKS, LOANS)
def ring_both() -> None: ...


def touch_hidden() -> None:
    Shelf().hidden += 1


def rename() -> None:
    Shelf().label = Shelf().label + "!"


@refreshable
def shelf() -> None:
    state = Shelf()
    _READ_AT["hidden"] = sys._getframe().f_lineno + 1
    if state.hidden < 0:  # read, and never changes what is shown
        ui.text("never")
    ui.text(state.label, id="label")
    if nothing_new():
        ui.text("never")


@page("/")
def home() -> None:
    shelf()


_app.include(home)


@pytest.fixture
def client():
    with TestClient(_app) as c:
        yield c


def act(client: TestClient, fn, held: str):
    action_id = encode_action_id(fn)
    ts = str(int(time.time()))
    sig = sign_action(_app.config._action_key, action_id, "", ts=ts, session_id=session_of(client))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        response = client.post(
            f"/_bretzel/action/{action_id}",
            headers={"X-Bz-Sig": sig, "X-Bz-Ts": ts,
                     HEADER_ZONES: proven(client, f"{shelf.id}:{held}")},
            data={"_args": ""},
        )
    assert response.status_code in (200, 204), response.text[:200]
    return [str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)]


def test_a_zone_redrawn_for_nothing_is_named_with_the_line_that_read(client) -> None:
    held = zone_stamp(client.get("/").text, shelf.id)
    said = [m for m in act(client, touch_hidden, held) if "for nothing" in m]
    assert said, "the zone was rendered again for nothing, and nothing said so"
    message = said[0]
    assert "shelf" in message and "Shelf.hidden" in message
    assert f"test_a_zone_redrawn_for_nothing_is_named.py:{_READ_AT['hidden']}" in message, message


def test_a_zone_whose_output_moved_says_nothing(client) -> None:
    held = zone_stamp(client.get("/").text, shelf.id)
    said = [m for m in act(client, rename, held) if "for nothing" in m]
    assert not said, said


def test_two_states_that_share_a_field_name_are_both_named(client) -> None:
    """Every topic has a ``rev``: sorting the two compared their classes, and
    the warning turned the action into a 500."""
    held = zone_stamp(client.get("/").text, shelf.id)
    said = [m for m in act(client, ring_both, held) if "for nothing" in m]
    assert said and "Topic_books.rev, Topic_loans.rev" in said[0], said
