"""The frame the docs and the gallery share: the deep menu, the tablecloth
and the sheet of paper a page's title is written on.

The website sets the picture (a blue checked cloth, a white sheet laid on
it); these are the same pieces, drawn from the theme's ``primary``. In the
docs that is the website's blue. In the gallery it is whatever the theme
studio holds: the cloth and the menu are repainted with the rest.

Only the frame is dressed. The components inside it come as they ship.
"""

from __future__ import annotations

from collections.abc import Sequence

from bretzel import __version__, ui
from bretzel.theme import ColorScheme
from examples.shared.brand import knot
from examples.shared.sites import GALLERY, HOME, SAME_TAB, SITES

#: The deep ground of the menu and of the code: the accent, nearly black. It
#: stays dark in both modes (``dark``), so it mixes the accent's dark value.
DEEP = ("dark text-text border-0 "
        "bg-[color-mix(in_oklab,var(--color-primary)_24%,#0a0d18)]")

#: The website's cloth: two sets of translucent stripes, darker where they
#: cross. In dark mode the lamp is off: a deep ground, stripes at half dose.
CLOTH = (
    "[--stripe:color-mix(in_srgb,var(--color-primary)_62%,transparent)] bg-[#fdfcf8] "
    "dark:[--stripe:color-mix(in_srgb,var(--color-primary)_26%,transparent)] "
    "dark:bg-[color-mix(in_oklab,var(--color-primary)_14%,#0a0d18)] "
    # One literal: the CSS compiler reads the source, and a class cut in two is none.
    "bg-[linear-gradient(90deg,var(--stripe)_50%,transparent_50%),linear-gradient(var(--stripe)_50%,transparent_50%)] "
    # Hung from the bottom, so that the band always ends on a whole stripe.
    "bg-size-[48px_48px] bg-left-bottom"
)

#: The page's column, the same on the cloth and under it.
COLUMN = "w-full max-w-6xl mx-auto px-10 max-md:px-4"

SCHEMES: tuple[tuple[str, str, str], ...] = (
    ("light", "Light theme", "sun"),
    ("dark", "Dark theme", "moon"),
    ("system", "System theme", "monitor"),
)


# ── The menu ────────────────────────────────────────────────────────


def deep_sidebar(*, mobile: bool) -> ui.sidebar:
    """The menu. Desktop: a rail. Phone: an overlay that slides in over the
    page; a rail would eat a fifth of a 390 px screen for good."""
    return ui.sidebar(collapsible="overlay" if mobile else "rail", open=not mobile,
                      classes=DEEP)


def entry(label: str, icon: str, href: str) -> ui.sidebar_item:
    """One page of the menu. The open one is a white tab on the deep ground."""
    return ui.sidebar_item(
        label, icon=icon, href=href, classes="py-2",
        slots={"active": "bg-text data-[active=true]:text-background "
                         "data-[active=true]:hover:bg-text font-semibold"},
    )


def site_menu(own: str) -> None:
    """The foot of the menu: the colour scheme, then the other public sites.
    ``own`` is the address of the site it stands on, which it leaves out."""
    with ui.sidebar_footer(name="Bretzel", subtitle=f"v{__version__} · Early alpha"):
        for value, label, icon in SCHEMES:
            ui.sidebar_footer_item(label=label, icon_left=icon,
                                   checked=ColorScheme().mode == value,
                                   on_click=ColorScheme.set(value))
        ui.divider(classes="my-1")
        for label, icon, href in (("Website", "globe", HOME), *SITES):
            if href != own:
                ui.sidebar_footer_item(label="Component gallery" if href == GALLERY else label,
                                       icon_left=icon, href=href, attrs=SAME_TAB)


def phone_bar(sidebar: ui.sidebar, title: str) -> None:
    """A phone's top bar, the way back to the menu."""
    with ui.hstack(gap="sm", classes=f"{DEEP} fixed inset-x-0 top-0 z-30 h-14 px-3"):
        ui.sidebar_trigger(sidebar, icon="menu")
        knot()
        ui.text(title, weight="bold")


# ── The top of a page ───────────────────────────────────────────────


def heading(text: str, *, level: int = 2, size: str = "2xl", classes: str = "",
            id: str | None = None) -> ui.heading:
    """A title: tight and heavy, like the website's."""
    return ui.heading(text, level=level, size=size, weight="extrabold", id=id,
                      classes=f"tracking-[-0.022em] leading-[1.1] text-balance {classes}")


def sheet(classes: str = "") -> ui.vstack:
    """The sheet of paper laid on the cloth."""
    return ui.vstack(gap="sm", classes=(
        "bg-surface px-8 pt-6 pb-7 max-md:px-5 "
        "shadow-[0_1px_2px_rgba(15,18,35,.28),0_18px_36px_-12px_rgba(15,18,35,.42)] "
        + classes))


def page_title(title: str, lead: str = "", *, trail: Sequence[object] = ()) -> None:
    """What the sheet says: where one is, the title, one sentence in Markdown."""
    if trail:
        ui.breadcrumb([*trail, title])
    heading(title, level=1, size="3xl", classes="md:text-4xl")
    if lead:
        ui.markdown(lead, classes="max-w-2xl", slots={"p": "leading-7"})
