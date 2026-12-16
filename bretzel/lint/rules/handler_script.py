"""Rule: JavaScript an app writes — in an ``on_*``, an attribute, ``ui.html``.

An ``on_*`` takes Python functions and client actions — what the
framework writes for you (``state.x.set(1)``, ``dialog.open()``,
``bretzel.copy(text)``, ``widget.send(msg)``), alone or in a list. A
string there is JavaScript the app wrote, and the construction refuses it
(``refuse_raw_script``); this rule says so before the page is
drawn, at the line that writes it::

    ui.button("Saluer", on_click=f"alert('Bonjour {eleve.nom}')")   # reported

It was the escape hatch the rule once only watched for
injection — a value pasted into the script (a pupil named ``O'Brien``
closes the string, a crafted name runs). The hatch is closed rather than
guarded: JavaScript of the app's own lives in an ``AnyWidget`` module,
an ES module beside the Python file, which the page loads and no value
is pasted into.

Reported:

- an ``on_*`` keyword whose value — or an item of its list — is a string:
  a literal, an f-string, a ``+`` concatenation, a ``%`` or ``.format()``,
  a ``"; ".join(…)``; a name bound to one; the call of a function of the
  module returning one;
- ``ClientAction(…)`` written in the app: the type marks what the
  framework wrote, and an app that builds one writes raw JavaScript past
  the refusal;
- an attribute the page runs (``runs_script``: ``on…``, ``bz-*``,
  ``hx-on…``…) given a string, in ``attrs={…}`` or ``**{…}`` — the
  construction refuses it too; ``tag="script"``;
- ``ui.html(…)`` given markup, literal or a constant, that the cleaning
  cuts (``removed_markup``): a ``<script>``, an ``onerror=``, a
  ``javascript:`` URL — or an element it does not know, which the page
  would lose without a word.

A name imported from another module of the pass (``from features.shell
import OPEN_WALL``) is judged by what that module binds it to; a
``{"on_click": …}`` dict, the shape spread as ``**kwargs``, is judged as
the keyword it becomes.
"""

from __future__ import annotations

import ast
from pathlib import Path

import bretzel
from bretzel.components.base.attrs import is_script_tag, runs_script
from bretzel.core.sanitize import removed_markup
from bretzel.lint.corpus import Module, current, derived
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import bindings, keyword, module_constants, ui_name
from bretzel.lint.rules._theme_calls import dict_items

# The framework builds its own actions: the refusal is for the app's code.
FRAMEWORK = Path(bretzel.__file__).resolve().parent

RULE = "handler-script"

#: ``on_*`` keywords that are no browser handler: an identity door's
#: redirect PATHS (``oauth.OIDC(on_denied="/login", on_success="/")``).
_NOT_HANDLERS = frozenset({"on_denied", "on_success"})

_HINT = (
    "An `on_*` takes a Python function or a client action — "
    "`state.x.set(1)`, `state.items.append(x)`, `dialog.open()`, "
    "`bretzel.copy(text)`, `widget.send(msg)` — or a list of them. "
    "JavaScript of the app's own is a widget: `class Sheet(AnyWidget): "
    "_esm = \"sheet.js\"` (`bretzel describe AnyWidget`)."
)

type Bound = dict[str, list[ast.expr | None]]


