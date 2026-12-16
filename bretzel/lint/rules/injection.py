"""Rule: ``ui.html`` with anything but a literal.

``ui.html`` puts markup in the page **as markup**. It is
cleaned of what would run (``bretzel.core.sanitize``), but what is left is
still the data's: links, images loaded from anywhere, headings and layout
a user wrote. A frightening name warns one person, once, at the moment
they write it.

What warns every time is a tool. In the framework's repository that is a
frozen list of calls (``test_ui_html_call_sites_are_listed``); for an
app, freezing makes no sense — but **judging literalness** does.

- ``ui.html("<hr>")`` → a literal, no path from user input: ignored.
- ``ui.html(article.body)`` → the value comes from elsewhere. Reported,
  because that is the form that turns a database field into the page's
  own links and layout — and, before the cleaning, into a script.

The rule does not claim to detect an XSS: it makes the choice
**visible**, so that it is taken rather than suffered. The constructor
already refuses a `ClientBinding` — making the runtime write markup from
client state would be a client-driven sink.
"""

from __future__ import annotations

import ast

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import ui_name

RULE = "non-literal-html"


def _is_literal(node: ast.expr) -> bool:
    """A literal, or a concatenation / f-string of literals only."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return all(isinstance(part, ast.Constant) for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_literal(node.left) and _is_literal(node.right)
    return False


def check(module: Module) -> list[Finding]:
    findings: list[Finding] = []
    for node in module.nodes:
        if not isinstance(node, ast.Call):
            continue
        if ui_name(node) != "html":
            continue
        argument = node.args[0] if node.args else None
        if argument is None:
            argument = next((kw.value for kw in node.keywords if kw.arg == "text"), None)
        if argument is None or _is_literal(argument):
            continue
        findings.append(
            Finding(
                rule=RULE,
                path=module.path,
                line=node.lineno,
                message=(
                    "`ui.html(…)` receives a non-literal value: its markup "
                    "reaches the page as markup — cleaned of scripts, but "
                    "its links, images and layout are the data's."
                ),
                hint=(
                    "Text is `ui.text(value)`, which escapes it; formatted "
                    "text a user wrote is `ui.markdown`. A highlighted or "
                    "bold run inside a line "
                    "is composed, not written: `with ui.text(): "
                    "ui.text(...); ui.mark(...)`. If the markup is meant "
                    "(a CMS body), say so at the call site: `# bretzel: allow non-literal-html "
                    "— <why>`."
                ),
            )
        )
    return findings
