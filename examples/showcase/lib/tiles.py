"""The home page's tiles: each component, live, in the space of a card.

One entry per page of the catalogue that has something to show in a small
box. The others (a layout, a sidebar, a scheduler need more room) are
listed by name under their group.
"""

from collections.abc import Callable
from datetime import date

from bretzel import ui
from examples.showcase.lib.preview import WEEKLY

COUNTRIES = ["France", "Germany", "Italy", "Portugal", "Spain"]
TREND = [18, 22, 19, 27, 31, 29, 36]


def buttons() -> None:
    with ui.hstack(gap="sm", wrap=True, justify="center"):
        ui.button("Save")
        ui.button("Preview", variant="outline")
        ui.button("Delete", color="error", variant="soft")


def icon_buttons() -> None:
    with ui.hstack(gap="sm"):
        ui.icon_button("pencil", tooltip="Edit")
        ui.icon_button("copy", variant="soft", tooltip="Copy")
        ui.icon_button("ellipsis", variant="ghost", tooltip="More")


def field_with_hint() -> None:
    with ui.form_field(label="Email", hint="We only write about your order."):
        ui.input(type="email", icon_left="mail", placeholder="ada@company.com")


def radios() -> None:
    with ui.radio_group(name="delivery", value="standard"):
        ui.radio("standard", label="Standard, 3 to 5 days")
        ui.radio("express", label="Express, next day")


def toggles() -> None:
    with ui.toggle_group(value="board"):
        ui.toggle_button("board", label="Board", icon="columns-3")
        ui.toggle_button("list", label="List", icon="list")


def switches() -> None:
    with ui.vstack(gap="sm"):
        ui.switch(label="Weekly digest", checked=True)
        ui.switch(label="Mentions")


def checkboxes() -> None:
    with ui.vstack(gap="sm"):
        ui.checkbox(label="Invoice sent", checked=True)
        ui.checkbox(label="Payment received")


def badges() -> None:
    with ui.hstack(gap="sm", wrap=True, justify="center"):
        ui.badge("Paid", color="success", variant="soft")
        ui.badge("Pending", color="warning", variant="soft")
        ui.badge("Overdue", color="error", variant="soft")


def avatars() -> None:
    with ui.hstack(gap="sm"):
        ui.avatar(name="Ada Lovelace")
        ui.avatar(name="Alan Turing", color="secondary")
        ui.avatar(name="Grace Hopper", color="success")


def skeletons() -> None:
    with ui.hstack(gap="md"):
        ui.skeleton(variant="circle", width="40px", height="40px")
        ui.skeleton(variant="text", width="140px")


def saved() -> None:
    ui.notification("Your changes have been saved.", color="success")


def dialog() -> None:
    box = ui.dialog(title="Delete this project?", width="sm")
    with box, ui.vstack(gap="md"):
        ui.text("Its 14 boards go with it.", color="muted")
        with ui.hstack(gap="sm", justify="end"):
            ui.button("Cancel", variant="ghost", on_click=box.close())
            ui.button("Delete", color="error", on_click=box.close())
    ui.button("Open a dialog", variant="outline", on_click=box.open())


def drawer() -> None:
    panel = ui.drawer(title="Order 10482", side="right")
    with panel, ui.vstack(gap="sm"):
        ui.text("Placed on 12 March, shipped the next day.", color="muted")
        ui.button("Close", variant="outline", on_click=panel.close())
    ui.button("Open a drawer", variant="outline", on_click=panel.open())


def dropdown() -> None:
    with ui.dropdown(trigger=ui.button("Actions", variant="outline",
                                       icon_right="chevron-down")):
        ui.dropdown_item(label="Rename", icon_left="pencil")
        ui.dropdown_item(label="Duplicate", icon_left="copy")
        ui.dropdown_item(label="Move to trash", icon_left="trash-2", color="error")


def popover() -> None:
    with ui.popover(trigger=ui.button("What is this?", variant="outline")):
        ui.text("Revenue from last year's customers today, divided by what "
                "they paid a year ago.", classes="max-w-64")


def tabs() -> None:
    with ui.tabs(value="profile", name="tile_tabs", classes="w-full"):
        ui.tab("profile", label="Profile", icon="user")
        ui.tab("billing", label="Billing", icon="credit-card")
        with ui.tab_panel("profile"):
            ui.text("Ada Lovelace, Head of Analytics", color="muted")
        with ui.tab_panel("billing"):
            ui.text("Team plan, 12 seats", color="muted")


def card() -> None:
    with ui.card(classes="w-full"), ui.hstack(justify="between"):
        with ui.vstack(gap="none"):
            ui.text("Website redesign", weight="medium")
            ui.text("14 boards", size="sm", color="muted")
        ui.badge("On track", color="success", variant="soft")


