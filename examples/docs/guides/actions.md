# Clicks and actions

When someone clicks, types or submits, Bretzel calls one of your Python
functions on the server. The function changes the state or the database,
and the page follows. Some things, like opening a menu, need no server at
all: the end of this page shows how to keep those in the browser.

## A function per event

Components have `on_<event>=` parameters: `on_click`, `on_change`,
`on_input`, `on_submit` and others, listed for each component in the
[catalogue](/components). Give them a function:

```python
from bretzel import ui


def save() -> None:
    ...


ui.button("Save", on_click=save)
```

The function has to be one Bretzel can find again by its name when the
click comes back: a function at the top of a module, a `@staticmethod` or a
`@classmethod`. A lambda, a function defined inside another one, or a
method of an object is refused when the page is drawn, with a message that
says what to write instead.

## Passing an argument

Use `functools.partial`. The arguments travel with the click, so they must
be simple values: strings, numbers, booleans, `None`, lists and dicts.

```python
from functools import partial

from bretzel import ui


def delete_item(item_id: str) -> None:
    ...


for item_id in ("a1", "b2"):
    ui.icon_button("trash-2", tooltip="Delete",
                   on_click=partial(delete_item, item_id))
```

## Reading a form

A parameter named like a field receives its value. A parameter typed with a
state class receives that state, already filled in from the form and
checked by its validators.

```python
from bretzel.state import PageState, field


class Draft(PageState):
    title: str = field(default="")
    price: float = field(default=0.0)


def submit(title: str) -> None:
    ...


def save(form: Draft) -> None:
    ...
```

`ui.input(value=Draft().title)` names its field after the state field, so
there is no `name=` to write. [Forms](/forms) shows a whole form.

## What a function can do

Besides changing state, a function called by a click can:

- show a message: `ui.notification("Saved.", color="success")`;
- send the browser to another page: `redirect("/orders")`;
- draw a part of the page again by hand: `refresh(zone)`, when nothing it
  reads has changed (see [Redrawing the page](/refresh)).

## While it runs

You write nothing for this. When an action takes more than 200 ms, the
control that started it shows it: a spinner in a button, at the end of a
field, a pulse on a checkbox. Pass `loading=False` to turn that off. To show
your own placeholder elsewhere, use `ui.pending`:

```python
from bretzel import ui


def load_report() -> None:
    ...


ui.button("Ping", on_click=load_report, loading=False)
ui.skeleton(visible=ui.pending(load_report))
```

For an action that must not run twice, like a payment, add `@idempotent`.
A second click on the same rendered button is ignored.

```python
from bretzel import idempotent


@idempotent
def charge_card() -> None:
    ...
```

## Staying in the browser

Opening a dialog or a menu changes nothing on the server, so it shouldn't
cost a request. Components that open and close have methods for that: they
return a small instruction that the browser runs by itself.

```python
from bretzel import ui


def delete() -> None:
    ...


with ui.dialog() as confirm:
    ui.text("Delete this item?")
    ui.button("Delete", color="error", on_click=delete)

ui.button("Delete…", on_click=confirm.open())
```

A `ClientState` field works the same way: `panel.open.toggle()` flips it in
the browser, and the parts of the page that read it follow.

```python
from bretzel import ui
from bretzel.state import ClientState, field


class Panel(ClientState):
    open: bool = field(default=False)


panel = Panel()
ui.button("Show details", on_click=panel.open.toggle())
with ui.card(visible=panel.open):
    ui.text("No request was sent.")
```

An `on_click` written as a string of JavaScript is refused. JavaScript of
your own goes in an `AnyWidget`, a module next to your Python file: see
[Your own JavaScript](/javascript).
