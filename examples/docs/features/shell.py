"""``shell`` — le cadre racine de la doc, exposé comme une FEATURE.

Un « layout » n'est pas un concept spécial : c'est une feature qui dessine
le chrome (ici la sidebar) et expose une région via ``ui.outlet()``.
Décorée ``@layout`` ici même — aucune wiring centrale, aucun ``app/``.

Le sommaire vit dans ``lib/menu.py``, le cadre (menu profond, pied, barre du
téléphone) dans ``examples/shared/frame.py``, commun avec la galerie.
"""

from __future__ import annotations

from bretzel import Screen, layout, ui
from bretzel.state import ClientState, field
from examples.docs.lib.menu import NAV
from examples.shared.brand import knot, share_tags
from examples.shared.frame import deep_sidebar, entry, phone_bar, site_menu
from examples.shared.sites import DOCS


class DocsNavigation(ClientState):
    """Recherche locale dans le sommaire, sans requête serveur."""

    query: str = field(default="")


@layout
def shell() -> None:
    share_tags("Bretzel", "Bretzel documentation: the Python web framework where the "
                          "mockup is the app.")
    with ui.viewport():
        mobile = Screen().is_mobile
        navigation = DocsNavigation()
        sidebar = deep_sidebar(mobile=mobile)
        with sidebar:
            ui.sidebar_title("Bretzel docs", icon=knot())
            ui.input(
                value=navigation.query,
                placeholder='Search documentation…',
                icon_left="search",
                clearable=True,
                size="sm",
                classes="my-2 group-data-[open=false]/sidebar:hidden",
            )
            # Searching, the menu becomes one list of what matches: a
            # section whose entries all fail would leave its heading alone.
            browsing = navigation.query == ""
            for section, items in NAV:
                with ui.sidebar_section(label=section, visible=browsing):
                    for label, path, icon in items:
                        entry(label, icon, path)
            with ui.sidebar_section(label="Found", visible=~browsing):
                for _section, (label, path, icon) in ui.filter_each(
                    [(section, item) for section, items in NAV for item in items],
                    query=navigation.query,
                    text=lambda found: f"{found[0]} {found[1][0]}",
                    key=lambda found: found[1][1],
                    empty=lambda: ui.text("Nothing matches.", color="muted", size="sm",
                                          classes="px-3 py-2"),
                ):
                    entry(label, icon, path)
            site_menu(DOCS)
        with ui.pane(gap="none", classes="min-w-0 max-md:pt-14"):
            if mobile:
                phone_bar(sidebar, "Bretzel docs")
            ui.outlet()
