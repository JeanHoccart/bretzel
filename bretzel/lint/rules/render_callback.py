"""Rule: a ``render=`` callback that builds a component and returns none.

The failure it closes
---------------------

::

    def status_cell(value, row):
        ui.badge(value)

    ui.column("status", render=status_cell)

reads as a cell that shows a badge. A callback runs OUTSIDE any parent,
though: what it does not return is not shown, and the framework refuses
it at render time (``call_render`` — "built … and returned None"), so the
page answers 500 on its first render. Nothing before that says so: the
module imports, ``bretzel check`` was green, and the screen that holds
the table is the one that breaks.

What the rule reads
-------------------

The callback kwargs the framework calls through ``call_render`` —
``render=`` (a column, a diagram, a select's option), ``head_render=``
(a table's header) and ``empty=`` (the empty state of a table, a diagram,
a chart). Their value is a function of the SAME module, named bare or as
the first argument of a ``partial``. It is reported when its own body
(not a function nested in it) builds a ``ui.*`` component and returns no
value anywhere.

A callback that builds nothing and returns nothing stays an empty cell,
on purpose — the runtime spares it, so does the rule. A generator is
not judged, nor is ``ui.filter_each(empty=…)``: it calls its callback
inside the list, where what it builds is shown.

⚠️ What it does NOT see
-----------------------

A callback imported from another module, a method (``render=self.cell``),
a component built through a helper the callback calls (``badge_for(v)``
with no ``return``). The runtime still refuses those, at the first render.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import partial_target, ui_name

RULE = "render-callback-returns-nothing"

#: The kwargs whose callback the framework calls through ``call_render``.
CALLBACK_KWARGS = frozenset({"render", "head_render", "empty"})

#: The calls whose callback is called INSIDE a parent, where what it
#: builds lands: ``ui.filter_each(empty=…)`` builds its empty state in
#: the list, like its body.
_BUILT_IN_PLACE = frozenset({"filter_each"})

_Function = ast.FunctionDef | ast.AsyncFunctionDef
_NESTED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)


def _own_nodes(function: _Function) -> Iterator[ast.AST]:
    """The nodes of ``function``'s body, not those of a function nested in it."""
    stack: list[ast.AST] = list(function.body)
    while stack:
        node = stack.pop()
        yield node
        stack.extend(child for child in ast.iter_child_nodes(node)
                     if not isinstance(child, _NESTED))


def builds_and_returns_nothing(function: _Function) -> bool:
    """Does ``function`` build a ``ui.*`` component and return no value?"""
    builds = False
    for node in _own_nodes(function):
        if isinstance(node, ast.Yield | ast.YieldFrom):
            return False
        if isinstance(node, ast.Return) and node.value is not None and not (
                isinstance(node.value, ast.Constant) and node.value.value is None):
            return False
        if isinstance(node, ast.Call) and ui_name(node) is not None:
            builds = True
    return builds


def _callback_name(value: ast.expr) -> str | None:
    """``cell`` for ``cell`` and for ``partial(cell, …)``."""
    if isinstance(value, ast.Name):
        return value.id
    bound = partial_target(value)
    return bound.args[0].id if bound is not None else None  # type: ignore[attr-defined]


def check(module: Module) -> list[Finding]:
    passed = [
        (keyword, name)
        for node in module.nodes
        if isinstance(node, ast.Call) and ui_name(node) not in _BUILT_IN_PLACE
        for keyword in node.keywords
        if keyword.arg in CALLBACK_KWARGS and (name := _callback_name(keyword.value))
    ]
    if not passed:
        return []
    defined: dict[str, list[_Function]] = {}
    for node in module.nodes:
        if isinstance(node, _Function):
            defined.setdefault(node.name, []).append(node)
    # Every definition of the name must be at fault: two ``def cell`` in
    # two pages are two callbacks, and the rule cannot tell which one a
    # call receives. Judged once per name, however many columns share it.
    at_fault = {name: bool(defined.get(name)) and all(
                    builds_and_returns_nothing(f) for f in defined[name])
                for _, name in passed}
    findings: list[Finding] = []
    for keyword, name in passed:
        if not at_fault[name]:
            continue
        findings.append(
            Finding(
                rule=RULE,
                path=module.path,
                line=keyword.value.lineno,
                message=(
                    f"`{keyword.arg}={name}`: `{name}` builds a component "
                    f"and returns nothing. A callback runs outside any "
                    f"parent, so what it does not return is not shown — "
                    f"the framework refuses it, and the page answers 500 "
                    f"on its first render."
                ),
                hint=(
                    "Return the component (`return ui.badge(…)`), or build "
                    "several inside `with ui.hstack() as cell:` and "
                    "`return cell`."
                ),
            )
        )
    return findings
