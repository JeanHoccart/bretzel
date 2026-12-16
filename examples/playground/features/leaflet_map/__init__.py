"""``/leaflet`` — a Leaflet map, a library from the app's ``vendor/``.

Only what ``app/routes.py`` mounts: ``PATH`` and ``page``.
"""

from examples.playground.features.leaflet_map.ui import page

PATH = "/leaflet"

__all__ = ["PATH", "page"]