def _is_text(node: ast.expr) -> bool:
    """Whether ``node`` writes a string: a literal, an f-string, a
    concatenation, a ``%`` / ``.format()`` / ``.join()`` on a string."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod):
        return _is_text(node.left) or (isinstance(node.op, ast.Add) and _is_text(node.right))
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("format", "join")):
        return _is_text(node.func.value)
    return False


def _constants_of_the_pass() -> dict[str, list[ast.expr]]:
    """What the pass's modules bind each top-level name to — what an
    imported constant stands for."""
    found: dict[str, list[ast.expr]] = {}
    for module in current():
        for name, value in module_constants(module.tree).items():
            found.setdefault(name, []).append(value)
    return found


def _constants() -> dict[str, list[ast.expr]]:
    return derived(f"{RULE}.constants", _constants_of_the_pass)


def _imported(module: Module) -> frozenset[str]:
    return frozenset(alias.asname or alias.name for node in module.tree.body
                     if isinstance(node, ast.ImportFrom) for alias in node.names)


def _writes_script(value: ast.expr, bound: Bound, functions: dict[str, ast.AST],
                   seen: frozenset[str] = frozenset(),
                   imported: frozenset[str] = frozenset()) -> bool:
    """Whether an ``on_*`` value is, or holds, a string the app wrote."""
    def again(node: ast.expr, more: frozenset[str] = frozenset()) -> bool:
        return _writes_script(node, bound, functions, seen | more, imported)

    if isinstance(value, ast.List | ast.Tuple):
        return any(again(item) for item in value.elts)
    if isinstance(value, ast.IfExp):
        return again(value.body) or again(value.orelse)
    if _is_text(value):
        return True
    if isinstance(value, ast.Name) and value.id not in seen:
        if value.id in imported and not bound.get(value.id):
            return any(_is_text(v) for v in _constants().get(value.id, ()))
        return any(v is not None and again(v, frozenset({value.id}))
                   for v in bound.get(value.id, []))
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
            and value.func.id in functions and value.func.id not in seen):
        return any(isinstance(node, ast.Return) and node.value is not None
                   and again(node.value, frozenset({value.func.id}))
                   for node in ast.walk(functions[value.func.id]))
    return False


def _finding(module: Module, line: int, message: str) -> Finding:
    return Finding(rule=RULE, path=module.path, line=line, message=message, hint=_HINT)


def check(module: Module) -> list[Finding]:
    if module.resolved.is_relative_to(FRAMEWORK):
        return []
    findings: list[Finding] = []
    bound: Bound = bindings(module.nodes)
    functions = {f.name: f for f in module.tree.body
                 if isinstance(f, ast.FunctionDef | ast.AsyncFunctionDef)}
    imported = _imported(module)

    def handlers(node: ast.AST) -> list[tuple[str, ast.expr]]:
        if isinstance(node, ast.Call):
            return [(k.arg, k.value) for k in node.keywords
                    if k.arg and k.arg.startswith("on_") and k.arg not in _NOT_HANDLERS]
        if isinstance(node, ast.Dict):
            return [(k.value, v) for k, v in zip(node.keys, node.values, strict=True)
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                    and k.value.startswith("on_")]
        return []

    for node in module.nodes:
        if isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Name) and func.id == "ClientAction") or (
                    isinstance(func, ast.Attribute) and func.attr == "ClientAction"):
                findings.append(_finding(
                    module, node.lineno,
                    "`ClientAction(…)` marks the actions the framework writes; built "
                    "by the app, it is raw JavaScript past the refusal."))
                continue
            if ui_name(node) == "html" and (cut := _cut_markup(
                    node.args[0] if node.args else keyword(node, "text"), bound, imported)):
                shown = ", ".join(cut[:4]) + (", …" if len(cut) > 4 else "")
                findings.append(_finding(
                    module, node.lineno,
                    f"`ui.html` given markup the page does not keep: {shown}. "
                    f"The cleaning drops what would run and what it does not know."))
            tag = keyword(node, "tag")
            if isinstance(tag, ast.Constant) and is_script_tag(tag.value):
                findings.append(_finding(
                    module, node.lineno,
                    "`tag=\"script\"` makes the text a script: the construction refuses it."))
            for name, value in _script_attrs(node, bound, functions, imported):
                findings.append(_finding(
                    module, value.lineno,
                    f"`{name}` is an attribute the page runs, given a string: the "
                    f"construction refuses it."))
        for name, value in handlers(node):
            if _writes_script(value, bound, functions, imported=imported):
                shown = ast.unparse(value)
                shown = shown if len(shown) <= 70 else shown[:67] + "..."
                findings.append(_finding(
                    module, value.lineno,
                    f"`{name}={shown}` is JavaScript written as a string: an "
                    f"`on_*` refuses it at construction."))
    return findings


def _cut_markup(text: ast.expr | None, bound: Bound, imported: frozenset[str]) -> list[str]:
    """What the cleaning cuts from ``ui.html``'s text written in the code."""
    if isinstance(text, ast.Name):
        values = bound.get(text.id) or []
        if not values and text.id in imported:
            values = _constants().get(text.id, [])
        return [cut for v in values if v is not None for cut in _cut_markup(v, {}, frozenset())]
    if isinstance(text, ast.Constant) and isinstance(text.value, str):
        return removed_markup(text.value)
    return []


def _script_attrs(call: ast.Call, bound: Bound, functions: dict[str, ast.AST],
                  imported: frozenset[str]) -> list[tuple[str, ast.expr]]:
    """The ``(name, value)`` of ``attrs={…}`` / ``**{…}`` that the page runs,
    given a string the app wrote. Not on an ``Element``: the framework's
    tree node, built below the component that judges its attributes."""
    func = call.func
    if (func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)) == "Element":
        return []
    found: list[tuple[str, ast.expr]] = []
    for kw in call.keywords:
        if kw.arg not in ("attrs", None):
            continue
        for name, _key, value in dict_items(kw.value):
            literal = value.value if isinstance(value, ast.Constant) else ""
            if (runs_script(name, literal)
                    and _writes_script(value, bound, functions, imported=imported)):
                found.append((name, value))
    return found
