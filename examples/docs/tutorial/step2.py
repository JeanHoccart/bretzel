import sqlite3

from bretzel import Bretzel, page, ui


# [database]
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


def equipment():
    with connect() as db:
        rows = db.execute("select * from equipment order by name")
        return [dict(row) for row in rows]


# [/database]


def status(holder, row):
    if holder:
        return ui.badge(f"With {holder}", color="warning")
    return ui.badge("Available", color="success")


@page("/")
def home():
    with ui.container(width="md"), ui.vstack():
        ui.heading("Equipment")
        ui.table(
            columns=[
                ui.column("name", label="Item"),
                ui.column("holder", label="Status", render=status),
            ],
            rows=equipment(),
            row_key="id",
        )


create_table()
app = Bretzel(title="Equipment")
app.include(home)
