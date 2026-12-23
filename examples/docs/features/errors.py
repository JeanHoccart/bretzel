"""The docs' error pages — a feature like any other.

``@error_page`` is a free decorator; ``main`` picks these marks up
through ``app.include(errors)``. The 404 keeps the menu, so a reader who
followed an old link finds the page from there; the 500 does not, in case
the menu itself is what broke.
"""

from bretzel import error_page, ui
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose


@error_page(404, layout=shell, title="Page not found · Bretzel docs")
def not_found() -> None:
    prose("# Page not found\n\n"
          "This page doesn't exist, or it has moved. Every page is in the menu, "
          "and its search finds them by name. Or start again from "
          "[Getting started](/).")


@error_page(500, title="Something broke · Bretzel docs")
def server_error() -> None:
    with ui.vstack(gap="md", align="center", justify="center",
                   classes="min-h-screen"):
        ui.heading("Something broke on the server", level=1)
        ui.link("Back to Getting started", href="/")
