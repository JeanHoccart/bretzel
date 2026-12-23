"""The docs' one page shape: a title on the cloth, then a column of Markdown.

:func:`prose` draws it for every page, from one Markdown text. The title and
its first paragraph go on the sheet; each ``##`` gets an address of its own,
listed on the right under "On this page"; a code block gets the deep ground
and its copy button; the foot leads to the previous page and to the next.

A line ``[[name]]`` of the text is a place for something live: the function
given as ``drawn={"name": …}`` draws it there.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache

from bretzel import copy, ui
from bretzel.state import ClientState
from bretzel.state import field as state_field
from examples.docs.lib.menu import NAV, READING_ORDER
from examples.docs.recipes import slugify
from examples.shared.frame import CLOTH, COLUMN, DEEP, heading, page_title, sheet

HEADING = re.compile(r"^(#{1,2}) (.+)$")
LIVE = re.compile(r"^\[\[([a-z-]+)\]\]$")

#: The Markdown of an article: roomier lines, and the tables of the site, an
#: ink rule above and hairlines between the rows.
MARKDOWN = {
    "p": "leading-7 mb-4", "ul": "mb-4", "ol": "mb-4", "li": "leading-7",
    "h3": "font-bold mt-8",
    # On a phone a table too wide for the page scrolls by itself.
    "table": "border-t-2 border-text text-sm max-md:block max-md:overflow-x-auto",
    "th": "text-xs text-muted font-medium", "td": "align-top leading-6",
}


#: The colours of the code on the deep ground, the website's blue and the
#: pretzel's orange: the shipped ones are made for a page of the same mode.
CODE_INKS = (
    "[&_:is(.k,.kn,.kc,.kd,.ow,.nd,.nt)]:text-[#93b4ff]! "
    "[&_:is(.s,.s1,.s2,.sa,.sb,.sd,.se,.sh,.si,.mi,.mf,.mh,.mb)]:text-[#f3b56b]! "
    "[&_:is(.c,.c1,.cm,.ch)]:text-[#8b97bd]! "
    "[&_:is(.n,.na,.nb,.nc,.nf,.nn,.nv,.bp,.fm,.vm,.no,.kr)]:text-inherit! "
    "[&_:is(.o,.p)]:text-[#b9c4e0]!"
)


class Copied(ClientState):
    """The block of code copied last: its button shows a check mark."""

    block: str = state_field(default="")


@dataclass(frozen=True, slots=True)
class Part:
    """A run of Markdown, a block of code, or a place for something live."""

    kind: str
    text: str
    lang: str = ""


@dataclass(slots=True)
class Section:
    title: str
    parts: list[Part] = field(default_factory=list)

    @property
    def anchor(self) -> str:
        return slugify(self.title)


@dataclass(slots=True)
class Article:
    title: str
    lead: str
    sections: list[Section]


def unmarked(title: str) -> str:
    """A heading without its Markdown marks."""
    return re.sub(r"[`*]", "", title)


@lru_cache(maxsize=256)
def read_article(text: str) -> Article:
    """The text cut at its headings and its blocks of code. An indented block
    belongs to its list and stays in the Markdown."""
    title, sections, run, code, lang = "", [Section("")], [], None, ""

    def close_run() -> None:
        if words := "\n".join(run).strip("\n"):
            sections[-1].parts.append(Part("markdown", words))
        run.clear()

    for line in text.splitlines():
        if code is not None:
            if line.startswith("```"):
                sections[-1].parts.append(Part("code", "\n".join(code), lang))
                code = None
            else:
                code.append(line)
        elif line.startswith("```"):
            close_run()
            code, lang = [], line[3:].strip() or "text"
        elif found := HEADING.match(line):
            close_run()
            if len(found[1]) == 1:
                title = unmarked(found[2])
            else:
                sections.append(Section(unmarked(found[2])))
        elif found := LIVE.match(line):
            close_run()
            sections[-1].parts.append(Part("live", found[1]))
        else:
            run.append(line)
    close_run()
    if code is not None:
        raise ValueError(f"{title}: a block of code is never closed")

    # The first paragraph goes on the sheet; a recipe writes it as a quote.
    lead, opening = "", sections[0].parts
    if opening and opening[0].kind == "markdown":
        first, _, rest = opening[0].text.partition("\n\n")
        lead = " ".join(line.removeprefix("> ") for line in first.splitlines())
        opening[:1] = [Part("markdown", rest)] if rest.strip() else []
    return Article(title, lead, [s for s in sections if s.title or s.parts])


def code_block(text: str, lang: str, name: str, classes: str = "") -> None:
    """Code on the deep ground, with its copy button. ``name`` tells it from
    the other blocks of the site."""
    copied = Copied()
    with ui.flex(classes=f"relative w-full {classes}"):
        ui.code(text, lang=lang, classes=(
            f"{DEEP} {CODE_INKS} whitespace-pre break-normal overflow-x-auto px-5 py-4 "
            "max-md:text-xs"))
        ui.icon_button((copied.block == name).then_else("check", "copy"),
                       variant="ghost", size="sm", aria_label="Copy the code",
                       on_click=[copy(text), copied.block.set(name)],
                       classes=f"{DEEP} text-muted absolute top-2 right-2")


def contents(sections: Sequence[Section]) -> None:
    """"On this page": the headings, on a screen wide enough to spare a column."""
    with ui.vstack(gap="sm", tag="nav", attrs={"aria-label": "On this page"},
                   classes="sticky top-8 w-52 shrink-0 max-[1199px]:hidden"):
        ui.text("On this page", size="sm", weight="bold")
        for section in sections:
            ui.link(section.title, href=f"#{section.anchor}", variant="hover", size="sm",
                    classes="text-muted hover:text-text leading-5")


def neighbours(path: str, order: Sequence[tuple[str, str]]) -> None:
    """The page before and the page after, in reading order."""
    at = next((i for i, (_label, href) in enumerate(order) if href == path), None)
    if at is None:
        return
    before = order[at - 1] if at else None
    after = order[at + 1] if at + 1 < len(order) else None
    with ui.hstack(justify="between", align="start", gap="md",
                   classes="mt-14 border-t-2 border-text pt-4"):
        for word, page, side in (("Previous", before, "start"), ("Next", after, "end")):
            with ui.vstack(gap="none", align=side, classes="min-w-0 flex-1"):
                if page:
                    ui.text(word, size="sm", color="muted")
                    ui.link(page[0], href=page[1],
                            classes=f"font-bold {'text-right' if side == 'end' else ''}")


def trail_to(path: str) -> list[str]:
    """The section of the menu a page is in."""
    return [section for section, items in NAV if any(href == path for _l, href, _i in items)]


def prose(text: str, path: str = "", *, markdown: str = "",
          drawn: Mapping[str, Callable[[], object]] | None = None,
          trail: Sequence[object] | None = None,
          order: Sequence[tuple[str, str]] = READING_ORDER,
          cover: Callable[[Article], None] | None = None) -> None:
    """A page of the docs, from its Markdown.

    ``path`` is its address: its section and its neighbours come from the
    menu, unless ``trail`` and ``order`` say otherwise (a component's page).
    ``markdown`` is the address of the same page as plain Markdown. ``cover``
    draws the top of the page instead of the title on its sheet.
    """
    article = read_article(text)
    if cover:
        cover(article)
    else:
        with ui.flex(classes=f"{CLOTH} pt-7"), ui.flex(classes=COLUMN), \
                sheet("w-full max-w-3xl -mb-5"):
            page_title(article.title, article.lead,
                       trail=trail_to(path) if trail is None else trail)
    listed = [section for section in article.sections if section.title]
    with ui.hstack(align="start", classes=f"{COLUMN} justify-between gap-12 pb-16 "
                                                     f"{'pt-8' if cover else 'pt-14'}"):
        with ui.vstack(gap="none", classes="min-w-0 flex-1 max-w-3xl"):
            count = 0
            for section in article.sections:
                if section.title:
                    heading(section.title, id=section.anchor,
                            classes="mt-12 first:mt-0 mb-4 scroll-mt-20")
                with ui.vstack(gap="md"):
                    for part in section.parts:
                        if part.kind == "markdown":
                            ui.markdown(part.text, slots=MARKDOWN)
                        elif part.kind == "code":
                            count += 1
                            code_block(part.text, part.lang, f"{path}#{count}")
                        else:
                            (drawn or {})[part.text]()
            neighbours(path, order)
            if markdown:
                ui.link("This page as Markdown", href=markdown, size="sm",
                        classes="mt-8 self-start text-muted")
        if len(listed) > 1:
            contents(listed)


@contextmanager
def link_row(href: str, rule: str, *, gap: str = "none") -> Iterator[None]:
    """A row that is one link, under or over the hairline ``rule`` draws."""
    with (ui.flex(classes=rule),
          ui.card(variant="ghost", padding="sm", href=href, classes="w-full"),
          ui.vstack(gap=gap)):
        yield


def index_of(pages: Sequence[tuple[str, str, str]]) -> None:
    """Pages to choose from: (name, what it is, address), two abreast, each a
    row under a hairline that is one link."""
    with ui.grid(cols={"base": 1, "md": 2}, gap="none", classes="gap-x-8 border-t-2 border-text"):
        for name, about, href in pages:
            with link_row(href, "border-b border-line py-1"):
                ui.text(name, weight="semibold")
                ui.markdown(about, classes="text-sm", slots={"p": "mb-0"})
