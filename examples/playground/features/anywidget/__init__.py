"""``/anywidget`` — a widget written in JavaScript, hosted by the page.

Only what ``app/routes.py`` mounts: ``PATH`` and ``page``.
"""

from examples.playground.features.anywidget.ui import page

PATH = "/anywidget"

__all__ = ["PATH", "page"]
