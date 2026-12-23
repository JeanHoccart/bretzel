"""Rule: a kwarg passed to ``ui.*`` that the component does not accept.

**Why this rule still exists although the base layer refuses.** An
unknown kwarg that reached the DOM would be an inert attribute:
``ui.input(label="…")`` would render ``<input label="Display name">``,
with no label displayed at all.

The base layer **raises** (cf. ``attrs.py`` § declared escape
hatch), which makes this rule redundant… at runtime only. It keeps one
reason to exist, and it counts: **it sees without executing.** A
component in a branch never taken, a rarely rendered page, a path behind
an ``if`` — the base layer will only raise the day somebody goes through
there. The rule reads the call site, so it sees it straight away.

It counts the positional arguments too: ``ui.card(title)`` raises — a
card takes none, its text goes inside it. Same reason to exist: the call
is read before it runs.

It reads the framework methods of a state the same way: ``Todos.lock("todos")``
or ``Todos().load("x")`` raise, both take their key by name. A state is a
class the module declares or imports from another file of the app
(``state.py`` / ``logic.py``), whose bases lead to a framework state; a
name the app's class defines itself is the app's, and is not judged.

⚠️ It does NOT judge the anchor family (``href`` / ``target`` / ``rel`` /
``download``): those are declared raw attributes, legitimate with
``tag="a"``, and whether they land on a link depends on the
component's tag. The constructor refuses a stray one
(``attrs.refuse_stray_anchor_attrs``), gated by
``test_a_link_attribute_lands_on_a_link``, and the rule
``link-attribute-off-a-link`` says it before anything runs.

The rule is **pure**: it takes a module and the API index, it knows
neither corpus nor floor (cf. :mod:`bretzel.lint.corpus`).
"""

from __future__ import annotations

import ast
import importlib
import inspect
from pathlib import Path
from typing import Any

import bretzel
from bretzel.introspect.components import REFUSING_KWARGS
from bretzel.introspect.retired import RETIRED
from bretzel.lint.corpus import Module, catalogue, derived
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import bindings, ui_name
from bretzel.lint.symbols import symbols

RULE = "unknown-kwarg"

#: The framework's own files: they import its internals, an app does not.
FRAMEWORK = Path(bretzel.__file__).resolve().parent

#: The raw HTML escape hatch is NOT redeclared here: it is read from the
#: base layer (:func:`bretzel.components.base.attrs.is_declared_raw_attr`),
#: which enforces it at runtime. One table, one
#: behaviour — otherwise the lint and the runtime would end up no longer
#: saying the same thing, and it is the lint one would believe.
#:
#: ``hx_`` is added here alone: the base layer refuses it (it only admits
#: the hyphenated form), so it would be reported as an unknown kwarg —
#: but :mod:`bretzel.lint.rules.transport` diagnoses it BETTER, by saying
#: what is really missing (the HMAC signature). One problem, one finding.
_TRANSPORT_PREFIXES = ("hx_", "hx-")

#: A sentinel: the symbol exists but cannot be judged here.
#:
#: A dedicated object, and not an empty ``frozenset()`` compared by
#: identity: CPython does not guarantee it will never intern the empty
#: frozenset, and a component accepting nothing would then become
#: indistinguishable from a helper — silently, in the direction that
#: reports NOTHING.
_NOT_JUDGED: object = object()


def _accepted(ui_name: str) -> frozenset[str] | object | None:
    """What ``ui.<name>`` accepts.

    ``None`` = the symbol does not exist. :data:`_NOT_JUDGED` = it exists
    but **we do not judge it**: the helpers (``ui.each``,
    ``ui.notification``, ``ui.column``…) have their own contract and
    raise by themselves on an unknown kwarg — running them through the
    catch-all's mill would produce false positives on those declaring
    ``**kwargs``, for no gain since they are not silent. The raw-HTML
    catch-all, by contrast, is a components matter.
    """
    return derived(f"{RULE}.accepted", _accepted_by_name).get(ui_name)


def _accepted_by_name() -> dict[str, frozenset[str] | object]:
    """:func:`_accepted` for every symbol, built once per pass."""
    from bretzel.introspect import FOCUS_BOUND_KWARGS, RESERVED_KWARGS, ComponentInfo

    return {
        name: frozenset(
            {p.name for p in info.params}
            | set(RESERVED_KWARGS)
            | set(info.handler_kwargs)
            | set(info.named_slots)
        )
        # ``autofocus`` and ``keyshortcuts`` are reserved (the socle reads
        # them) but refused where the component declares no
        # ``FOCUS_TARGET``: said here before run.
        - (FOCUS_BOUND_KWARGS if info.focus_target is None else set())
        # A name the component declares it does not take (``REFUSED_PROPS``):
        # a universal one among them (``tag``) is refused at construction.
        - {name for name, _ in info.refused}
        if isinstance(info, ComponentInfo)
        else _helper_arguments(name)
        for name, info in catalogue().items()
    }


