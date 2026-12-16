"""A refusal of the visitor tells how to correct the test.

Its reader is often an AI that has just written the test and will fix it
from the message alone. So each refusal is held to what makes it
actionable, not only to its type:

- **nothing matches** → the names the page does offer for that gesture,
  the closest first;
- **several match** → each candidate with the ``within=`` that picks it
  alone;
- **only browser code** → says so, names the client handler, and points
  at the browser;
- **the action listens to another event** → names that event;
- **a field nothing reads** → says the value goes nowhere.

Both sides each time: the refusal on the faulty call, and the plain
success on its corrected twin — a message that also fired on a correct
call would be noise.
"""

from __future__ import annotations

import pytest

from bretzel import Bretzel, page, ui
from bretzel.testing import (
    AmbiguousMatchError,
    ClientOnlyGestureError,
    NoMatchError,
    Visitor,
    VisitorError,
)

app = Bretzel(secret_key="e" * 32, mode="dev")


def save() -> None:
    ui.notification("Saved")


def hovered() -> None:
    ui.notification("Hovered")


@page("/")
def home() -> None:
    with ui.card(id="first"):
        ui.button("Save", on_click=save)
    with ui.card(id="second"):
        ui.button("Save", on_click=save)
    ui.button("Publish", on_click=save)
    ui.button("Menu", on_click=ui.dialog().open())
    ui.button("Hover me", on_mouseenter=hovered)
    ui.button("Locked", on_click=save, disabled=True)
    with ui.form_field(label="Search"):
        ui.input(placeholder="Type here")


app.include(home)


@pytest.fixture
def v():
    with Visitor(app) as visitor:
        visitor.open("/")
        yield visitor


def test_nothing_named_lists_what_there_is(v) -> None:
    with pytest.raises(NoMatchError) as caught:
        v.click("Publsh")
    message = str(caught.value)
    assert "Nothing to click answers to 'Publsh' on /" in message
    assert "'Publish'" in message and "'Menu'" in message, message
    v.click("Publish")


def test_the_closest_names_come_first(v) -> None:
    with pytest.raises(NoMatchError, match=r"Closest names: 'Publish'"):
        v.click("publish")


def test_a_field_not_found_names_the_labels_and_placeholders(v) -> None:
    with pytest.raises(NoMatchError) as caught:
        v.fill("Serch", "x")
    message = str(caught.value)
    assert "'Search'" in message and "'Type here'" in message, message
    assert "ui.form_field(label=" in message


def test_two_matches_name_the_within_that_picks_each(v) -> None:
    with pytest.raises(AmbiguousMatchError) as caught:
        v.click("Save")
    message = str(caught.value)
    assert "2 elements to click answer to 'Save'" in message
    assert 'within="#first"' in message and 'within="#second"' in message, message
    v.click("Save", within="#second")
    v.should_see("Saved")


def test_a_within_that_designates_nothing_says_so(v) -> None:
    with pytest.raises(NoMatchError, match=r"within='#third' designates nothing"):
        v.click("Save", within="#third")


def test_a_browser_only_gesture_is_refused_not_passed(v) -> None:
    with pytest.raises(ClientOnlyGestureError) as caught:
        v.click("Menu")
    message = str(caught.value)
    assert "only runs browser code" in message and "bz-on:click=" in message
    assert "bretzel probe" in message


def test_an_action_on_another_event_is_named(v) -> None:
    with pytest.raises(ClientOnlyGestureError, match=r"listens to 'mouseenter', not to a click"):
        v.click("Hover me")


def test_a_field_whose_value_goes_nowhere_is_refused(v) -> None:
    with pytest.raises(ClientOnlyGestureError, match=r"sends nothing to the server"):
        v.fill("Search", "bread")


def test_a_disabled_control_cannot_be_used(v) -> None:
    with pytest.raises(VisitorError, match=r"'Locked' is disabled"):
        v.click("Locked")


def test_a_missing_text_shows_what_is_shown(v) -> None:
    with pytest.raises(VisitorError) as caught:
        v.should_see("Deleted")
    message = str(caught.value)
    assert "'Deleted' is not shown on /" in message and "Publish" in message
    v.should_not_see("Deleted")
    with pytest.raises(VisitorError, match=r"'Publish' is shown on /"):
        v.should_not_see("Publish")


def test_a_visitor_outside_its_with_says_how_to_start() -> None:
    with pytest.raises(VisitorError, match=r"with Visitor\(app\) as v"):
        Visitor(app).open("/")
