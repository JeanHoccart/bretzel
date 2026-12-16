"""``/leaflet`` — a Leaflet map, drawn by a module that imports a library.

``map.js`` writes ``import * as L from "leaflet"``. The page's import map
resolves the name to the playground's folder in ``vendor/`` (brought by
``py -m bretzel vendor add leaflet``), and the widget links ``leaflet.css``
because its module imports Leaflet — nothing comes from a CDN.

A click on the map moves the marker and writes ``Spot.marker``
(``model.set`` + ``save_changes``): the line under the map is Python
reading it back.

The tiles are a trait. OpenStreetMap's come from another host, which the
playground allows in its CSP (``img-src https://tile.openstreetmap.org``
in ``main.py``); the browser test serves one tile of its own instead
(``tests/runtime_js/test_leaflet_demo.py``).

Every live element carries ``data-demo="<name>"`` for that test.
"""

from bretzel import AnyWidget, refreshable, ui
from bretzel.state import PageState, field

#: OpenStreetMap's standard tiles, and the credit their licence asks for.
OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_CREDIT = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'


class Map(AnyWidget):
    """A Leaflet map with one marker."""

    _esm = "map.js"
    _css = "map.css"
    center: list = [48.8566, 2.3522]
    zoom: int = 12
    marker: list = [48.8584, 2.2945]
    #: The tile URL template (``{z}/{x}/{y}``); empty: no tiles.
    tiles: str = OSM_TILES
    attribution: str = OSM_CREDIT


class Spot(PageState):
    marker: list = field(default_factory=lambda: [48.8584, 2.2945])


@refreshable
def map_zone() -> None:
    spot = Spot()
    Map(marker=spot.marker, attrs={"data-demo": "map"})
    lat, lng = spot.marker
    ui.text(f"The server sees the marker at {lat:.4f}, {lng:.4f}.",
            attrs={"data-demo": "server-marker"})


def page() -> None:
    with ui.container(width="lg"), ui.vstack(gap="lg"):
        ui.heading("Leaflet", level=1)
        ui.text(
            "A library from the app's vendor/ folder: the module imports "
            "\"leaflet\" by name, the page resolves it, and the map brings "
            "its stylesheet. Click the map: the marker moves, and Python "
            "reads its new position.",
            color="muted",
        )
        with ui.card():
            map_zone()
