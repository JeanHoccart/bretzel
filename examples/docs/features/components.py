"""REFERENCE — the ``ui.*`` catalogue: an index, and one page per name.

A page opens on the component at work, with its code (``lib/live.py``). The
rest is read from the framework when the page is drawn
(``describe_ui_symbol``): the summary, each parameter with its sentence
(the ``Args:`` of the component's docstring), what can follow a client
state, the methods and the parts one can style. The pages are made one per
``ui`` name at import, like the guides, so each has a fixed address that
the sitemap lists.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import cache, partial

from bretzel import page
from bretzel.introspect import (
    UNIVERSAL_DOCS,
    ComponentInfo,
    HelperInfo,
    describe_components,
    describe_ui_symbol,
    ui_symbol_names,
    universal_arguments,
)
from examples.docs.features.shell import shell
from examples.docs.lib.article import index_of, prose
from examples.docs.lib.blocks import names, params_table, summary, table
from examples.docs.lib.live import at_work, example_of, slug_of
from examples.docs.recipes import slugify
from examples.shared.sites import GALLERY
from examples.showcase.app.catalog import CATALOG

PATH = "/components"
HELPERS = "Helpers"

#: The families in reading order.
FAMILY_ORDER: list[tuple[str, str]] = [
    ("layout", "Layout"),
    ("primitives", "Text and media"),
    ("actions", "Actions"),
    ("inputs", "Forms"),
    ("data", "Data"),
    ("charts", "Charts"),
    ("feedback", "Feedback"),
    ("navigation", "Navigation"),
    ("overlay", "Overlays"),
    ("meta", "Page"),
]

#: The names of the gallery's pages.
GALLERY_PAGES = {slug for _group, entries in CATALOG for slug, _label, _icon in entries}


def component_path(name: str) -> str:
    return f"{PATH}/{name}"


@cache
def families() -> dict[str, tuple[ComponentInfo | HelperInfo, ...]]:
    """The names of ``ui`` by family, the plain functions last, in the order
    the index shows them and ``Next`` follows."""
    infos = describe_components()
    components = [i for i in infos if isinstance(i, ComponentInfo)]
    found = {label: tuple(i for i in components if i.family == family)
             for family, label in FAMILY_ORDER}
    return {label: members for label, members in found.items() if members} | {
        HELPERS: tuple(i for i in infos if isinstance(i, HelperInfo))}


def family(label: str) -> None:
    index_of([(f"ui.{i.ui_name}", summary(i.doc), component_path(i.ui_name))
              for i in families()[label]])


@cache
def component_order() -> list[tuple[str, str]]:
    return [("Components", PATH)] + [
        (f"ui.{i.ui_name}", component_path(i.ui_name))
        for members in families().values() for i in members]


@page(PATH, layout=shell, title="Components · Bretzel docs",
      description="Every Bretzel component, each with a page of its parameters, "
                  "and the arguments every component takes.")
def components_page() -> None:
    prose(index_text(), PATH,
          drawn={slugify(label): partial(family, label) for label in families()})


@cache
def index_text() -> str:
    """The index, in Markdown: read from the installed framework, so the
    same for the whole life of the process."""
    counts = {label: len(members) for label, members in families().items()}
    helpers = counts.pop(HELPERS)
    parts = [
        "# Components\n\n"
        f"`ui` holds {sum(counts.values())} components and {helpers} helpers. "
        "Each has a page with its parameters, and most open on an example at work, "
        f"with its code. The [gallery]({GALLERY}) shows more uses, under a theme you "
        "can change.",
    ]
    about = {HELPERS: "Plain functions that live in `ui` but aren't components: a "
                      "loop, a message, a table column.\n\n"}
    parts += [f"## {label}\n\n{about.get(label, '')}[[{slugify(label)}]]"
              for label in families()]
    parts.append(
        "## Arguments every component takes\n\n"
        + table(("Argument", "What it does"),
                ((f"`{name}`", doc) for name, doc in UNIVERSAL_DOCS.items()))
        + "\n\n`autofocus` and `keyshortcuts` only apply to a component with "
        "something to focus or press, and a few components refuse one of "
        "these: each component's page lists the ones it takes."
    )
    return "\n\n".join(parts)


def component_text(info: ComponentInfo | HelperInfo) -> str:
    """The page of one ``ui`` name, in Markdown."""
    parts = [f"# ui.{info.ui_name}", summary(info.doc)]
    if example_of(info.ui_name):
        parts.append("## Example\n\n[[example]]")
    if info.params:
        parts.append("## Parameters\n\n" + params_table(info.params))
    if isinstance(info, ComponentInfo):
        if info.bindable:
            parts.append(
                "Can follow a client state, and change in the browser without a "
                f"request: {names(info.bindable)}."
            )
        if info.imperative:
            parts.append(f"Methods, to call in an `on_click`: {names(info.imperative, '()')}.")
        if info.named_slots:
            parts.append(f"Parts you can style with `slots=`: {names(info.named_slots)}.")
        accepted, refused = universal_arguments(info)
        parts.append("It also takes the arguments every component takes, listed at "
                     f"the end of [Components](/components): {names(accepted)}.")
        parts += [f"It refuses `{name}=`: {why}" for name, why in refused.items()]
    if (slug := slug_of(info.ui_name)) in GALLERY_PAGES:
        parts.append(f"The [gallery]({GALLERY}/{slug}) shows its uses, each with its code.")
    parts.append(f"From a terminal, `bretzel describe {info.ui_name}` prints the same card, "
                 "with the exact types.")
    return "\n\n".join(parts)


def make(name: str) -> Callable[[], None]:
    def component_page() -> None:
        prose(component_text(describe_ui_symbol(name)), component_path(name),
              trail=["Reference", ("Components", PATH)], order=component_order(),
              drawn={"example": partial(at_work, name)})
    component_page.__name__ = component_page.__qualname__ = f"component_page_{name}"
    return page(component_path(name), layout=shell, title=f"ui.{name} · Bretzel docs",
                description=f"What each parameter of ui.{name} does.")(component_page)


for _name in ui_symbol_names():
    _page = make(_name)
    globals()[_page.__name__] = _page
