"""What a name in one module stands for, across the pass's corpus.

An app puts its state in ``state.py`` and its handlers in ``logic.py``
(``app-structure.md``), declares its theme in ``core/theme.py`` and its
topics where it writes them. A rule that only knows the classes declared
in the module it judges goes blind on exactly that layout, and a rule
that knows names by their spelling merges two features' ``CHANGES``.

So the names are resolved the way Python resolves them: a definition in
the module, or a ``from x import y [as z]`` that leads to one in another
module of the corpus — relative or absolute, through a package's
re-export. ``import x`` then ``x.y`` is not followed: an attribute is
judged by its spelling, as before.

An absolute ``from a.b import c`` is looked for from the importing
file's folder upward — the nearest ``a/b.py`` (or ``a/b/__init__.py``)
wins, which is where the app's root on ``sys.path`` would find it.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from bretzel.lint.corpus import Module, current, derived


@lru_cache(maxsize=1)
def framework_states() -> dict[str, type]:
    """The public state classes, by the name an app imports them under —
    derived and not copied: a table of names drifts from the code."""
    import inspect

    import bretzel
    import bretzel.state as state_module
    from bretzel.state.base import State

    return {
        name: obj
        for module in (bretzel, state_module)
        for name in dir(module)
        if inspect.isclass(obj := getattr(module, name, None)) and issubclass(obj, State)
    }


@dataclass(frozen=True)
class StateClass:
    """An app's state class, resolved through its bases."""

    base: type
    """The framework class it derives from (``AppState``, ``ServerState``…)."""
    scope: str | None
    """``scope="app"`` written on the class or a parent, else the base's."""
    fields: dict[str, ast.expr | None]
    """Each annotated field of the app's chain, with its declaration's value."""
    names: frozenset[str]
    """Every name the app's chain defines (fields, methods, attributes)."""


@dataclass(frozen=True)
class _Names:
    """One module's names, read once: what it defines at its top level,
    what it imports, and its classes at any depth."""

    defined: frozenset[str]
    imported: dict[str, tuple[ast.ImportFrom, str]]
    classes: dict[str, ast.ClassDef]


def _read(module: Module) -> _Names:
    defined: set[str] = set()
    for stmt in module.tree.body:
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(stmt.name)
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            defined |= {t.id for t in targets if isinstance(t, ast.Name)}
    imported: dict[str, tuple[ast.ImportFrom, str]] = {}
    classes: dict[str, ast.ClassDef] = {}
    for node in module.nodes:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    imported[alias.asname or alias.name] = (node, alias.name)
        elif isinstance(node, ast.ClassDef):
            classes.setdefault(node.name, node)
    return _Names(frozenset(defined), imported, classes)


class Symbols:
    """The corpus's modules, and the definition behind each of their names."""

    def __init__(self, found: Sequence[Module]) -> None:
        self._by_path = {m.resolved: m for m in found}
        self._names: dict[Path, _Names] = {}
        self._states: dict[tuple[Path, str], StateClass | None] = {}
        self._visible: dict[Path, dict[str, StateClass]] = {}

    def names(self, module: Module) -> _Names:
        """``module``'s names, read once for the pass."""
        known = self._names.get(module.resolved)
        if known is None:
            known = self._names[module.resolved] = _read(module)
        return known

    def imported(self, module: Module, local: str) -> str:
        """The name imported behind ``local`` (``from x import A as local``)."""
        bound = self.names(module).imported.get(local)
        return local if bound is None else bound[1]

    def _module_of(self, importer: Module, node: ast.ImportFrom) -> Module | None:
        parts = node.module.split(".") if node.module else []
        here = importer.resolved.parent
        if node.level:
            for _ in range(node.level - 1):
                here = here.parent
            bases: Sequence[Path] = (here,)
        else:
            bases = (here, *here.parents)
        for base in bases:
            stem = base.joinpath(*parts)
            candidates = [stem / "__init__.py"]
            if parts:
                candidates.insert(0, stem.with_name(f"{stem.name}.py"))
            for candidate in candidates:
                if candidate in self._by_path:
                    return self._by_path[candidate]
        return None

    def origin(self, module: Module, name: str) -> tuple[Module, str] | None:
        """The module defining what ``name`` stands for in ``module``, and
        its name there — ``None`` when it comes from outside the corpus."""
        seen: set[tuple[Path, str]] = set()
        while (module.resolved, name) not in seen:
            seen.add((module.resolved, name))
            names = self.names(module)
            if name in names.defined:
                return module, name
            bound = names.imported.get(name)
            if bound is None:
                return None
            node, name = bound
            target = self._module_of(module, node)
            if target is None:
                return None
            module = target
        return None

    def states(self, module: Module) -> dict[str, StateClass]:
        """Every app state class ``module`` can name — declared there or
        imported from the corpus — by its local name. Read once per module
        for the pass: four rules ask."""
        known = self._visible.get(module.resolved)
        if known is not None:
            return known
        names = self.names(module)
        found: dict[str, StateClass] = {}
        for name in dict.fromkeys([*names.classes, *names.imported]):
            state = self._state_named(module, name, frozenset())
            if state is not None:
                found[name] = state
        self._visible[module.resolved] = found
        return found

    def _state_named(self, module: Module, name: str,
                     seen: frozenset[tuple[Path, str]]) -> StateClass | None:
        where = self.origin(module, name)
        if where is not None:
            module, name = where
        key = (module.resolved, name)
        if key in self._states:
            return self._states[key]
        node = self.names(module).classes.get(name)
        if node is None or key in seen:
            return None
        state = self._resolve(module, node, seen | {key})
        self._states[key] = state
        return state

    def _resolve(self, module: Module, node: ast.ClassDef,
                 seen: frozenset[tuple[Path, str]]) -> StateClass | None:
        parent: StateClass | None = None
        for base in node.bases:
            if isinstance(base, ast.Name):
                # ``from bretzel import AppState as Base``: the name imported.
                # A class of the corpus with a framework's name is the app's.
                parent = self._state_named(module, base.id, seen)
                if parent is None and self.origin(module, base.id) is None:
                    parent = _framework(self.imported(module, base.id))
            elif isinstance(base, ast.Attribute):
                parent = _framework(base.attr)
            if parent is not None:
                break
        if parent is None:
            return None
        fields = dict(parent.fields)
        names = set(parent.names)
        for stmt in node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(stmt.name)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                fields[stmt.target.id] = stmt.value
                names.add(stmt.target.id)
            elif isinstance(stmt, ast.Assign):
                names |= {t.id for t in stmt.targets if isinstance(t, ast.Name)}
        written = next((kw.value.value for kw in node.keywords
                        if kw.arg == "scope" and isinstance(kw.value, ast.Constant)
                        and isinstance(kw.value.value, str)), None)
        return StateClass(parent.base, written or parent.scope, fields, frozenset(names))


def _framework(name: str) -> StateClass | None:
    cls = framework_states().get(name)
    if cls is None:
        return None
    scope = getattr(cls, "__scope__", None)
    return StateClass(cls, scope if isinstance(scope, str) else None, {}, frozenset())


def symbols() -> Symbols:
    """The pass's index, built once (outside ``run``: an empty corpus, so
    only what a module declares itself resolves)."""
    return derived("symbols", lambda: Symbols(current()))