def _closed_arguments(obj: Any) -> frozenset[str] | object:
    """The keyword arguments ``obj`` takes, when its signature says them
    all: a ``**kwargs`` that forwards somewhere is :data:`_NOT_JUDGED`. A
    ``**retired`` only exists to refuse (``ui.notification(variant=)``
    says to write ``color=``): it closes the signature, it opens nothing."""
    try:
        params = inspect.signature(obj).parameters.values()
    except (TypeError, ValueError):
        return _NOT_JUDGED
    if any(p.kind is p.VAR_KEYWORD and p.name != REFUSING_KWARGS for p in params):
        return _NOT_JUDGED
    return frozenset(p.name for p in params
                     if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY))


def _helper_arguments(name: str) -> frozenset[str] | object:
    """A ``ui.*`` helper (``ui.each``, ``ui.notification``…) is judged on
    its signature. It raises by itself on an unknown kwarg — but only the
    day the line runs, and a handler or a rare branch may wait weeks."""
    from bretzel import ui

    return _closed_arguments(getattr(ui, name, None))


def _positional_room(ui_name: str) -> int | None:
    """How many positional arguments ``ui.<name>`` takes; ``None`` = no limit
    (a ``*args``, or a signature that cannot be read)."""
    return derived(f"{RULE}.positional", _positional_by_name).get(ui_name)


def _positional_by_name() -> dict[str, int | None]:
    """:func:`_positional_room` for every symbol, built once per pass."""
    from bretzel import ui

    return {name: _room(getattr(ui, name, None)) for name in catalogue()}


def _room(obj: Any) -> int | None:
    try:
        params = inspect.signature(obj).parameters.values()
    except (TypeError, ValueError):
        return None
    if any(p.kind is p.VAR_POSITIONAL for p in params):
        return None
    return sum(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params)


def _too_many_positionals(module: Module, node: ast.Call, name: str) -> Finding | None:
    """``ui.card("Title")``: more positional arguments than the signature has."""
    room = _positional_room(name)
    given = len(node.args)
    if room is None or given <= room or any(isinstance(a, ast.Starred) for a in node.args):
        return None
    from bretzel.introspect import ComponentInfo

    takes = "no positional argument" if room == 0 else (
        f"{room} positional argument{'s' if room > 1 else ''}")
    info = catalogue().get(name)
    inside = (f" Its content goes inside: `with ui.{name}(): ui.text(…)`."
              if isinstance(info, ComponentInfo) and info.is_container else "")
    return Finding(
        rule=RULE, path=module.path, line=node.lineno,
        message=f"`ui.{name}` takes {takes}, {given} given — it raises when this line runs.",
        hint=f"`bretzel describe {name}` shows what it takes.{inside}",
    )


def _framework_names(module: Module) -> tuple[dict[str, Any], list[Finding]]:
    """What ``from bretzel… import`` binds in this module, and the names it
    asks for that do not exist — ``from bretzel.state import follow`` after
    ``follow`` was retired fails at import, a step this rule runs before."""
    bound: dict[str, Any] = {}
    findings: list[Finding] = []
    for node in module.nodes:
        if not (isinstance(node, ast.ImportFrom) and node.level == 0 and node.module
                and (node.module == "bretzel" or node.module.startswith("bretzel."))):
            continue
        try:
            source = importlib.import_module(node.module)
        except ImportError:
            findings.append(Finding(
                rule=RULE, path=module.path, line=node.lineno,
                message=f"`{node.module}` does not exist.",
                hint="`bretzel describe` lists the real surface.",
            ))
            continue
        for alias in node.names:
            if alias.name == "*":
                continue
            # A retired name the framework still keeps for itself, under an
            # internal module (``bretzel.state.scopes.client``): the import
            # works, the name is not the app's to use.
            if (alias.name in RETIRED and hasattr(source, alias.name)
                    and not module.resolved.is_relative_to(FRAMEWORK)):
                findings.append(Finding(
                    rule=RULE, path=module.path, line=node.lineno,
                    message=f"`{alias.name}` is internal to the framework, not an app's to import.",
                    hint=RETIRED[alias.name],
                ))
                continue
            if hasattr(source, alias.name):
                bound[alias.asname or alias.name] = getattr(source, alias.name)
                continue
            try:
                importlib.import_module(f"{node.module}.{alias.name}")
            except ImportError:
                findings.append(Finding(
                    rule=RULE, path=module.path, line=node.lineno,
                    message=f"`{node.module}` has no `{alias.name}`: this import fails.",
                    hint=RETIRED.get(alias.name)
                    or f"`bretzel describe {alias.name}` finds what it became, if it moved.",
                ))
    return bound, findings


