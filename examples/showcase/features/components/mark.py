"""``/mark`` — a run of text highlighted inside its line."""

import re

from bretzel import ui
from bretzel.state import ClientState, field
from examples.showcase.lib.example import example, page_header

SUMMARY = ("The HTML <mark>: a highlighted run inside a line of text, in the "
           "theme's colours, readable in light and dark.")


def in_a_sentence() -> None:
    with ui.text(size="lg"):
        ui.text("The invoice for ")
        ui.mark("Établissements Dupont")
        ui.text(" was paid on 3 March.")


def tickets() -> list[dict]:
    return [
        {"id": "#1042", "title": "Refund requested by Dupont SA after a double charge",
         "status": "open"},
        {"id": "#1038", "title": "Export to CSV drops the accents in customer names",
         "status": "open"},
        {"id": "#1031", "title": "Dupont & Martin cannot reset their password",
         "status": "closed"},
    ]


def highlighted(text: str, query: str):
    """Split ``text`` around each match of ``query``: plain runs and marked runs."""
    with ui.text() as line:
        position = 0
        for match in re.finditer(re.escape(query), text, re.IGNORECASE):
            ui.text(text[position:match.start()])
            ui.mark(match.group(0))
            position = match.end()
        ui.text(text[position:])
    return line


def title_cell(title, row):
    return highlighted(title, "dupont")


def search_results() -> None:
    with ui.vstack(gap="sm", classes="w-full"):
        matches = [t for t in tickets() if "dupont" in t["title"].lower()]
        ui.text(f"{len(matches)} tickets match “dupont”", size="sm", color="muted")
        ui.table(
            columns=[ui.column("id", label="Ticket", width="6rem"),
                     ui.column("title", label="Title", render=title_cell),
                     ui.column("status", label="Status", width="6rem")],
            rows=matches,
        )


class Search(ClientState):
    query: str = field(default="Dupont")


def live_query() -> None:
    search = Search()
    with ui.vstack(gap="sm", classes="w-full max-w-sm"):
        ui.input(value=search.query, icon_left="search",
                 attrs={"aria-label": "Search"})
        with ui.text(size="sm", color="muted"):
            ui.text("Showing results for ")
            ui.mark(search.query)


def everywhere_a_text_goes() -> None:
    with ui.vstack(gap="md", align="start"):
        with ui.text() as label:
            ui.text("Open ")
            ui.mark("INV-2041")
        ui.button(label, variant="outline", icon_left="file-text")
        with ui.text() as contract:
            ui.text("Contract with ")
            ui.mark("Dupont")
        ui.link(contract, href="#", variant="underline")


def page() -> None:
    page_header("mark", "Mark", SUMMARY)
    example("In a sentence", in_a_sentence,
            note="Without a text, ui.text takes children: the line is composed of "
                 "plain runs and marked ones, and its modifiers apply to the whole.")
    example("Search results", search_results,
            uses=[tickets, highlighted, title_cell], full=True,
            note="Splitting a title around the query is the app's own code: a "
                 "few lines with re.finditer, returned to a table cell.")
    example("A live query", live_query, uses=[Search],
            note="Bound to a ClientState field, the mark follows every keystroke.")
    example("In a button and a link", everywhere_a_text_goes,
            note="A composed line goes wherever a text goes: a button label, a "
                 "link, a table cell.")
