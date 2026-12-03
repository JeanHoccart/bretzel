"""Rule: a choice bound to a SERVER state that no action carries.

The failure it closes
---------------------

::

    view = View()                                   # a PageState
    with ui.tabs(value=view.tab):                   # no on_change=
        ...
    shown_list()                                    # @refreshable, reads view.tab

The tab changes on screen — the control is two-way — but nothing is
posted: a server state learns a control's value with the NEXT action that
carries it (``choisir-etat-et-composant.md``, « l'action suivante
l'emporte »). Until then every zone reading ``view.tab`` stays on the old
choice: Kairos showed « Retenues » selected over the « À trier » list.
In a form that is the point — the submit carries it — so a
control inside ``with ui.form(...)`` is spared.

What the rule reads
-------------------

A CHOICE — a component whose two-way ``value`` picks among options or
children (``tabs``, ``toggle_group``, ``select``, ``radio_group``…) —
called with ``value=<state>.<field>`` where ``<state>`` is a server state
of this module (``PageState`` / ``SessionState`` / ``UserState`` /
``AppState``), with no ``on_*=`` at all nor ``url=``, outside a
``with ui.form(...)`` block, while ANOTHER line of the module reads
``.<field>`` — the zone that will not follow. A choice nobody else reads
is a form field waiting for its submit (a colour select in a dialog): spared.
A ``ClientState`` field is not judged: the browser owns it.

⚠️ A reader in another module is not seen: the rule then stays silent.
"""

from __future__ import annotations

import ast
from collections import Counter

from bretzel.lint.corpus import Module, catalogue, derived
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import keyword, ui_name
from bretzel.lint.rules.kwargs import (
    _instances,
    _state_named,
)
from bretzel.lint.symbols import symbols

RULE = "server-choice-without-action"


def _form_blocks(module: Module) -> list[tuple[int, int]]:
    """The line spans of each ``with ui.form(...)`` body."""
    return [
        (node.lineno, node.end_lineno or node.lineno)
        for node in module.nodes
        if isinstance(node, (ast.With, ast.AsyncWith))
        and any(isinstance(item.context_expr, ast.Call)
                and ui_name(item.context_expr) == "form" for item in node.items)
    ]


def _choices() -> frozenset[str]:
    """The choices of the catalogue: a two-way ``value``, an ``on_change``,
    and options or children to pick among (a text field has neither)."""
    from bretzel.introspect import ComponentInfo

    return frozenset(
        name for name, info in catalogue().items()
        if isinstance(info, ComponentInfo) and "value" in info.two_way
        and "on_change" in info.handler_kwargs
        and (info.is_container or any(p.name == "options" for p in info.params))
    )


def _candidates(module: Module) -> list[tuple[ast.Call, str, ast.Attribute]]:
    """``(call, ui name, the bound attribute)`` of each choice bound by
    ``value=<x>.<field>`` with no ``on_*=`` nor ``url=`` — read before any
    state is resolved, so a module without one costs a single walk."""
    choices = derived(f"{RULE}.choices", _choices)
    found = []
    for node in module.nodes:
        if not isinstance(node, ast.Call) or ui_name(node) not in choices:
            continue
        value = keyword(node, "value")
        if (isinstance(value, ast.Attribute) and keyword(node, "url") is None
                and not any(kw.arg and kw.arg.startswith("on_") for kw in node.keywords)):
            found.append((node, ui_name(node), value))
    return found


def check(module: Module) -> list[Finding]:
    from bretzel.state.scopes.server import ServerState

    candidates = _candidates(module)
    if not candidates:
        return []
    states = {name: state.base for name, state in symbols().states(module).items()
              if issubclass(state.base, ServerState)}
    if not states:
        return []
    instances = _instances(module, states)
    forms = _form_blocks(module)
    # Each ``value=`` is itself a read: ANOTHER line reads the field when
    # it is read more often than it is bound.
    reads = Counter(node.attr for node in module.nodes
                    if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load))
    bound_at = Counter(value.attr for _call, _name, value in candidates)
    findings: list[Finding] = []
    for node, name, value in candidates:
        state = _state_named(value.value, states, instances)
        if state is None or reads[value.attr] <= bound_at[value.attr]:
            continue
        if any(start <= node.lineno <= end for start, end in forms):
            continue
        findings.append(Finding(
            rule=RULE, path=module.path, line=node.lineno,
            message=(
                f"`ui.{name}(value={state}….{value.attr})` with no `on_change=`: "
                f"the choice changes on screen, but `{state}` is a server state — "
                f"it learns the value with the next action only, and a zone "
                f"reading `{value.attr}` stays on the old choice until then."
            ),
            hint=(
                f"Send it at once: `on_change=` a handler that takes the state "
                f"(`def changed(s: {state}) -> None: pass` — the submission fills "
                f"`s.{value.attr}`). If the server does not render by it, a "
                f"`ClientState` field needs no request."
            ),
        ))
    return findings
