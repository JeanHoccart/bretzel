import sqlite3
from functools import partial

from bretzel import Bretzel, page, refreshable, ui
from bretzel.state import SessionState, Topic, field, reads, writes

TEAM = ["Ana", "Camille", "Paul", "Thomas"]
LOANS = Topic("loans")


class Me(SessionState):
    name: str = field(default="")


def connect():
    db = sqlite3.connect("loans.db")
    db.row_factory = sqlite3.Row
    return db


def create_table():
    with connect() as db:
        db.execute("""create table if not exists equipment (
            id integer primary key, name text not null, holder text)""")
        if not db.execute("select count(*) from equipment").fetchone()[0]:
            db.executemany("insert into equipment (name) values (?)", [
                ("Camera",), ("Conference speaker",),
                ("Laptop for visitors",), ("Projector",),
            ])


@reads(LOANS)
def equipment():
    with connect() as db:
        rows = db.execute("select * from equipment order by name")
        return [dict(row) for row in rows]


@writes(LOANS)
def take(item_id: int):
    with connect() as db:
        db.execute("update equipment set holder = ? where id = ?",
                   (Me().name, item_id))


@writes(LOANS)
def give_back(item_id: int):
    with connect() as db:
        db.execute("update equipment set holder = null where id = ?",
                   (item_id,))


def status(holder, row):
    if holder:
        return ui.badge(f"With {holder}", color="warning")
    return ui.badge("Available", color="success")


def action(value, row):
    if row["holder"]:
        return ui.button("Give back", size="sm", variant="outline",
                         attrs={"aria-label": f"Give back the {row['name']}"},
                         on_click=partial(give_back, row["id"]))
    return ui.button("Take", size="sm", disabled=not Me().name,
                     attrs={"aria-label": f"Take the {row['name']}"},
                     on_click=partial(take, row["id"]))


@refreshable
def equipment_table():
    ui.table(
        columns=[
            ui.column("name", label="Item"),
            ui.column("holder", label="Status", render=status),
            ui.column("", align="right", render=action),
        ],
        rows=equipment(),
        row_key="id",
    )


@page("/")
def home():
    with ui.container(width="md"), ui.vstack():
        ui.heading("Equipment")
        with ui.form_field(label="You are"):
            ui.select(options=TEAM, value=Me().name, placeholder="Pick your name")
        equipment_table()


create_table()
app = Bretzel(title="Equipment")
app.include(home)
