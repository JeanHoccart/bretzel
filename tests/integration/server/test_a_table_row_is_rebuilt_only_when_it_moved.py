"""A ``ui.table`` cell is rebuilt only when something it depends on moved.

When an action redraws a list, the cells that did not move are taken back as
their last render gave them (``render/row_memo.py``), kept by their
column: a table that shows other columns takes back the cells of those it
still shows. Taken back, a cell must still be right: its reads keep its zone
subscribed, its buttons are signed for this render, and a cell whose build
left a trace in the request is never kept. A cell is shared by every session
unless it read something of its own: then it is kept for that session alone.

Builds are counted by a column's ``render=``: one call per cell built.
"""

from __future__ import annotations

import re
import sys
import threading
import time
from collections import Counter
from functools import partial

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, Screen, auth, page, refresh, refreshable, ui
from bretzel.render.row_memo import RowMemo, columns_print, print_of
from bretzel.runtime.protocol import SCREEN_COOKIE
from bretzel.server.handlers import encode_action_id, encode_args, sign_action
from bretzel.state import AppState, SessionState, field
from tests._carriers import carriers_of
from tests._carriers import post as carrier_post
from tests._session import session_of, zones_header

app = Bretzel(secret_key="memo-test-secret-key-0123456789ab", mode="prod")

#: Calls of the counting column, per row id — one per cell built.
builds: Counter = Counter()
#: Calls of the star column, per row id.
stars: Counter = Counter()
#: Calls of the column that obtains a state, per row id.
obtains: Counter = Counter()
#: Calls of the columns that ask about their session, per column.
asks: Counter = Counter()
#: What the screen column shows.
SCREENS = re.compile(r">(phone|desk)<")
ROWS = [{"id": i, "name": f"row {i}"} for i in range(5)]


class View(SessionState):
    starred: int = field(default=-1)
    other: int = field(default=0)
    narrow: bool = field(default=False)


class Picked(AppState):
    ids: list = field(default_factory=list)


class OnlyInCells(SessionState):
    flag: bool = field(default=False)


def counted(value, row):
    builds[row["id"]] += 1
    return ui.text(value)


def star(value, row):
    stars[row["id"]] += 1
    return ui.text("★" if View().starred == row["id"] else "·")


def pick(row_id: int) -> None:
    Picked().ids = [*Picked().ids, row_id]


def picker(value, row):
    return ui.button("pick", on_click=partial(pick, row["id"]), id=f"pick-{row['id']}")


def first_obtains(value, row):
    # Obtained here for the first time: the first row's build leaves a trace.
    obtains[row["id"]] += 1
    return ui.text("x" if OnlyInCells().flag else "-")


def screen_cell(value, row):
    asks["screen"] += 1
    return ui.text("phone" if Screen().is_mobile else "desk")


def who_cell(value, row):
    asks["who"] += 1
    return ui.text(auth.user_id() or "anonymous")


def save_note(row_id: int, note: str = "") -> None:
    """Never posted here: the form is there for the token it carries."""


def form_cell(value, row):
    asks["form"] += 1
    with ui.form(on_submit=partial(save_note, row["id"])) as form:
        ui.input(name="note", placeholder="Note")
    return form


COLUMNS = [
    ui.column("name", label="Name", render=counted),
    ui.column("id", label="Star", render=star),
    ui.column("id", label="Pick", render=picker),
]


#: What a narrow list shows: the star column is left out.
NARROW = [COLUMNS[0], COLUMNS[2]]


@refreshable
def listing() -> None:
    View().other  # the zone reads it; no row does
    ui.table(columns=NARROW if View().narrow else COLUMNS, rows=[dict(r) for r in ROWS],
             row_key="id")


@refreshable
def traced() -> None:
    ui.table(columns=[ui.column("name", render=counted), ui.column("id", render=first_obtains)],
             rows=[dict(r) for r in ROWS], row_key="id")


def touch_other() -> None:
    View().other += 1


def rename(row_id: int) -> None:
    ROWS[row_id]["name"] = f"renamed {row_id}"
    refresh(listing)


def star_row(row_id: int) -> None:
    View().starred = row_id


def narrow(on: bool) -> None:
    View().narrow = on


@page("/")
def home() -> None:
    listing()


@page("/traced")
def traced_page() -> None:
    traced()


@refreshable
def asking() -> None:
    ui.table(columns=[ui.column("name", render=counted), ui.column("id", render=screen_cell),
                      ui.column("id", render=who_cell), ui.column("id", render=form_cell)],
             rows=[dict(r) for r in ROWS], row_key="id")


@page("/asks")
def asks_page() -> None:
    asking()


app.include(__name__)


def post(client: TestClient, handler, *args) -> None:
    fn = partial(handler, *args) if args else handler
    action_id, blob = encode_action_id(handler), encode_args(fn)
    ts = str(int(time.time()))
    response = client.post(f"/_bretzel/action/{action_id}", headers={
        "X-Bz-Sig": sign_action(app.config._action_key, action_id, blob, ts=ts,
                                session_id=session_of(client)),
        "X-Bz-Ts": ts, **zones_header(client.page_html)}, data={"_args": blob})
    assert response.status_code == 200, response.text[:300]


