"""REFERENCE — the ``bretzel`` package, every public name grouped by need.

An index: it lists and links, it does not teach (cf. the rule at the head
of ``examples/docs/main.py``). The list is read from ``bretzel.__all__``
when the page is drawn, and a name with no group makes
``test_docs_coverage`` fail, so the package cannot grow in silence.
"""

from __future__ import annotations

from bretzel import page
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose
from examples.docs.lib.blocks import toplevel_surface

PATH = "/cheatsheet"


@page(PATH, layout=shell, title="The bretzel package · Bretzel docs",
      description="Every name you can import from the bretzel package, grouped by what it is for.")
def cheatsheet_page() -> None:
    prose(
        "# The bretzel package\n\n"
        "Every name you can import from `bretzel`, grouped by what it's for. "
        "The components are on [Components](/components), and the state "
        "classes come from `bretzel.state` ([State](/state)). From a terminal, "
        "`bretzel describe <name>` prints the details of any of them.\n\n"
        + toplevel_surface(),
        PATH,
    )
