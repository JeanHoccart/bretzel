"""Rule: a toggle's label written beside it — its ``label=`` exists.

The silence it closes
---------------------

It renders, and it looks right::

    with ui.hstack(gap="sm"):
        ui.switch(checked=state.show_html)
        ui.text("Show emitted HTML")

But the words are not the switch's label: a click on them does nothing,
only the 36 px rail toggles, and a screen reader announces a switch with
no name. ``ui.switch(label="Show emitted HTML", ...)`` puts the words in
the ``<label>`` the switch already is, so they toggle it.

What the rule reads
-------------------

A ``ui.switch``, ``ui.checkbox`` or ``ui.radio`` with no ``label=``,
followed in the same block by a ``ui.text`` / ``ui.label``: the words
placed where the label goes. A text BEFORE the toggle (a settings row
whose title sits on the left) is spared: that layout is a choice.
"""

from __future__ import annotations

import ast
import itertools

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import first_text, keyword, ui_name

RULE = "toggle-label-beside"

_TOGGLES = {"switch", "checkbox", "radio"}
_WORDS = {"text", "label"}


def _ui_call(statement: ast.stmt) -> ast.Call | None:
    if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
        return statement.value if ui_name(statement.value) else None
    return None


def check(module: Module) -> list[Finding]:
    findings: list[Finding] = []
    for node in module.nodes:
        body = getattr(node, "body", None)
        if not isinstance(body, list):
            continue
        for current, following in itertools.pairwise(body):
            toggle, words = _ui_call(current), _ui_call(following)
            if toggle is None or words is None:
                continue
            if ui_name(toggle) not in _TOGGLES or ui_name(words) not in _WORDS:
                continue
            if keyword(toggle, "label") is not None:
                continue
            text = first_text(words) or "…"
            findings.append(Finding(
                rule=RULE,
                path=module.path,
                line=toggle.lineno,
                message=(f"`ui.{ui_name(toggle)}` with its words beside it in a "
                         f"`ui.{ui_name(words)}({text.strip()[:30]!r})`: a click on "
                         "them does not toggle it."),
                hint=(f"Write `ui.{ui_name(toggle)}(label=..., ...)` and drop the "
                      f"`ui.{ui_name(words)}`: the words become the toggle's "
                      "`<label>`, they toggle it and they name it."),
            ))
    return findings
