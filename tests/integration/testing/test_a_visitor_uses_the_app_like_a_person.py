"""``Visitor`` uses an app as a person does, and the app answers for real.

Each test plays a scenario through the public surface only — ``open``,
``fill``, ``click``, ``check``, ``select``, ``should_see`` — on an app
written here, and reads what the SERVER did: a state echoed on the page,
a zone redrawn, a toast. Nothing is signed by hand: if the visitor stops
sending what the page rendered (the signature, the page id, the CSRF
token, a carrier's value), the server refuses or writes nothing, and the
echo says so.

The two sides of the real-time test hold each other: the second visitor
sees the first one's note, and a visitor that does not read its stream
does not (the redraw comes from the stream, not from a reload).
"""

from __future__ import annotations

from functools import partial

import pytest

from bretzel import Bretzel, layout, page, redirect, refreshable, ui
from bretzel.components import DatatableState
from bretzel.state import AppState, ClientState, PageState, SessionState, field, validator
from bretzel.testing import ClientOnlyGestureError, Visitor, VisitorError

app = Bretzel(secret_key="v" * 32, mode="dev")


# ── A task list: a field, a button, a list that grows and shrinks ───────────


class Draft(PageState):
    title: str = field(default="")


class Tasks(SessionState):
    items: list = field(default_factory=list)


def add_task() -> None:
    draft = Draft()
    Tasks().items = [*Tasks().items, draft.title]
    draft.title = ""
    ui.notification("Task added", on_action=undo_last)


def undo_last() -> None:
    Tasks().items = Tasks().items[:-1]
    ui.notification("Undone", color="success")


def remove_task(index: int) -> None:
    items = list(Tasks().items)
    items.pop(index)
    Tasks().items = items


@refreshable
def task_list() -> None:
    items = Tasks().items
    if not items:
        ui.text("No task yet")
    for index, title in enumerate(items):
        with ui.hstack():
            ui.text(title)
            ui.icon_button("trash", aria_label=f"Remove {title}", on_click=partial(remove_task, index))


@page("/tasks")
def tasks() -> None:
    with ui.form_field(label="Title"):
        ui.input(value=Draft().title)
    ui.button("Add", on_click=add_task)
    task_list()
    ui.link("About", href="/about")


@page("/about")
def about() -> None:
    ui.text("About this app")


# ── Controls whose value goes through their own browser code ────────────────


class Settings(PageState):
    alerts: bool = field(default=False)
    count: int = field(default=1)
    size: str = field(default="s")
    kind: str = field(default="a")


class Local(ClientState):
    agreed: bool = field(default=False)


@refreshable
def settings_echo() -> None:
    s = Settings()
    ui.text(f"alerts={s.alerts} count={s.count} size={s.size} kind={s.kind}")


@page("/settings")
def settings() -> None:
    s = Settings()
    with ui.form_field(label="Alerts"):
        ui.switch(checked=s.alerts)
    with ui.form_field(label="Count"):
        ui.number_input(value=s.count)
    with ui.form_field(label="Size"), ui.radio_group(value=s.size):
        ui.radio("s", label="Small")
        ui.radio("l", label="Large")
    with ui.form_field(label="Kind"):
        ui.select(value=s.kind, options=[("a", "Alpha"), ("b", "Beta")])
    ui.checkbox("I agree", checked=Local().agreed)
    ui.button("Open the help", on_click=ui.dialog().open())
    settings_echo()


# ── What the browser holds back, and what a component sends by itself ───────


class Order(PageState):
    colours: list[str] = field(default_factory=list)
    sizes: list[str] = field(default_factory=list)
    seats: int = field(default=1)
    code: str = field(default="")


class Gate(ClientState):
    name: str = field(default="")
    kind: str = field(default="a")


class Cities(DatatableState):
    pass


@refreshable
def order_echo() -> None:
    o = Order()
    ui.text(f"colours={o.colours} sizes={o.sizes} seats={o.seats} code={o.code}")


@page("/order")
def order() -> None:
    o = Order()
    with ui.form_field(label="Colours"):
        ui.select(value=o.colours, options=["red", "green", "blue"], multiple=True)
    with ui.form_field(label="Sizes"):
        ui.combobox(value=o.sizes, options=["S", "M"], multiple=True)
    with ui.form_field(label="Seats"):
        ui.number_input(value=o.seats, min=1, max=50)
    with ui.form_field(label="Code"):
        ui.input(value=o.code, maxlength=3)
    order_echo()
    with ui.form_field(label="Your name"):
        ui.input(value=Gate().name)
    with ui.form_field(label="Kind"):
        ui.select(value=Gate().kind, options=[("a", "Alpha"), ("b", "Beta")])
    ui.button("Go", on_click=add_task, disabled=Gate().name.strip() == "")
    ui.button("Beta only", on_click=add_task, disabled=Gate().kind != "b")


