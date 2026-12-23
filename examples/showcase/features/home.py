"""``/`` — the catalogue itself: every component, live, one click from its page."""

from functools import cache

from bretzel import ui
from bretzel.introspect import ComponentInfo, describe_components
from examples.shared.frame import heading
from examples.showcase.app.catalog import CATALOG
from examples.showcase.lib.example import title_sheet
from examples.showcase.lib.tiles import TILES

SUMMARY = ("Every Bretzel component in real uses, with its Python code, "
           "under a theme you can switch and tune live.")


@cache
def component_count() -> int:
    """The components ``bretzel describe`` lists."""
    return sum(isinstance(info, ComponentInfo) for info in describe_components())


def tile(slug: str, label: str) -> None:
    """The component at work, above the link to its page."""
    with ui.card(padding="none"), ui.vstack(gap="none"):
        with ui.vstack(gap="none", align="center", justify="center",
                       classes="min-h-44 w-full p-5"):
            TILES[slug]()
        with ui.hstack(classes="w-full border-t border-line px-5 py-3"):
            ui.link(label, href=f"/{slug}")


def page() -> None:
    with title_sheet("Components",
                     f"The {component_count()} components that come with Bretzel. Try them "
                     "here, then open one to see its uses and its Python code."):
        ui.button("Change the theme", icon_left="palette", variant="outline",
                  href="/studio", classes="self-start")

    for group, entries in CATALOG:
        shown = [(slug, label) for slug, label, _icon in entries if slug in TILES]
        others = [(slug, label) for slug, label, _icon in entries if slug not in TILES]
        with ui.vstack(gap="md"):
            heading(group)
            if shown:
                with ui.grid(min_col="16rem", gap="md"):
                    for slug, label in shown:
                        tile(slug, label)
            if others:
                with ui.hstack(gap="md", wrap=True):
                    ui.text("Also:" if shown else "See:", color="muted")
                    for slug, label in others:
                        ui.link(label, href=f"/{slug}")
