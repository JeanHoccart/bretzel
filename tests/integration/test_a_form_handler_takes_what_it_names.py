"""What ``on_submit`` receives — the four shapes the card of ``ui.form`` names.

An agent that reads ``bretzel describe ui.form`` writes its handler from
that card alone. The card says the handler takes what it names; this test
holds it to each shape it lists, posted the way htmx posts the form:

- a parameter typed with a state: the state, filled from the form;
- a plain parameter: the one ``<State>.title`` sent;
- a plain parameter: the control whose ``name=`` the app wrote, converted;
- ``functools.partial``: the bound arguments first.
"""

from __future__ import annotations

import inspect
from functools import partial
from typing import Any

from starlette.testclient import TestClient

from bretzel import Bretzel, page, ui
from bretzel.components.inputs.form.form import Form
from bretzel.state import PageState, field
from tests._carriers import carriers_of, post

_app = Bretzel(secret_key="f" * 32, mode="dev")

SEEN: dict[str, Any] = {}


class Draft(PageState):
    title: str = field(default="")


def by_state(form: Draft) -> None:
    SEEN["state"] = form.title


def by_bare_name(title: str) -> None:
    SEEN["bare"] = title


def by_written_name(note: str, count: int = 0) -> None:
    SEEN["named"] = (note, count)


def by_partial(row_id: int, form: Draft) -> None:
    SEEN["partial"] = (row_id, form.title)


@page("/")
def home() -> None:
    draft = Draft()
    for handler in (by_state, by_bare_name, partial(by_partial, 7)):
        with ui.form(on_submit=handler):
            ui.input(value=draft.title, attrs={"aria-label": "Titre"})
    with ui.form(on_submit=by_written_name):
        ui.input(name="note", attrs={"aria-label": "Note"})
        ui.number_input(name="count", attrs={"aria-label": "Nombre"})


_app.include(home)


def test_the_card_names_each_shape() -> None:
    card = inspect.getdoc(Form) or ""
    for shape in ("def save(form: Draft)", "<State>.title", "name=", "functools.partial"):
        assert shape in card, f"the card of ui.form no longer says {shape!r}"


def test_the_handler_takes_what_it_names() -> None:
    SEEN.clear()
    with TestClient(_app) as client:
        html = client.get("/").text
        sent = {
            by_state: {"Draft.title": "a"},
            by_bare_name: {"Draft.title": "b"},
            by_written_name: {"note": "c", "count": "3"},
        }
        for handler, fields in sent.items():
            response = post(client, carriers_of(html, handler)[0], **fields)
            assert response.status_code < 400, (handler.__name__, response.text[:200])
        response = post(client, carriers_of(html, by_partial)[0], **{"Draft.title": "d"})
        assert response.status_code < 400, response.text[:200]
    assert SEEN == {"state": "a", "bare": "b", "named": ("c", 3), "partial": (7, "d")}