@refreshable
def city_table() -> None:
    ui.datatable(state=Cities, columns=[ui.column("name", label="Name")], row_key="name",
                 rows=[{"name": f"City {n}"} for n in range(1, 61)])


@page("/cities")
def cities() -> None:
    city_table()


# ── A form with its validation ──────────────────────────────────────────────


class Signup(PageState):
    username: str = field(default="")

    @validator("username")
    def free(self, value: str) -> str:
        if value.strip().lower() == "admin":
            raise ValueError("That name is taken.")
        return value.strip()


def sign_up(form: Signup) -> None:
    if form.errors:
        return
    ui.notification(f"Welcome {form.username}")
    form.username = ""


@refreshable
def signup_card() -> None:
    form = Signup()
    with ui.form(on_submit=sign_up):
        with ui.form_field(label="Username"):
            ui.input(value=form.username)
        ui.button("Sign up", type="submit")


@page("/signup")
def signup() -> None:
    signup_card()


# ── Redirections: with and without a shared layout ─────────────────────────


@layout
def shell() -> None:
    ui.text("The shell")
    ui.outlet()


def go_inside() -> None:
    redirect("/inside/b")


def go_out() -> None:
    redirect("/about")


@page("/inside/a", layout=shell)
def inside_a() -> None:
    ui.button("Next", on_click=go_inside)
    ui.button("Leave", on_click=go_out)


@page("/inside/b", layout=shell)
def inside_b() -> None:
    ui.text("Second page")


# ── A board two people share ────────────────────────────────────────────────


class Board(AppState):
    notes: list = field(default_factory=list)


class Note(PageState):
    text: str = field(default="")


def post_note() -> None:
    Board().notes = [*Board().notes, Note().text]
    Note().text = ""


@refreshable
def board_notes() -> None:
    for note in Board().notes:
        ui.text(note)
    ui.text(f"{len(Board().notes)} notes")


@page("/board")
def board() -> None:
    with ui.form_field(label="Note"):
        ui.input(value=Note().text)
    ui.button("Post", on_click=post_note)
    board_notes()


for routable in (tasks, about, settings, signup, inside_a, inside_b, board, order, cities):
    app.include(routable)


# ── The scenarios ───────────────────────────────────────────────────────────


def test_a_task_is_added_then_removed() -> None:
    with Visitor(app) as v:
        v.open("/tasks")
        v.should_see("No task yet")
        v.fill("Title", "Buy bread")
        v.click("Add")
        v.should_see("Buy bread")
        v.should_not_see("No task yet")
        v.should_see("Task added")
        v.click("Remove Buy bread")
        v.should_see("No task yet")


def test_a_toast_action_posts_and_the_toast_goes() -> None:
    with Visitor(app) as v:
        v.open("/tasks")
        v.fill("Title", "Call Ada")
        v.click("Add")
        v.click("Undo")
        v.should_see("Undone")
        v.should_not_see("Task added")
        v.should_see("No task yet")
        v.click("Dismiss notification")
        v.should_not_see("Undone")


def test_a_session_keeps_its_list_and_another_visitor_does_not_see_it() -> None:
    with Visitor(app) as one, Visitor(app) as two:
        one.open("/tasks")
        one.fill("Title", "Mine")
        one.click("Add")
        one.open("/tasks")
        one.should_see("Mine")
        two.open("/tasks")
        two.should_not_see("Mine")


def test_each_control_writes_its_state() -> None:
    with Visitor(app) as v:
        v.open("/settings")
        v.should_see("alerts=False count=1 size=s kind=a")
        v.check("Alerts")
        v.should_see("alerts=True")
        v.check("Alerts", False)
        v.should_see("alerts=False")
        v.click("Alerts")
        v.should_see("alerts=True")
        v.fill("Count", "7")
        v.should_see("count=7")
        v.check("Large")
        v.should_see("size=l")
        v.select("Size", "Small")
        v.should_see("size=s")
        v.select("Kind", "Beta")
        v.should_see("kind=b")


def test_a_client_state_box_rides_the_next_action() -> None:
    """A ``ClientState`` box posts nothing itself: its value lives in the
    client store, which the next action carries (``injectParameters``)."""
    with Visitor(app) as v:
        v.open("/settings")
        v.check("I agree")
        assert v._page is not None and v._page.store["Local.default.agreed"] is True