def _framework_calls(module: Module, bound: dict[str, Any]) -> list[Finding]:
    """A keyword no framework callable reads: ``@refreshable(broadcast=…)``,
    ``Bretzel(texts=…)`` — each a ``TypeError`` at import, said here first."""
    findings: list[Finding] = []
    for node in module.nodes:
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in bound):
            continue
        accepted = _closed_arguments(bound[node.func.id])
        if accepted is _NOT_JUDGED:
            continue
        for keyword in node.keywords:
            if keyword.arg and keyword.arg not in accepted:  # type: ignore[operator]
                findings.append(Finding(
                    rule=RULE, path=module.path, line=keyword.lineno,
                    message=(f"`{node.func.id}({keyword.arg}=…)`: not one of its "
                             f"arguments — a TypeError when this line runs."),
                    hint=f"`bretzel describe {node.func.id}` shows what it takes.",
                ))
    return findings


def _framework_method(base: type, name: str) -> list[inspect.Parameter] | None:
    """The parameters a caller gives ``base.<name>`` — the framework's own
    public method, ``self``/``cls`` left out; None for anything else."""
    if name.startswith("_"):
        return None
    for klass in base.__mro__:
        if name in vars(klass):
            raw = vars(klass)[name]
            break
    else:
        return None
    if not klass.__module__.startswith("bretzel."):
        return None
    if isinstance(raw, (classmethod, staticmethod)):
        fn, drop = raw.__func__, int(isinstance(raw, classmethod))
    elif inspect.isfunction(raw):
        fn, drop = raw, 1
    else:
        return None
    try:
        return list(inspect.signature(fn).parameters.values())[drop:]
    except (TypeError, ValueError):
        return None


def _state_named(value: ast.expr, states: dict[str, Any], instances: dict[str, str]
                 ) -> str | None:
    """``Todos`` for ``Todos``, ``Todos()``, and a name only ever bound to ``Todos()``."""
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        return value.func.id if value.func.id in states else None
    if isinstance(value, ast.Name):
        return value.id if value.id in states else instances.get(value.id)
    return None


def _instances(module: Module, states: dict[str, Any]) -> dict[str, str]:
    """``{todos: "Todos"}`` for a name the module only ever assigns ``Todos()``
    — a name also bound to something else is not judged."""
    found: dict[str, str] = {}
    for name, values in bindings(module.nodes).items():
        made = {_state_named(v, states, {}) if isinstance(v, ast.Call) else None
                for v in values}
        if len(made) == 1 and None not in made:
            found[name] = next(iter(made))  # type: ignore[assignment]
    return found


