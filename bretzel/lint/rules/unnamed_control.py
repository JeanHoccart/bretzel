"""Rule: a control nothing names.

The silence it closes
---------------------

``ui.input(value=form.city)`` renders a field with no accessible name: a
screen reader announces "edit text", and ``get_by_label("City")`` finds
nothing. The page looks right, the field works; only ``bretzel probe``
(« every control has a name ») sees it, once the page runs.

What names a control — read from the components, not listed here
-----------------------------------------------------------------

- the population is what ``ui.form_field`` names with its label
  (:func:`~bretzel.components.base.field_wiring.is_a_field_control`), less
  the controls that name themselves (``OWN_NAME``: a date picker is
  « Date » when nothing labels it), and kept to the ones whose call can
  name them — they take ``label=`` or ``placeholder=``;
- a call names it with a non-empty ``label=`` (positional too, read on
  the signature), a non-empty ``placeholder=`` where the component takes
  one (an input's placeholder, a select's empty text, the name a tags
  input keeps from it), ``aria_label=``, or ``attrs={"aria-label": …}`` /
  ``"aria-labelledby"``;
- an enclosing field — a component that names its controls
  (``NAMES_ITS_CONTROLS``: ``with ui.form_field(label=…)``) — names it,
  through any layout in between; the nearest field decides, as its
  render does.

What it does not judge
----------------------

A call it cannot read whole is left alone: ``**kwargs``, a computed
``attrs=``, a ``with`` on something that is no ``ui.*`` call (a helper
may wrap a field), a lambda. A function body is judged through the calls
to that function in the module: one call inside a labelled field names it.
A function the module never calls is judged as it stands, like a
decorated one (a ``@page``, a zone): it is an entry point, a page
registered elsewhere — a helper written to be called inside another
module's ``ui.form_field`` is the one form this reads wrong, and it takes
its field's label as ``attrs={"aria-labelledby": …}`` or a ``label=``
parameter of its own.
"""

from __future__ import annotations

import ast
import inspect
from collections import defaultdict
from dataclasses import dataclass

from bretzel.components.base.attrs import normalize_attr_name
from bretzel.lint.corpus import Module, catalogue, derived
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import keyword, ui_name

RULE = "unnamed-control"

#: The props a call names a control with, when the component takes them.
#: ``trigger=`` too: the component it is given IS the control, and its
#: words name it (``ui.combobox(…, trigger=ui.button("Status"))``).
_NAMING_PROPS = ("label", "placeholder", "trigger")
#: The attributes that name the control they land on — keys of ``attrs=``,
#: or keywords (``aria_label=``) once normalised.
_NAMING_ATTRS = frozenset({"aria-label", "aria-labelledby"})
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class _Naming:
    """How a call to one ``ui.*`` control can name it."""

    props: tuple[str, ...]      # among ``_NAMING_PROPS``, as the signature has them
    positional: tuple[str, ...]  # the names positional arguments land on