def cells() -> None:
    with ui.grid(cols=3, gap="sm", classes="w-full"):
        for number in range(1, 7):
            with ui.card(padding="sm"):
                ui.text(str(number), align="center")


def divided() -> None:
    with ui.vstack(gap="sm", classes="w-full"):
        ui.text("Subtotal: €120")
        ui.divider()
        ui.text("Total: €144", weight="medium")


def files() -> None:
    with (ui.tree(value="invoices.py", expanded=["app"], classes="w-full"),
          ui.tree_node("app", label="app", icon="folder")):
        ui.tree_node("invoices.py", label="invoices.py", icon="file-code")
        ui.tree_node("main.py", label="main.py", icon="file-code")


def questions() -> None:
    with ui.accordion(value="trial", collapsible=True, classes="w-full"):
        with ui.accordion_item("trial", label="How long is the trial?"):
            ui.text("Fourteen days.", color="muted")
        with ui.accordion_item("vat", label="Is VAT included?"):
            ui.text("No, it is added at checkout.", color="muted")


def invoices() -> None:
    ui.table(columns=[ui.column("id", label="Invoice"),
                      ui.column("amount", label="Amount", align="right")],
             rows=[{"id": "INV-2041", "amount": "€4,280"},
                   {"id": "INV-2040", "amount": "€1,150"}],
             row_key="id", classes="w-full")


def marked() -> None:
    with ui.text():
        ui.text("The invoice for ")
        ui.mark("Northwind")
        ui.text(" was paid.")


def icons() -> None:
    with ui.hstack(gap="md"):
        for name in ("rocket", "heart", "calendar", "truck", "bell"):
            ui.icon(name)


#: The page's slug → what its tile draws.
TILES: dict[str, Callable[[], object]] = {
    "button": buttons,
    "icon-button": icon_buttons,
    "link": lambda: ui.link("Read the changelog", href="/"),
    "form": field_with_hint,
    "input": lambda: ui.input(icon_left="search", placeholder="Search orders", clearable=True),
    "textarea": lambda: ui.textarea(rows=3, placeholder="What could we do better?"),
    "number-input": lambda: ui.number_input(value=12, min=1, max=50),
    "select": lambda: ui.select(COUNTRIES, value="France"),
    "combobox": lambda: ui.combobox(COUNTRIES, placeholder="Search a country"),
    "tags-input": lambda: ui.tags_input(value=["design", "urgent"]),
    "checkbox": checkboxes,
    "switch": switches,
    "radio": radios,
    "toggle-group": toggles,
    "slider": lambda: ui.slider(value=65, classes="w-full"),
    "color-picker": lambda: ui.color_picker(value="#2f5fd0"),
    "message": lambda: ui.message("Can you send me the report?", author="Marie", time="14:02"),
    "date-picker": lambda: ui.date_picker(value=date.today()),
    "month-picker": lambda: ui.month_picker(value=date.today()),
    "time-picker": lambda: ui.time_picker(value="09:30"),
    "alert": lambda: ui.alert("Two invoices are due tomorrow.", title="Heads up",
                              color="warning"),
    "badge": badges,
    "avatar": avatars,
    "progress": lambda: ui.progress(18, max=50, label="18 GB of 50 GB", show_label=True),
    "spinner": lambda: ui.spinner(),
    "skeleton": skeletons,
    "notification": lambda: ui.button("Save", icon_left="check", on_click=saved),
    "dialog": dialog,
    "drawer": drawer,
    "dropdown": dropdown,
    "popover": popover,
    "tooltip": lambda: ui.button("Point at me", variant="outline",
                                 tooltip="A few words, on hover"),
    "tabs": tabs,
    "breadcrumb": lambda: ui.breadcrumb([{"label": "Projects", "href": "/"},
                                         {"label": "Website redesign"}]),
    "pagination": lambda: ui.pagination(value=2, total_pages=5),
    "card": card,
    "grid": cells,
    "divider": divided,
    "table": invoices,
    "tree": files,
    "accordion": questions,
    "bar-chart": lambda: ui.bar_chart(data=WEEKLY, size="sm"),
    "line-chart": lambda: ui.line_chart(data=TREND, area_fill=True, size="sm"),
    "pie-chart": lambda: ui.pie_chart(data=[("Search", 48), ("Direct", 32), ("Social", 20)],
                                      variant="donut", size="sm"),
    "sparkline": lambda: ui.sparkline(data=TREND, area_fill=True),
    "stat": lambda: ui.stat("Revenue", 48240, unit="€", delta="+12.4 %",
                            description="vs August"),
    "mark": marked,
    "icon": icons,
    "code": lambda: ui.code('ui.button("Save", on_click=save)', lang="python",
                            classes="w-full"),
    "markdown": lambda: ui.markdown("Text with **bold**, `code` and [links](/)."),
}
