"""``/katex`` — a formula typeset in the browser by KaTeX.

``formula.js`` writes ``import katex from "katex"``: the page's import map
resolves it to the playground's folder in ``vendor/``, and the widget
links ``katex.min.css``, whose fonts the app serves beside it.

The formula's text is a trait bound to a ``ClientState`` field: the text
area writes the field, the module hears ``change:tex`` and typesets again
— no request. The buttons set the field the same way.

Every live element carries ``data-demo="<name>"`` for the browser test
(``tests/runtime_js/test_katex_demo.py``).
"""

from bretzel import AnyWidget, ui
from bretzel.state import ClientState, field

EULER = r"e^{i\pi} + 1 = 0"
GAUSS = r"\int_{-\infty}^{\infty} e^{-x^2}\,dx = \sqrt{\pi}"
BASEL = r"\sum_{n=1}^{\infty} \frac{1}{n^2} = \frac{\pi^2}{6}"


class Formula(AnyWidget):
    """A LaTeX formula, typeset."""

    _esm = "formula.js"
    _css = "formula.css"
    tex: str
    display: bool = True


class Draft(ClientState, persist="memory"):
    tex: str = field(default=GAUSS)


def page() -> None:
    draft = Draft()
    with ui.container(width="lg"), ui.vstack(gap="lg"):
        ui.heading("KaTeX", level=1)
        ui.text(
            "A library from the app's vendor/ folder: the module imports "
            "\"katex\" by name, and the widget brings its stylesheet and "
            "fonts. The formula is a trait bound to the text below: edit it, "
            "the browser typesets it again.",
            color="muted",
        )
        with ui.card(), ui.vstack(gap="md"):
            Formula(tex=draft.tex, attrs={"data-demo": "formula"})
            with ui.form_field(label="LaTeX (a ClientState field)"):
                ui.textarea(value=draft.tex, rows=2, classes="font-mono",
                            attrs={"data-demo": "tex"})
            with ui.hstack(gap="sm", wrap=True):
                ui.button("Euler", variant="outline", on_click=draft.tex.set(EULER),
                          attrs={"data-demo": "euler"})
                ui.button("Gauss", variant="outline", on_click=draft.tex.set(GAUSS))
                ui.button("Basel", variant="outline", on_click=draft.tex.set(BASEL))
