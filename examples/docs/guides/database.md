# Databases

Bretzel has no database layer. You keep the driver or the ORM you already
know, whether that's `sqlite3`, psycopg, SQLAlchemy or something else.
Bretzel only needs to know two things: what to show, which your functions
return, and when the data changed, which you tell it with a topic.

## Reading

A page calls a function that returns rows. Plain functions are fine: when
Bretzel calls one, it runs it in a thread, so a slow query doesn't block
the other visitors.

```python
import sqlite3

from bretzel import ui


def connect():
    db = sqlite3.connect("shop.db")
    db.row_factory = sqlite3.Row
    return db


def customers() -> list[dict]:
    with connect() as db:
        rows = db.execute("select id, name, city from customers order by name")
        return [dict(row) for row in rows]


ui.table(columns=[ui.column("name", label="Name"), ui.column("city", label="City")],
         rows=customers(), row_key="id")
```

Open a connection per call, or take one from your driver's pool. Don't
keep a single connection in a global variable: several visitors use the
app at the same time, each on their own thread.

## Writing, and keeping screens up to date

Bretzel can't see a write to your database. Give the data a name with a
`Topic`, mark the readers with `@reads` and the writers with `@writes`:

```python
import sqlite3

from bretzel.state import Topic, reads, writes

CUSTOMERS = Topic("customers")


def connect():
    return sqlite3.connect("shop.db")


@reads(CUSTOMERS)
def customer_count() -> int:
    with connect() as db:
        return db.execute("select count(*) from customers").fetchone()[0]


@writes(CUSTOMERS)
def rename(customer_id: int, name: str) -> None:
    with connect() as db:
        db.execute("update customers set name = ? where id = ?", (name, customer_id))
```

After `rename` returns without an error, every refreshable part of every
open page that called `customer_count()` is drawn again. That's how the
[tutorial](/tutorial) keeps every screen in step. If the data also changes
outside the app, say from a nightly import, call `refresh(CUSTOMERS)` when
you know it did, or redraw on a timer with `ui.interval`.

## Large tables

Don't load ten thousand rows to show twenty. Give `ui.datatable` a
function: it receives what the reader asked for and runs the query for
that page only.

```python
import sqlite3

from bretzel.components import Query

SORTABLE = {"name", "city", "created"}


def connect():
    db = sqlite3.connect("shop.db")
    db.row_factory = sqlite3.Row
    return db


def load_customers(query: Query) -> tuple[list[dict], int]:
    where, params = "", []
    if query.search:
        where = "where name like ?"
        params.append(f"%{query.search}%")
    order = query.sort_key if query.sort_key in SORTABLE else "name"
    direction = "desc" if query.descending else "asc"
    limit = "" if query.for_export else f"limit {query.per_page} offset {query.offset}"
    with connect() as db:
        total = db.execute(f"select count(*) from customers {where}", params).fetchone()[0]
        rows = db.execute(
            f"select id, name, city, created from customers {where} "
            f"order by {order} {direction} {limit}", params)
        return [dict(row) for row in rows], total
```

The sort column is checked against a fixed list before it goes into the
SQL: it comes from the browser, so never paste it in as it is. The search
goes through a `?` parameter, like any value.

## Bretzel's own state

`PageState`, `SessionState` and the others live in memory unless you give
the app a `state_url`. That's for Bretzel's state, such as who's signed in
or what a page is showing. Your business data, the orders and the
customers, belongs in your own database. See [State](/state).
