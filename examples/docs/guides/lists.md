# Lists and tables

Most screens show a collection. Bretzel has a plain table for a few dozen
rows, a loop for cards, and a data table for thousands of rows that sort,
filter and page through on the server.

## A table

`ui.table` takes a list of dicts and one `ui.column` per key. `render=`
draws a cell as something other than text: it receives the value and the
whole row, and returns a component.

```python
from bretzel import ui

PEOPLE = [
    {"id": 1, "name": "Ana", "team": "Sales", "active": True},
    {"id": 2, "name": "Paul", "team": "Support", "active": False},
]


def status(active, row):
    if active:
        return ui.badge("Active", color="success")
    return ui.badge("Away")


ui.table(
    columns=[
        ui.column("name", label="Name"),
        ui.column("team", label="Team"),
        ui.column("active", label="Status", render=status),
    ],
    rows=PEOPLE,
    row_key="id",
)
```

`row_key` names the key that identifies a row. Give it whenever rows can
move, so that a redraw keeps each row's state with the right row.

## A loop

For cards or anything that isn't a table, write the loop yourself with
`ui.each`. The `key` plays the same part as `row_key`: if the first task is
deleted, an open menu or a ticked box stays with its own task instead of
sliding to the next one.

```python
from bretzel import ui

TASKS = [{"id": 7, "title": "Call the bank"}, {"id": 9, "title": "Book the room"}]

for task in ui.each(TASKS, key="id"):
    with ui.card():
        ui.text(task["title"])
```

A plain `for` is fine for a list written in the code that never changes.

## Filtering as you type

`ui.filter_each` hides the items that don't match what's typed, in the
browser, with no request. It suits lists that fit on one page.

```python
from bretzel import ui
from bretzel.state import ClientState, field

FRUITS = ["Apple", "Apricot", "Banana", "Cherry", "Fig"]


class Search(ClientState):
    query: str = field(default="")


search = Search()
ui.input(value=search.query, placeholder="Filter…", clearable=True)
for fruit in ui.filter_each(FRUITS, query=search.query, text=str, key=str,
                            empty=lambda: ui.text("Nothing matches.")):
    ui.text(fruit)
```

`ui.paginate_each` works the same way for pages, with a `ui.pagination`
to move between them. Both draw every item and only show some, so they
stop being a good idea past a few hundred.

## A data table

`ui.datatable` sorts, filters, searches, pages and exports to CSV. It
keeps what the reader chose (the sort, the page, the search) in a state
class of its own, one per table:

```python
from bretzel import refreshable, ui
from bretzel.components import DatatableState, Query

ORDERS = [{"id": n, "customer": f"Customer {n}", "total": n * 12.5}
          for n in range(1, 501)]


class OrdersTable(DatatableState, scope="session", addressable=True):
    pass


def load_orders(query: Query) -> tuple[list[dict], int]:
    rows = [row for row in ORDERS
            if query.search.lower() in row["customer"].lower()]
    rows.sort(key=lambda row: row[query.sort_key or "id"],
              reverse=query.descending)
    end = None if query.for_export else query.offset + query.per_page
    return rows[query.offset:end], len(rows)


@refreshable
def orders() -> None:
    ui.datatable(
        state=OrdersTable,
        columns=[
            ui.column("id", label="Order", sortable=True),
            ui.column("customer", label="Customer", sortable=True),
            ui.column("total", label="Total", align="right", sortable=True),
        ],
        rows=load_orders,
        row_key="id",
        exportable=True,
        export_filename="orders.csv",
    )
```

The table sits in a `@refreshable` function: when the reader sorts, searches
or turns a page, that function is drawn again. A table with any of those
controls outside one is refused, with a message that says so.

`rows=` takes a list, or a function that receives the reader's `Query`
(`search`, `sort_key`, `descending`, `offset`, `per_page`, `filters`) and
returns one page of rows and the count of all the rows that match. With a database, that
function is where the `ORDER BY`, `LIMIT` and `OFFSET` go, so the server
only reads the rows it shows. [Databases](/database) has an example. On
an export, `query.for_export` is true: return every row.

`addressable=True` puts the sort, page and search in the address, so a
link to the table opens it as it was.

Each `ui.column` takes `sortable=True`, `filter=True` (a menu of the
column's values), `align=`, `width=`, and `hide_below=` to hide it on
narrow screens.
