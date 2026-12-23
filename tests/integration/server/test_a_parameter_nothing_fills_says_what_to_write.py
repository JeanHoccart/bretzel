"""A handler parameter nothing fills is refused with the shapes that work.

``def set_tab(value: str)`` on ``ui.tabs(value=view.tab)`` answered 500
with Python's bare ``missing 1 required positional argument: 'value'``
(Kairos, 2026-11-23): the tabs post ``View.tab``, and a parameter is
filled BY NAME. The refusal now names what was sent and the three ways
out — the field's own name, the state, a ``partial`` or a default. The
lint rule ``unfilled-handler-parameter`` says it before the click.
"""

from __future__ import annotations

from functools import partial

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, page, refreshable, ui
from bretzel.server.handlers import encode_action_id, sign_action
from bretzel.state import PageState, field
from tests._carriers import carriers_of, post
from tests._session import session_of, zones_header

_app = Bretzel(secret_key="x" * 32, mode="dev")


class View(PageState):
    tab: str = field(default="a")


def set_tab(value: str) -> None:
    View().tab = value


def by_name(tab: str) -> None:
    View().tab = tab


def pick(tab: str, note: str = "") -> None:
    View().tab = f"{tab}/{note}"


@refreshable
def shown() -> None:
    ui.text(f"tab={View().tab}")


@page("/bound")
def bound() -> None:
    with ui.form(on_submit=partial(pick, "kept")):
        ui.input(name="tab", value="typed", aria_label="tab")
        ui.input(name="note", value="", aria_label="note")
    shown()


@page("/")
def home() -> None:
    # Wired to the shape that works — ``set_tab`` is posted directly by
    # the test: wiring it here is the very line the lint refuses.
    with ui.tabs(value=View().tab, on_change=by_name):
        ui.tab("a", label="A")
        ui.tab("b", label="B")


_app.include(home, bound)


@pytest.fixture
def client():
    with TestClient(_app, raise_server_exceptions=False) as c:
        c.get("/")
        yield c


def _post(client: TestClient, handler) -> object:
    action_id = encode_action_id(handler)
    sig = sign_action(_app.config._action_key, action_id, "", session_id=session_of(client))
    return client.post(f"/_bretzel/action/{action_id}", headers={"X-Bz-Sig": sig},
                       data={"_args": "", "View.tab": "b"})


def test_the_refusal_names_the_field_sent_and_the_fixes(client) -> None:
    response = _post(client, set_tab)
    assert response.status_code == 500
    text = response.text
    assert "missing 1 required positional argument" not in text, text[:300]
    for needed in ("nothing fills 'value'", "View.tab", "def set_tab(tab: str)",
                   "def set_tab(view: View)", "partial"):
        assert needed in text, f"{needed!r} missing from: {text[:400]}"


def test_a_parameter_named_after_the_field_is_filled(client) -> None:
    """The shape the message proposes works: ``View.tab`` fills ``tab``."""
    assert _post(client, by_name).status_code in (200, 204)


def test_a_field_named_as_a_bound_parameter_leaves_it_alone(client) -> None:
    """``partial(pick, "kept")`` fills ``tab``; the form also has a ``tab``
    field, which used to be passed a second time: a ``TypeError``, a 500."""
    html = client.get("/bound").text
    answer = post(client, carriers_of(html, pick)[0], headers=zones_header(html),
                  tab="typed", note="été")
    assert answer.status_code == 200, answer.text[:300]
    assert "tab=kept/été" in answer.text
