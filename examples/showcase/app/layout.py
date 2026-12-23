"""The shell: the catalogue on the left, the cloth above the page.

The shell is where the whole app gets its paint: it carries
:class:`~examples.showcase.lib.studio.StudioPaint`, which follows the
``Studio`` store. An identity picked here, or a knob moved in
``/studio``, repaints every page, its frame included: the cloth and the
menu (``examples/shared/frame.py``) are drawn from the theme's ``primary``.
"""

from bretzel import Screen, ui
from bretzel.theme import ColorScheme
from examples.shared.brand import knot, share_tags
from examples.shared.frame import CLOTH, COLUMN, deep_sidebar, entry, phone_bar, site_menu
from examples.shared.sites import GALLERY, GITHUB
from examples.showcase.app.catalog import CATALOG
from examples.showcase.lib.identities import IDENTITIES
from examples.showcase.lib.studio import Studio, paint


def theme_tools() -> None:
    """What one tries on every page, another theme, the other mode: on a plate,
    since a button under the pointer lets the cloth show through."""
    with ui.hstack(gap="none", classes="bg-surface rounded-field shadow-md"):
        with ui.dropdown(
            trigger=ui.button("Theme", icon_left="palette", icon_right="chevron-down",
                              variant="ghost"),
            align="end",
        ):
            for identity in IDENTITIES:
                ui.dropdown_item(label=identity.name, on_click=identity.apply())
            ui.dropdown_item(label="Open the studio", icon_left="sliders-horizontal",
                             href="/studio")
        ui.icon_button("sun-moon", variant="ghost",
                       on_click=ColorScheme.toggle(), tooltip="Light / dark")
        ui.icon_button("github", variant="ghost", href=GITHUB,
                       external=True, tooltip="Source on GitHub")


def shell() -> None:
    share_tags("Bretzel UI", "Every Bretzel component in real uses, with its Python "
                             "code, under a theme you can switch and tune live.")
    Studio()
    paint()
    mobile = Screen().is_mobile
    with ui.viewport():
        sidebar = deep_sidebar(mobile=mobile)
        with sidebar:
            ui.sidebar_title("Bretzel UI", icon=knot(), href="/")
            with ui.sidebar_section():
                entry("All components", "layout-grid", "/")
                entry("Theme studio", "palette", "/studio")
            for group, entries in CATALOG:
                with ui.sidebar_section(label=group):
                    for slug, label, icon in entries:
                        entry(label, icon, f"/{slug}")
            site_menu(GALLERY)
        with ui.pane(gap="none", classes="relative min-w-0 max-md:pt-14"):
            if mobile:
                phone_bar(sidebar, "Bretzel UI")
            # The cloth lies behind the top of the page. Each page opens on its
            # title's sheet (``lib/example.title_sheet``), which hangs over it.
            ui.flex(classes=f"{CLOTH} absolute inset-x-0 top-0 h-52 max-md:h-60")
            with ui.hstack(gap="sm", justify="end",
                           classes=f"{COLUMN} relative z-10 pt-4 min-[1200px]:h-0 min-[1200px]:pt-7 "
                                   "min-[1200px]:items-start"):
                theme_tools()
            # The outlet is the page's own column: its sections are its
            # children, so the rhythm between them is set here, once.
            ui.outlet(classes=f"{COLUMN} relative flex flex-col gap-14 pt-4 pb-16 "
                              "min-[1200px]:pt-0")