def test_a_list_that_takes_several_adds_one() -> None:
    with Visitor(app) as v:
        v.open("/order")
        v.select("Colours", "red")
        v.select("Colours", "blue")
        v.should_see("colours=['red', 'blue']")
        v.select("Colours", "red")  # already chosen: nothing moves
        v.should_see("colours=['red', 'blue']")
        v.select("Sizes", "M")
        v.should_see("sizes=['M']")


def test_a_field_keeps_its_bounds() -> None:
    with Visitor(app) as v:
        v.open("/order")
        v.fill("Seats", "999")
        v.should_see("seats=50")
        v.fill("Seats", "0")
        v.should_see("seats=1 ")
        v.fill("Seats", "7")
        v.should_see("seats=7")
        v.fill("Code", "ABCDEF")
        v.should_see("code=ABC")
        v.should_not_see("ABCD")


def test_a_button_the_browser_disables_is_not_clicked() -> None:
    """``disabled=`` bound to a ``ClientState``: the page is rendered
    without ``disabled``, and the browser sets it from the value it holds."""
    with Visitor(app) as v:
        v.open("/order")
        with pytest.raises(VisitorError, match="'Go' is disabled"):
            v.click("Go")
        v.fill("Your name", "  ")
        with pytest.raises(VisitorError, match="'Go' is disabled"):
            v.click("Go")
        v.fill("Your name", "Ada")
        v.click("Go")
        v.should_see("Task added")
        with pytest.raises(VisitorError, match="'Beta only' is disabled"):
            v.click("Beta only")
        v.select("Kind", "Beta")
        v.click("Beta only")


def test_a_table_turns_its_pages() -> None:
    with Visitor(app) as v:
        v.open("/cities")
        v.should_see("City 1")
        with pytest.raises(VisitorError, match="'Previous page' is disabled"):
            v.click("Previous page")
        v.click("Next page")
        v.should_see("City 21")
        v.should_not_see("City 20")
        v.click("3")
        v.should_see("City 60")
        with pytest.raises(VisitorError, match="'Next page' is disabled"):
            v.click("Next page")
        v.click("Previous page")
        v.should_see("City 21")


def test_a_secure_cookie_keeps_the_session() -> None:
    secure = Bretzel(secret_key="s" * 32, mode="dev", secure_cookies=True)
    secure.include(tasks)
    with Visitor(secure) as v:
        v.open("/tasks")
        v.fill("Title", "Buy bread")
        v.click("Add")
        v.should_see("Buy bread")


def test_a_dialog_opened_in_the_browser_is_refused() -> None:
    with Visitor(app) as v:
        v.open("/settings")
        with pytest.raises(ClientOnlyGestureError, match="only runs browser code"):
            v.click("Open the help")


def test_a_form_shows_its_errors_then_submits() -> None:
    with Visitor(app) as v:
        v.open("/signup")
        v.fill("Username", "admin")
        v.click("Sign up")
        v.should_see("That name is taken.")
        v.fill("Username", "grace")
        v.click("Sign up")
        v.should_not_see("That name is taken.")
        v.should_see("Welcome grace")


def test_a_link_and_two_redirections_are_followed() -> None:
    with Visitor(app) as v:
        v.open("/tasks")
        v.click("About")
        assert v.url == "/about"
        v.should_see("About this app")
        v.open("/inside/a")
        v.click("Next")                 # same layout: HX-Location
        assert v.url == "/inside/b"
        v.should_see("Second page")
        v.should_see("The shell")
        v.open("/inside/a")
        v.click("Leave")                # another layout: HX-Redirect
        assert v.url == "/about"
        v.should_not_see("The shell")


def test_a_second_visitor_sees_the_first_ones_note() -> None:
    with Visitor(app) as ada, Visitor(app) as bob:
        ada.open("/board")
        bob.open("/board")
        ada.fill("Note", "hello")
        ada.click("Post")
        bob.should_see("hello")
        bob.should_see("1 notes")
        bob.fill("Note", "back")
        bob.click("Post")
        ada.should_see("back")


def test_without_its_stream_the_second_visitor_stays_behind(monkeypatch) -> None:
    """The other side: the redraw above comes from the ``state-dirty``
    stream. A visitor that does not read it keeps the zone it had."""
    with Visitor(app) as ada, Visitor(app) as bob:
        ada.open("/board")
        bob.open("/board")
        monkeypatch.setattr(bob, "_catch_up", lambda: None)
        ada.fill("Note", "unseen")
        ada.click("Post")
        bob.should_see("0 notes")
        bob.should_not_see("unseen")
