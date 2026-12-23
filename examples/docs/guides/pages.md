# Pages and layout

A screen is a Python function that calls components. Containers like a
card or a stack open with `with`, and what you write inside goes in them.
Then you give the screen an address, share a frame between screens, and
choose what scrolls.

## Components

Every component is a function of `ui`. The ones that hold others are used
with `with`:

```python
from bretzel import ui

with ui.card(), ui.vstack(gap="sm"):
    ui.heading("Profile", level=2)
    ui.text("Member since 2024", color="muted")
    ui.button("Edit")
```

There are over a hundred: fields, menus, dialogs, tables, charts. The
[catalogue](/components) lists each one with its parameters, and the
[gallery](https://ui.bretzel-py.dev) shows them. From a terminal,
`bretzel describe button` prints the same card for the version you
installed.

## A page

`@page` gives a function an address. The function draws the page from the
data, top to bottom: you never change the screen by hand, you change the
data and the page follows.

```python
from bretzel import Bretzel, page, ui


@page("/profile", title="Profile")
def profile() -> None:
    ui.heading("Profile", level=1)


app = Bretzel(title="My app")
app.include(profile)
```

`app.include` takes functions or whole modules, and finds every page in
them, along with everything else marked the same way: downloads, sign-in
doors, handlers. Nothing is added by being imported, so a page left out of
`app.include` answers 404. A part of the address can be a parameter, which the function
receives with its type:

```python
from bretzel import page, ui


@page("/orders/{order_id}")
def order(order_id: int) -> None:
    ui.heading(f"Order {order_id}", level=1)
```

## A frame shared by pages

A `@layout` draws what several pages have in common, like a menu, and
puts `ui.outlet()` where each page goes.

```python
from bretzel import layout, page, ui


@layout
def shell() -> None:
    with ui.navbar():
        with ui.navbar_section(side="left"):
            ui.text("My app", weight="semibold")
        with ui.navbar_section(side="right"):
            ui.navbar_item("Orders", href="/orders")
            ui.navbar_item("Customers", href="/customers")
    with ui.container(classes="py-8"):
        ui.outlet()


@page("/orders", layout=shell)
def orders() -> None:
    ui.heading("Orders", level=1)
```

Going from one page to the next only swaps what's in the outlet, so the
frame doesn't flicker. The recipe [Pages with a
navbar](/recipes/navbar-pages) is a complete example.

## What scrolls

By default the whole page scrolls, like most websites. That's the right
choice for a page you read from top to bottom.

A tool often wants a menu that stays put while the content moves. For
that, put the frame in a `ui.viewport`, which fills the window and never
scrolls, and the content in a `ui.pane`, which scrolls on its own:

```python
from bretzel import layout, ui


@layout
def shell() -> None:
    with ui.viewport():
        with ui.sidebar():
            ui.sidebar_item("Orders", icon="package", href="/orders")
        with ui.pane(padding="lg"):
            ui.outlet()
```

These docs are built that way. Everything that can grow must then live in
a pane: whatever sits directly in the viewport and doesn't fit is cut off,
with no scrollbar. Two lists side by side that scroll each on their own
are two panes in a row; give the row `classes="flex-1 min-h-0"` so it
takes the height left.

## Phones

`Screen().is_mobile` says whether the page is drawn for a narrow screen,
so a layout can choose, for example, a sidebar that slides over the page
instead of one that stays open.

```python
from bretzel import Screen, layout, ui


@layout
def shell() -> None:
    mobile = Screen().is_mobile
    with ui.viewport():
        with ui.sidebar(collapsible="overlay" if mobile else "rail",
                        open=not mobile):
            ui.sidebar_item("Orders", icon="package", href="/orders")
        with ui.pane():
            ui.outlet()
```

## Errors and files

`@error_page(404)` draws what a missing page shows. `@download("/export.csv")`
gives a function an address that returns a file instead of a page: see
[Browser features](/browser).
