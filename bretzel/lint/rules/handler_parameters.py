"""Rule: a handler parameter that nothing will fill.

The failure it closes
---------------------

``ui.tabs(value=view.tab, on_change=set_tab)`` with ::

    def set_tab(value: str) -> None: ...

passes every check, renders, and answers **500** on the first click:
``set_tab() missing 1 required positional argument: 'value'`` (Kairos).
The framework fills a handler parameter **by name** — from a
``functools.partial``, from a state annotation (``view: View``), or from
the submitted field of that name (``View.tab`` fills ``tab``). ``value``
is the component's word, not a field anyone sends.

What the rule reads
-------------------

Each ``on_change`` / ``on_click`` / ``on_submit`` / ``on_tick`` /
``on_close`` whose handler is a function defined in the SAME module (a bare name, or the first argument of a ``partial``). Each of its
required parameters — no default, not bound by the ``partial`` — must
either carry a class annotation (a state or an event payload, filled by
type), or be named after a field this module's controls send: the
attribute of a ``value=view.tab``-style binding, or a literal ``name=``.

⚠️ What it does NOT see
-----------------------

An item event (``on_item_click``, ``on_remove``…): the component posts
the item's own fields (a chart's ``label`` / ``value``, a table's row
key), which only the component knows.

A handler imported from another module, and a field sent by a control
written in another module: both are left alone rather than guessed. The
runtime says the same thing in full when the click arrives
(``actions._say_unfilled``).
"""

from __future__ import annotations

import ast

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import partial_target, ui_name

RULE = "unfilled-handler-parameter"

#: Annotations a submitted field can fill: a parameter so annotated is
#: filled by NAME, so its name is what is judged. Any other class (a
#: state, an event payload) is filled by TYPE.
_FIELD_SHAPED = frozenset({"str", "int", "float", "bool", "None", "Any"})

#: The events whose submission is the form around the control and the
#: control's own value — nothing the component adds by name.
_JUDGED_EVENTS = frozenset({"on_change", "on_click", "on_submit", "on_tick", "on_close"})


def _field_shaped(annotation: ast.expr | None) -> bool:
    if annotation is None:
        return True
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            annotation = ast.parse(annotation.value, mode="eval").body
        except SyntaxError:
            return False
    if isinstance(annotation, ast.Name):
        return annotation.id in _FIELD_SHAPED
    if isinstance(annotation, ast.Constant):
        return annotation.value is None
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return _field_shaped(annotation.left) and _field_shaped(annotation.right)
    if isinstance(annotation, ast.Subscript):  # Optional[str], list[str]…
        return _field_shaped(annotation.slice) if isinstance(
            annotation.value, ast.Name) and annotation.value.id == "Optional" else True
    return False


def _sent_names(module: Module) -> set[str]:
    """The field names this module's controls send: the attribute of a
    bound state field (``value=view.tab`` → ``tab``) and a literal ``name=``."""
    names: set[str] = set()
    for node in module.nodes:
        if not (isinstance(node, ast.Call) and ui_name(node)):
            continue
        for kw in node.keywords:
            if isinstance(kw.value, ast.Attribute):
                names.add(kw.value.attr)
            elif kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(
                    kw.value.value, str):
                names.add(kw.value.value)
    return names


def _handlers(value: ast.expr) -> list[tuple[str, int, set[str]]]:
    """``(function name, positional values bound, keyword names bound)`` for
    each server handler an ``on_*=`` value names."""
    if isinstance(value, ast.Name):
        return [(value.id, 0, set())]
    if isinstance(value, (ast.List, ast.Tuple)):
        return [h for item in value.elts for h in _handlers(item)]
    if (bound := partial_target(value)) is not None:
        return [(bound.args[0].id, len(bound.args) - 1,  # type: ignore[attr-defined]
                 {kw.arg for kw in bound.keywords if kw.arg})]
    return []


def _required(fn: ast.FunctionDef | ast.AsyncFunctionDef, bound: int,
              named: set[str]) -> list[ast.arg]:
    """The parameters of ``fn`` past ``bound`` positional values, without a
    default and not bound by keyword."""
    args = fn.args
    positional = [*args.posonlyargs, *args.args]
    defaults_from = len(positional) - len(args.defaults)
    required = [a for i, a in enumerate(positional) if i < defaults_from][bound:]
    required += [a for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)
                 if d is None]
    return [a for a in required if a.arg not in named]


def check(module: Module) -> list[Finding]:
    functions = {
        node.name: node for node in module.tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if not functions:
        return []
    sent = _sent_names(module)
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for node in module.nodes:
        if not (isinstance(node, ast.Call) and ui_name(node)):
            continue
        for kw in node.keywords:
            if kw.arg not in _JUDGED_EVENTS:
                continue
            for name, bound, named in _handlers(kw.value):
                fn = functions.get(name)
                if fn is None:
                    continue
                for arg in _required(fn, bound, named):
                    if (not _field_shaped(arg.annotation) or arg.arg in sent
                            or (name, arg.arg) in seen):
                        continue
                    seen.add((name, arg.arg))
                    findings.append(Finding(
                        rule=RULE, path=module.path, line=kw.lineno,
                        message=(
                            f"`{kw.arg}={name}`: nothing fills `{arg.arg}` — a "
                            f"handler parameter is filled BY NAME, and no "
                            f"control here sends a field `{arg.arg}`. The "
                            f"click answers 500 (missing positional argument)."
                        ),
                        hint=(
                            f"Name it after the bound field (`value=view.tab` "
                            f"sends `tab`), take the state "
                            f"(`def {name}(view: View)`), bind it with "
                            f"`partial({name}, …)`, or give it a default."
                        ),
                    ))
    return findings
