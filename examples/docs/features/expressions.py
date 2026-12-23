"""REFERENCE — Client expressions.

What can be written with a ``ClientState`` field so that the browser
works it out by itself: comparisons, arithmetic, text, lists, and the
changes a click makes. The list is read from ``ClientBinding`` when the
page is drawn, so an operator added to the framework shows up here with
no edit.
"""

from __future__ import annotations

from bretzel import page
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose
from examples.docs.lib.blocks import client_algebra

PATH = "/expressions"

EXAMPLE = '''from bretzel import ui
from bretzel.state import ClientState, field


class Counter(ClientState):
    n: int = field(default=0)
    name: str = field(default="")


c = Counter()
ui.button("+1", on_click=c.n.increment())
ui.badge("Busy", visible=(c.n > 3) & (c.n < 10))
ui.text(c.name.upper())
'''


@page(PATH, layout=shell, title="Client expressions · Bretzel docs",
      description="Everything you can write with a ClientState field so that the "
                  "browser updates the page by itself, with no request.")
def expressions_page() -> None:
    prose(
        "# Client expressions\n\n"
        "A `ClientState` field read while a page is drawn is a link to the "
        "value in the browser. Compare it, do arithmetic with it, change its "
        "text, and give the result to a component: the browser works it out "
        "again each time the value changes, with no request. When to use it "
        "rather than server state: [Redrawing the page](/refresh).\n\n"
        f"```python\n{EXAMPLE}```\n\n"
        "Write `&`, `|` and `~` instead of `and`, `or` and `not`, and put "
        "each comparison in brackets. Here is everything you can write, with "
        "`x` and `y` standing for fields or plain values. A plain value can "
        "stand on either side: `1 + x` works as well as `x + 1`.\n\n"
        + client_algebra(),
        PATH,
    )