@pytest.fixture
def client():
    for i, row in enumerate(ROWS):
        row["name"] = f"row {i}"
    with TestClient(app) as c:
        c.page_html = c.get("/").text  # what the browser holds: its zones, proven
        builds.clear()
        stars.clear()
        obtains.clear()
        yield c


def test_a_redraw_that_moves_no_row_rebuilds_none(client) -> None:
    post(client, touch_other)
    assert sum(builds.values()) == 0, builds


def test_a_changed_row_alone_is_rebuilt(client) -> None:
    post(client, rename, 2)
    assert builds == Counter({2: 1})


def test_a_state_every_row_reads_rebuilds_the_cells_that_read_it(client) -> None:
    post(client, star_row, 3)
    assert stars == Counter(dict.fromkeys(range(5), 1))
    assert sum(builds.values()) == 0, builds  # the name cells read no state


def test_a_table_that_shows_other_columns_rebuilds_no_cell_it_kept(client) -> None:
    post(client, narrow, True)
    assert sum(builds.values()) == 0, builds
    post(client, narrow, False)  # the star cells come back from the first render
    assert sum(builds.values()) == 0 and sum(stars.values()) == 0, (builds, stars)


def test_a_taken_back_row_is_signed_for_this_render(client) -> None:
    html = client.get("/").text  # every row taken back
    assert sum(builds.values()) == 0
    button = next(c for c in carriers_of(html, pick) if c.get("id") == "pick-4")
    assert button["data-bz-ts"] == re.search(r'data-bz-ts="(\d+)"', html).group(1)
    # Signed for this render: the server takes it (204, nothing to swap).
    assert carrier_post(client, button).status_code in (200, 204)


def test_a_cell_that_leaves_a_trace_is_never_kept(client) -> None:
    client.get("/traced")
    builds.clear()
    obtains.clear()
    client.get("/traced")
    # The first row's cell obtains a state for the first time: rebuilt each
    # time. Its neighbour left no trace: taken back.
    assert obtains == Counter({0: 1}), obtains
    assert sum(builds.values()) == 0, builds


def test_a_new_session_takes_back_the_cells_every_session_shares(client) -> None:
    client.cookies.clear()  # another session, which has never seen the list
    client.get("/")
    # The name reads nothing: built once, for every session. The star reads
    # a session's state: built again for this one.
    assert sum(builds.values()) == 0, builds
    assert stars == Counter(dict.fromkeys(range(5), 1)), stars


def test_a_cell_that_asks_about_its_session_is_kept_for_it_alone(client) -> None:
    def shown(html: str) -> tuple[list[str], set[str]]:
        tokens = {c["form"]["token"] for c in carriers_of(html, save_note)}
        return SCREENS.findall(html), tokens

    client.cookies.clear()
    client.cookies.set(SCREEN_COOKIE, "1,0")
    screens, phone_tokens = shown(client.get("/asks").text)
    assert screens == ["phone"] * 5 and phone_tokens  # one token: the five forms sign alike
    asks.clear()
    builds.clear()
    client.get("/asks")
    assert asks == Counter(), "kept for the session that built it"

    client.cookies.clear()  # another session, on a desktop
    screens, desk_tokens = shown(client.get("/asks").text)
    assert screens == ["desk"] * 5, "the cell built for another session's screen was served"
    assert desk_tokens and not desk_tokens & phone_tokens, (
        "a form token signed for another session was served: its post would be refused"
    )
    assert asks == Counter(screen=5, who=5, form=5), asks
    assert sum(builds.values()) == 0, builds


def test_without_the_memo_every_row_is_rebuilt(client, monkeypatch) -> None:
    """The licit side: the counts above come from the memo, not the bench."""
    monkeypatch.setattr(type(app), "row_memo", property(lambda self: None))
    post(client, touch_other)
    assert builds == Counter(dict.fromkeys(range(5), 1))


def test_the_row_print_still_bites() -> None:
    assert print_of({"a": 1}) == print_of({"a": 1})
    assert print_of({"a": 1}) != print_of({"a": 2})
    assert print_of(object()) is None


def test_the_columns_print_still_bites() -> None:
    assert columns_print(COLUMNS) == columns_print(list(COLUMNS))
    unprintable = object()
    assert columns_print([ui.column("name", render=lambda v, r, k=unprintable: v)]) is None


def test_the_memo_drops_the_oldest_cell() -> None:
    memo = RowMemo(max_cells=2)
    for key in "abc":
        memo.put(key, key)
    assert memo.get("a") is None
    assert memo.get("c") == "c"


def test_the_memo_holds_under_threads_side_by_side() -> None:
    """The zones of a request render in the threads of the pool: a read
    and an eviction crossing each other must not raise (``KeyError`` on
    the move to the end, without the lock)."""
    memo = RowMemo(max_cells=8)
    failures: list[BaseException] = []

    def churn(offset: int) -> None:
        try:
            for i in range(20_000):
                key = (offset + i) % 24
                memo.put(key, key)
                memo.get((key + 7) % 24)
        except BaseException as exc:  # collected for the assert
            failures.append(exc)

    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        threads = [threading.Thread(target=churn, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        sys.setswitchinterval(interval)
    assert not failures, failures[:1]
