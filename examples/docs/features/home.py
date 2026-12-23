"""HOME — ``/``: where to go, then the first guide, with its app running.

The text is ``guides/index.md``, like any guide (raw at ``/index.md``). The
page adds what a file can't hold: the website's cloth and pretzel, the four
ways in, and the small app itself, under the code the reader has just read.
"""

from __future__ import annotations

from bretzel import page, refreshable, ui
from bretzel.state import PageState, SessionState, field
from examples.docs.features.shell import shell
from examples.docs.guides import GUIDES
from examples.docs.lib.article import Article, link_row, prose
from examples.shared.frame import CLOTH, COLUMN, page_title, sheet

PATH = "/"
GUIDE = GUIDES["index"]
#: Where the running app goes: after the code and the command that starts it.
AFTER = "## What you just wrote"
if GUIDE.text.count(AFTER) != 1:
    raise ValueError(f"index.md: the home page puts its app before one {AFTER!r} heading")
TEXT = GUIDE.text.replace(AFTER, f"[[groceries]]\n\n{AFTER}")

#: What the page keeps of a visitor's list. It is a public page.
LONGEST, MOST = 40, 8

#: (title, what one finds there, address, icon)
WAYS_IN: tuple[tuple[str, str, str, str], ...] = (
    ("Tutorial", "A small equipment tracker with a database and a test, then online.",
     "/tutorial", "graduation-cap"),
    ("Recipes", "Complete apps for common requests, to copy and change.",
     "/recipes", "book-open"),
    ("Components", "Each one at work, with its code and its parameters.",
     "/components", "shapes"),
    ("With an AI agent", "Ask for a screen, check it, then let the agent wire it.",
     "/mockup", "pencil-ruler"),
)


class Groceries(SessionState):
    """The guide's list. The guide shares it with everyone (``AppState``); on
    a public page each visitor's browser has its own."""

    items: list[str] = field(default_factory=lambda: ["Flour", "Salt"])


class New(PageState):
    item: str = field(default="")


def add(new: New) -> None:
    item = new.item.strip()[:LONGEST]
    if item:
        with Groceries.lock() as groceries:
            groceries.items = [*groceries.items, item][-MOST:]
    new.item = ""


@refreshable
def shopping_list() -> None:
    with ui.vstack(gap="sm"):
        for item in Groceries().items:
            ui.text(item)
        with ui.form(on_submit=add), ui.hstack():
            ui.input(value=New().item, placeholder="Something to buy",
                     maxlength=LONGEST, required=True)
            ui.button("Add", type="submit")


def running_app() -> None:
    with ui.vstack(gap="md"):
        ui.text("Here it is, running on this page. Open the page in a second window "
                "of your browser, and add something:", classes="leading-7 text-text/80")
        with ui.card(padding="lg"), ui.vstack(gap="md", classes="max-w-md"):
            ui.heading("Groceries", level=3, size="2xl")
            shopping_list()


def cover(article: Article) -> None:
    """The website's hero, smaller: the sheet, the pretzel, the ways in."""
    with ui.flex(classes=f"{CLOTH} overflow-hidden"), ui.flex(
            classes=f"{COLUMN} relative items-center py-9 max-md:pb-48"):
        with sheet("w-full max-w-[34rem] -rotate-1 relative z-10"):
            page_title(article.title, article.lead)
        ui.image("/static/pretzel.webp", alt="A salted pretzel on the tablecloth.",
                 classes="absolute z-0 right-2 top-4 w-[25rem] rotate-[9deg] bg-transparent "
                         "drop-shadow-[0_18px_18px_rgba(10,15,40,.4)] "
                         "max-md:w-64 max-md:top-auto max-md:-bottom-2")
    with ui.grid(cols={"base": 1, "sm": 2, "lg": 4}, gap="lg", classes=f"{COLUMN} pt-10"):
        for title, about, href, icon in WAYS_IN:
            with link_row(href, "border-t-2 border-text pt-1", gap="xs"):
                with ui.hstack(gap="sm"):
                    ui.icon(icon, color="primary")
                    ui.text(title, size="lg", weight="bold", classes="tracking-tight")
                ui.text(about, size="sm", color="muted")


@page(PATH, layout=shell, title="Bretzel docs", description=GUIDE.description)
def home() -> None:
    prose(TEXT, PATH, markdown=GUIDE.markdown_path, cover=cover,
          drawn={"groceries": running_app})