def _state_method_calls(module: Module) -> list[Finding]:
    """``Todos.lock("todos")``: a framework method of a state called with an
    argument its signature refuses — a ``TypeError`` when this line runs;
    and a client-algebra method that was renamed (``log.push(…)``)."""
    states = symbols().states(module)
    if not states:
        return []
    instances = _instances(module, states)
    findings: list[Finding] = []
    for node in module.nodes:
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if renamed := _renamed_algebra_call(node, module, states, instances):
            findings.append(renamed)
            continue
        state = _state_named(node.func.value, states, instances)
        if state is None:
            continue
        base, own = states[state].base, states[state].names
        method = node.func.attr
        params = None if method in own else _framework_method(base, method)
        if params is None:
            continue
        call = f"`{state}.{method}`"
        positional = [p for p in params
                      if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        named = [p.name for p in params
                 if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
        keyword_only = [p.name for p in params if p.kind is p.KEYWORD_ONLY]
        if (not any(p.kind is p.VAR_POSITIONAL for p in params)
                and not any(isinstance(a, ast.Starred) for a in node.args)
                and len(node.args) > len(positional)):
            takes = ("no positional argument" if not positional else
                     f"{len(positional)} positional argument{'s' * (len(positional) > 1)}")
            spelled = ", ".join(f"{name}=…" for name in keyword_only)
            findings.append(Finding(
                rule=RULE, path=module.path, line=node.lineno,
                message=(f"{call} takes {takes}, {len(node.args)} given — "
                         f"a TypeError when this line runs."),
                hint=(f"Name them: `{state}.{method}({spelled})`." if spelled
                      else f"`{state}.{method}()` takes no argument."),
            ))
        if not any(p.kind is p.VAR_KEYWORD for p in params):
            findings.extend(
                Finding(
                    rule=RULE, path=module.path, line=keyword.lineno,
                    message=(f"`{state}.{method}({keyword.arg}=…)`: not one of its arguments — "
                             f"a TypeError when this line runs."),
                    hint=f"It takes: {', '.join(named) or 'nothing'}.",
                )
                for keyword in node.keywords
                if keyword.arg and keyword.arg not in named
            )
    return findings


def _renamed_algebra_call(node: ast.Call, module: Module, states: dict[str, Any],
                          instances: dict[str, str]) -> Finding | None:
    """``events.log.push(…)`` on a ``ClientState`` field: a method the
    client algebra renamed — an ``AttributeError`` when the page renders,
    said here for the branch that never does."""
    from bretzel.state import ClientState
    from bretzel.state.scopes.client import RENAMED_METHODS

    method = node.func.attr
    if method not in RENAMED_METHODS or not isinstance(node.func.value, ast.Attribute):
        return None
    state = _state_named(node.func.value.value, states, instances)
    if state is None or not issubclass(states[state].base, ClientState):
        return None
    return Finding(
        rule=RULE, path=module.path, line=node.lineno,
        message=(f"`{state}.{node.func.value.attr}.{method}()`: the client algebra has "
                 f"no `.{method}` any more — an AttributeError when this line renders."),
        hint=f"Write {RENAMED_METHODS[method]}.",
    )


def _is_component(ui_name: str) -> bool:
    from bretzel.introspect import ComponentInfo

    return isinstance(catalogue().get(ui_name), ComponentInfo)


def _is_raw_attr(name: str) -> bool:
    from bretzel.components.base.attrs import (
        is_declared_raw_attr,
        is_passthrough_attr,
    )

    return (
        is_passthrough_attr(name)
        or is_declared_raw_attr(name)
        or name.startswith(_TRANSPORT_PREFIXES)
    )


def check(module: Module) -> list[Finding]:
    """The kwargs no component called here reads, the framework names
    imported that do not exist, and the keywords its callables refuse."""
    bound, findings = _framework_names(module)
    findings.extend(_framework_calls(module, bound))
    findings.extend(_state_method_calls(module))
    for node in module.nodes:
        if not isinstance(node, ast.Call):
            continue
        name = ui_name(node)
        if name is None:
            continue
        accepted = _accepted(name)
        if accepted is None:
            findings.append(
                Finding(
                    rule=RULE,
                    path=module.path,
                    line=node.lineno,
                    message=f"`ui.{name}` does not exist.",
                    hint="`bretzel describe` lists the real surface.",
                )
            )
            continue
        if positional := _too_many_positionals(module, node, name):
            findings.append(positional)
        if accepted is _NOT_JUDGED:
            continue
        if not _is_component(name):
            findings.extend(
                Finding(
                    rule=RULE, path=module.path, line=keyword.lineno,
                    message=(f"`ui.{name}({keyword.arg}=…)`: not one of its "
                             f"arguments — it raises when this line runs."),
                    hint=f"`bretzel describe {name}` shows what it takes.",
                )
                for keyword in node.keywords
                if keyword.arg and keyword.arg not in accepted  # type: ignore[operator]
            )
            continue
        for keyword in node.keywords:
            if not keyword.arg or _is_raw_attr(keyword.arg):
                continue
            if keyword.arg not in accepted:
                findings.append(
                    Finding(
                        rule=RULE,
                        path=module.path,
                        line=keyword.lineno,
                        message=(
                            f"`ui.{name}({keyword.arg}=…)`: the "
                            f"component does not read this kwarg — it will go "
                            f"into the DOM as an inert attribute, with no "
                            f"error and no effect."
                        ),
                        hint=(
                            f"`bretzel describe {name}` shows what it "
                            f"accepts; for a deliberate HTML attribute, "
                            f"`attrs={{...}}`."
                        ),
                    )
                )
    return findings