def _namings() -> dict[str, _Naming]:
    """``ui.<name>`` → how its call names it, for the controls a call must name."""
    from bretzel import ui
    from bretzel.components.base.field_wiring import is_a_field_control
    from bretzel.introspect import ComponentInfo

    def build() -> dict[str, _Naming]:
        found: dict[str, _Naming] = {}
        for name, info in catalogue().items():
            cls = getattr(ui, name, None)
            if (not isinstance(info, ComponentInfo) or cls is None
                    or not is_a_field_control(cls) or getattr(cls, "OWN_NAME", None)):
                continue
            params = list(inspect.signature(cls.__init__).parameters.values())[1:]
            props = tuple(p.name for p in params if p.name in _NAMING_PROPS)
            if not props:
                continue
            positional = tuple(p.name for p in params if p.kind in (
                p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
            found[name] = _Naming(props, positional)
        return found

    return derived(f"{RULE}.namings", build)


def _says_something(value: ast.expr | None) -> bool | None:
    """True for a value that names, False for one that does not (absent,
    ``None``, an empty or blank literal), None when it cannot be read."""
    if value is None:
        return False
    if isinstance(value, ast.Constant):
        return isinstance(value.value, str) and bool(value.value.strip())
    if isinstance(value, ast.JoinedStr):
        return bool(value.values)
    return True  # a name, a call, a binding: it says something at run time


def _call_names(call: ast.Call, naming: _Naming) -> bool | None:
    """Whether the call itself names its control; None when unreadable."""
    if any(kw.arg is None for kw in call.keywords) or any(
            isinstance(a, ast.Starred) for a in call.args):
        return None
    hidden = keyword(call, "type")
    if isinstance(hidden, ast.Constant) and hidden.value == "hidden":
        return True  # ``ui.input(type="hidden")`` is no control: nobody reaches it
    for prop in naming.props:
        value = keyword(call, prop)
        if value is None and prop in naming.positional:
            index = naming.positional.index(prop)
            value = call.args[index] if index < len(call.args) else None
        if _says_something(value):
            return True
    if any(normalize_attr_name(kw.arg) in _NAMING_ATTRS and _says_something(kw.value)
           for kw in call.keywords if kw.arg):
        return True  # ``aria_label=…`` lands as ``aria-label``
    attrs = keyword(call, "attrs")
    if attrs is None:
        return False
    if not isinstance(attrs, ast.Dict) or any(k is None for k in attrs.keys):
        return None
    return any(
        isinstance(k, ast.Constant) and k.value in _NAMING_ATTRS and _says_something(v)
        for k, v in zip(attrs.keys, attrs.values, strict=True)
    )


def _names_its_controls(name: str | None) -> bool:
    """Whether ``ui.<name>`` names the controls it holds (``NAMES_ITS_CONTROLS``)."""
    from bretzel import ui

    return name is not None and getattr(getattr(ui, name, None), "NAMES_ITS_CONTROLS", False)


def _field_label(call: ast.Call) -> ast.expr | None:
    """The label a field call passes (``label=``, or its first argument)."""
    return keyword(call, "label") or (call.args[0] if call.args else None)


class _Tree:
    """What the climb reads of a module, indexed once: each node's parent,
    the calls to each plain name, and the verdict already reached on each
    helper — its controls share it."""

    def __init__(self, module: Module) -> None:
        self.parents: dict[int, ast.AST] = {}
        self.calls: dict[str, list[ast.Call]] = defaultdict(list)
        for node in module.nodes:
            for child in ast.iter_child_nodes(node):
                self.parents[id(child)] = node
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.calls[node.func.id].append(node)
        self.helpers: dict[int, bool | None] = {}


def _context_names(node: ast.AST, tree: _Tree, seen: frozenset[str]) -> bool | None:
    """Whether what encloses ``node`` names a control drawn there: True,
    False, or None when it cannot be told."""
    child, parent = node, tree.parents.get(id(node))
    while parent is not None:
        if isinstance(parent, (ast.With, ast.AsyncWith)) and child in parent.body:
            for item in parent.items:
                ctx = item.context_expr
                name = ui_name(ctx)
                if _names_its_controls(name) and isinstance(ctx, ast.Call):
                    return _says_something(_field_label(ctx))
                if name is None:
                    return None  # a helper may open a field
        elif isinstance(parent, ast.Lambda):
            return None
        elif isinstance(parent, _FUNCTIONS):
            if parent.decorator_list:
                return False
            if parent.name in seen:
                return None
            if id(parent) not in tree.helpers:
                tree.helpers[id(parent)] = _helper_names(parent.name, tree, seen)
            return tree.helpers[id(parent)]
        child, parent = parent, tree.parents.get(id(parent))
    return False


def _helper_names(name: str, tree: _Tree, seen: frozenset[str]) -> bool | None:
    """A helper's verdict, from its call sites: uncalled, it is judged as
    an entry point (False); one unreadable call site makes it None."""
    calls = tree.calls.get(name, [])
    if not calls:
        return False
    verdicts = [_context_names(c, tree, seen | {name}) for c in calls]
    if any(v is None for v in verdicts):
        return None
    return any(verdicts)


def check(module: Module) -> list[Finding]:
    calls = [(node, name) for node in module.nodes
             if isinstance(node, ast.Call) and (name := ui_name(node)) is not None]
    if not calls:
        return []
    namings = _namings()
    tree: _Tree | None = None
    findings: list[Finding] = []
    for call, name in calls:
        naming = namings.get(name)
        if naming is None:
            continue
        if _call_names(call, naming) is not False:
            continue
        tree = tree or _Tree(module)
        if _context_names(call, tree, frozenset()) is not False:
            continue
        given = " or ".join(f"`{p}=`" for p in naming.props if p != "trigger")
        findings.append(Finding(
            rule=RULE,
            path=module.path,
            line=call.lineno,
            message=(f"`ui.{name}(...)` has no accessible name: a screen reader announces "
                     f"a bare control, and `get_by_label` finds nothing."),
            hint=(f"Set it in `ui.form_field(label=…)`, give it {given}, or "
                  f"`attrs={{\"aria-label\": …}}` when no visible words fit."),
        ))
    return findings
