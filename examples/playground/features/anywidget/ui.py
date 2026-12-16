"""``/anywidget`` — a counter drawn by its own ES module (AFM).

The three kinds of trait on one widget, and the two directions of
messages:

- ``count`` is bound to a SERVER field (``Tally.count``): the module's
  ``model.set("count", n); model.save_changes()`` writes it, and the
  "server sees" line beside redraws; a server handler that changes it
  (``+10 on the server``) reaches the module as ``change:count``;
- ``step`` is bound to a ``ClientState`` field: the slider moves it in the
  browser, and the module hears ``change:step`` with no request;
- ``label`` is a plain value;
- ``model.send({...})`` calls :func:`heard` on the server, once per
  message, in order; ``counter.send({...})`` on a Python button is a
  client action the module hears as ``msg:custom``.

Every live element carries ``data-demo="<name>"`` for the browser test
(``tests/runtime_js/test_anywidget_demo.py``).
"""

from bretzel import AnyWidget, refreshable, ui
from bretzel.state import ClientState, PageState, field


class Counter(AnyWidget):
    """A counter whose buttons and number the module draws."""

    _esm = "counter.js"
    _css = "counter.css"
    count: int = 0
    step: int = 1
    label: str = "Clicks"


class Tally(PageState):
    count: int = field(default=0)
    heard: list[str] = field(default_factory=list)


class Stride(ClientState, persist="memory"):
    step: int = field(default=1)


def heard(content: dict) -> None:
    """What the module sent, kept on the server: the last six."""
    tally = Tally()
    tally.heard = [*tally.heard, f"{content.get('op')} at {content.get('count')}"][-6:]


def add_ten() -> None:
    Tally().count += 10


@refreshable
def counter_zone() -> None:
    tally = Tally()
    stride = Stride()
    with ui.hstack(gap="lg", align="start", wrap=True):
        counter = Counter(count=tally.count, step=stride.step, label="Clicks",
                          on_message=heard, attrs={"data-demo": "widget"})
        with ui.vstack(gap="sm", classes="min-w-64"):
            with ui.form_field(label="Step (a ClientState field)"):
                ui.slider(value=stride.step, min=1, max=10, attrs={"data-demo": "step"})
            with ui.hstack(gap="sm", wrap=True):
                ui.button("Reset from Python", variant="outline", icon_left="rotate-ccw",
                          on_click=counter.send({"op": "reset"}),
                          attrs={"data-demo": "reset"})
                ui.button("+10 on the server", variant="soft", icon_left="server",
                          on_click=add_ten, attrs={"data-demo": "add-ten"})
            ui.text(f"The server sees {tally.count}.", attrs={"data-demo": "server-count"})
            ui.text("Messages the server heard:", color="muted", size="sm")
            ui.text("\n".join(tally.heard) or "(none yet)", size="sm",
                    classes="font-mono whitespace-pre", attrs={"data-demo": "heard"})


def page() -> None:
    with ui.container(width="lg"), ui.vstack(gap="lg"):
        ui.heading("AnyWidget", level=1)
        ui.text(
            "A widget written in JavaScript: an anywidget front-end module "
            "(AFM) beside its Python class, which declares the traits. The "
            "server never touches what the module draws; a redraw changes "
            "its traits, and the module hears change:<trait>.",
            color="muted",
        )
        with ui.card():
            counter_zone()
