# Drag and drop

Reordering a list, or moving a card from one column to another. The
browser does the gesture, then calls your function with what moved and
where. Your function decides whether to apply it.

## Zones and items

A `ui.dropzone` is a place that takes items. A `ui.draggable` is an item
that can be picked up. Both are used with `with`.

```python
from bretzel import refreshable, ui
from bretzel.components import Move
from bretzel.state import AppState, field


class Board(AppState):
    columns: dict = field(default_factory=lambda: {
        "todo": [{"id": 1, "title": "Write the brief"}, {"id": 2, "title": "Call Ana"}],
        "done": [{"id": 3, "title": "Book the room"}],
    })


def move_task(move: Move) -> None:
    board = Board()
    columns = {name: list(tasks) for name, tasks in board.columns.items()}
    task = next(t for t in columns[move.from_zone] if str(t["id"]) == move.item_key)
    columns[move.from_zone].remove(task)
    columns[move.to_zone].insert(move.to_index, task)
    board.columns = columns


@refreshable
def tasks_board() -> None:
    with ui.hstack(gap="md", align="start"):
        for column, tasks in Board().columns.items():
            with ui.dropzone(name=column, accepts=["task"], on_move=move_task):
                for task in ui.each(tasks, key="id"):
                    with ui.draggable(group="task"), ui.card():
                        ui.text(task["title"])
```

A zone always lets its own items be reordered. To take items from another
zone, it lists their `group` in `accepts`.

## What your function receives

One `Move`, with five fields:

- `item_key`: the key of the item that moved, the one `ui.each` was given.
  It's always a string, so compare it as one if your ids are numbers.
- `from_zone` and `to_zone`: the `name` of the zones.
- `from_index` and `to_index`: its position before and after.

Save the change in your data, or return without doing anything to refuse
it. If the change goes to a database, mark the function `@writes` so the
other screens follow (see [Databases](/database)).

## Other behaviours

- `holds="one"`: a zone with a single place, where a drop replaces what's
  there.
- `terminal=True`: the drop is reported but the item isn't put in the
  zone. Use it for an archive or a bin.
- `locked=True`: items can't leave the zone, but it still accepts new
  ones.
- `handle=True` on a `ui.draggable`: the item is picked up only by its
  grip. Use it when the item holds buttons or fields, so clicking them
  doesn't start a drag.

```python
from bretzel import ui
from bretzel.components import Move


def archive_task(move: Move) -> None:
    print("archive", move.item_key)


with ui.dropzone(name="archive", accepts=["task"], locked=True,
                 terminal=True, on_move=archive_task):
    ui.text("Drop here to archive", color="muted")
```

The [Kanban demo](https://demo.bretzel-py.dev/) is built this way: cards
move between columns, each column has a limit the server enforces, and a
zone archives.
