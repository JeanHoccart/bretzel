"""Rule: a ``Topic`` wired on one side only.

A topic read by a function that nothing writes leaves its zones frozen; a
topic written but read by nothing redraws nothing. Neither raises: the page
renders, and it just never changes. Reading across the whole corpus is what
tells them apart, so this module also gives ``bretzel features`` its map of
who reads and writes each topic.

A write is a ``@writes(TOPIC)`` or a ``refresh(TOPIC)``, including one in a
``for topic in (A, B): refresh(topic)``. A topic handed around as an argument
is out of reach: it would take real data flow.

A topic is the one its module declares, not a spelling: two features each
declaring ``CHANGES`` have two topics. A name is followed to its
declaration through the imports (``bretzel.lint.symbols``); one that
cannot be followed (``writes.CHANGES``) counts for every topic so named —
a missed fault rather than a false one.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from bretzel.lint.corpus import Module, current, derived
from bretzel.lint.report import Finding
from bretzel.lint.symbols import Symbols, symbols

RULE = "topic-half-wired"

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
#: The calls through which a module touches a topic.
_TOUCHING = frozenset({"reads", "writes", "refresh"})


@dataclass
class TopicUses:
    """Where one topic is declared, and the functions touching it."""

    name: str
    path: Path
    line: int
    readers: set[str] = field(default_factory=set)
    writers: set[str] = field(default_factory=set)


#: A topic is its declaring module and its name there.
type TopicKey = tuple[str, str]


def _name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _declared(found: Sequence[Module]) -> dict[TopicKey, TopicUses]:
    topics: dict[TopicKey, TopicUses] = {}
    for module in found:
        for stmt in module.tree.body:
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and isinstance(stmt.value, ast.Call)
                and _name(stmt.value.func) == "Topic"
            ):
                name = stmt.targets[0].id
                topics[(module.key, name)] = TopicUses(name, module.path, stmt.lineno)
    return topics


def _loops(func: ast.AST) -> dict[str, list[ast.expr]]:
    """``{loop variable: what it walks}`` for a ``for`` over a literal."""
    return {
        node.target.id: list(node.iter.elts)
        for node in ast.walk(func)
        if isinstance(node, ast.For)
        and isinstance(node.target, ast.Name)
        and isinstance(node.iter, (ast.Tuple, ast.List))
    }


def _inside(node: ast.AST, func: ast.AST) -> bool:
    """``node`` is written in ``func``'s body or signature."""
    start = (node.lineno, node.col_offset)
    end = (node.end_lineno, node.end_col_offset)
    return ((func.lineno, func.col_offset) <= start
            and end <= (func.end_lineno, func.end_col_offset))


def topics_in(found: Sequence[Module], index: Symbols | None = None
              ) -> dict[TopicKey, TopicUses]:
    """Every topic declared in ``found``, with what reads and writes it.
    ``index`` resolves the names: the pass's, or one built on ``found``."""
    topics = _declared(found)
    if not topics:
        return {}
    index = index or Symbols(found)
    by_name: dict[str, list[TopicKey]] = {}
    for key in topics:
        by_name.setdefault(key[1], []).append(key)

    def keys(module: Module, expr: ast.expr) -> list[TopicKey]:
        if isinstance(expr, ast.Name):
            origin = index.origin(module, expr.id)
            if origin is not None:
                key = (origin[0].key, origin[1])
                return [key] if key in topics else []
            name: str | None = index.imported(module, expr.id)
        else:
            name = _name(expr)
        return by_name.get(name, []) if name else []

    def note(module: Module, expr: ast.expr, side: str, label: str) -> None:
        for key in keys(module, expr):
            getattr(topics[key], side).add(label)

    for module in found:
        if not any(word in module.source for word in _TOUCHING):
            continue  # most modules touch no topic: not even walked
        # Read from the module's one walk: walking each function again
        # would walk a nested function once per function around it.
        calls = [node for node in module.nodes if isinstance(node, ast.Call)
                 and _name(node.func) == "refresh" and node.args]
        for func in module.nodes:
            if not isinstance(func, _FUNCTIONS):
                continue
            for decorator in func.decorator_list:
                if isinstance(decorator, ast.Call):
                    kind = _name(decorator.func)
                    if kind in ("reads", "writes"):
                        side = "readers" if kind == "reads" else "writers"
                        for arg in decorator.args:
                            note(module, arg, side, func.name)
            refreshes = [node for node in calls if _inside(node, func)]
            loops = _loops(func) if refreshes else {}
            for node in refreshes:
                arg = node.args[0]
                walked = loops.get(arg.id, [arg]) if isinstance(arg, ast.Name) else [arg]
                for expr in walked:
                    note(module, expr, "writers", func.name)
    return topics


def check(module: Module) -> list[Finding]:
    """The topics declared here that one side of the app never touches."""
    uses = derived(f"{RULE}.uses", lambda: topics_in(current(), symbols()))
    findings: list[Finding] = []
    for use in uses.values():
        if use.path != module.path or (use.readers and use.writers):
            continue
        name = use.name
        if use.readers:
            message = (
                f"`{name}` is read by {', '.join(sorted(use.readers))}, and nothing "
                f"writes it: the zones reading it never redraw."
            )
            hint = f"Add `@writes({name})` on the functions that change this data."
        elif use.writers:
            message = (
                f"`{name}` is written by {', '.join(sorted(use.writers))}, and nothing "
                f"reads it: no zone redraws."
            )
            hint = f"Add `@reads({name})` on the functions that read this data."
        else:
            message = f"`{name}` is declared, and nothing reads or writes it."
            hint = "Attach the functions that touch this data, or remove the topic."
        findings.append(
            Finding(rule=RULE, path=module.path, line=use.line, message=message, hint=hint)
        )
    return findings
