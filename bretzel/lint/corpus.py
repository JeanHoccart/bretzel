"""Discovering an app's files, and their AST — **with no floor**.

That is what makes the tool portable, and it deserves writing down: the
124 gates in ``tests/consistency/`` fuse *the rule* with *THIS
repository's corpus and its non-vacuity floor* (``EXAMPLES_FLOOR`` and
friends). A gate is right to do so — it protects a known corpus. A tool
aimed at **any app** cannot: it knows nothing of the expected size.

Hence the split: here we discover and parse, never judging the
population. The floors stay on the gates' side, which become
**consumers** of this module on their own corpus.
"""

from __future__ import annotations

import ast
import os
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bretzel.introspect import ComponentInfo, HelperInfo

#: Folders we never descend into — neither app code, nor readable. Also
#: skipped: a folder whose name starts with a dot (``.git``, ``.claude``,
#: a tool's cache) and a virtual environment whatever its name, known by
#: its ``pyvenv.cfg`` (PEP 405). ``bretzel/theme/build.py`` copies these
#: rules, plus a root-level ``archive``, for the Tailwind scan.
_SKIP_DIRS = frozenset(
    {"__pycache__", "venv", "site-packages", "node_modules", "build", "dist"}
)


@dataclass(frozen=True)
class Module:
    """A source file and its tree, parsed once."""

    path: Path
    tree: ast.Module
    source: str

    @cached_property
    def resolved(self) -> Path:
        """The file's absolute path, resolved once."""
        return self.path.resolve()

    @cached_property
    def key(self) -> str:
        """:attr:`resolved` as text, what the pass keys its modules by: a
        table looked up tens of thousands of times hashes it for far less
        than a ``Path``."""
        return str(self.resolved)

    @cached_property
    def folders(self) -> tuple[str, ...]:
        """The module's folder and every one above it, as text ending with
        a separator: what an imported module's path is appended to."""
        return tuple(os.path.join(folder, "") for folder in self.resolved.parents)

    @cached_property
    def nodes(self) -> tuple[ast.AST, ...]:
        """Every node of the tree, in ``ast.walk`` order — walked once and
        shared by the rules, which iterate this rather than ``tree``."""
        return tuple(ast.walk(self.tree))


def made_strings(nodes: Iterable[ast.AST]) -> Iterator[ast.Constant]:
    """The strings the program MAKES, its prose left out — from a tree's
    nodes in ``ast.walk`` order (``Module.nodes``).

    What looks for vocabulary in Python (a class, a directive, a fragment
    of JavaScript) reads what the code produces, not what it tells.
    Comments are not in the AST; docstrings are, as plain constants, and a
    naive reading takes a note about a removal for a live occurrence. The
    filter is wider and simpler than "skip the docstrings": a BARE string
    statement is thrown away by the interpreter, so it reaches no page.

    The gates of ``tests/consistency/`` read it too
    (``_discovery.code_string_literals``).
    """
    bare: set[int] = set()  # a statement comes before its value
    for node in nodes:
        if isinstance(node, ast.Expr):
            bare.add(id(node.value))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in bare):
            yield node


def discover(paths: Sequence[Path | str]) -> list[Path]:
    """The ``.py`` files under ``paths`` (files or folders).

    The skipped folders are pruned BELOW a given folder, never the folder
    itself: ``bretzel check .claude/tool`` or a project checked out under
    ``~/build/`` is read as asked.
    """
    found: list[Path] = []
    for entry in map(Path, paths):
        if entry.is_file():
            if entry.suffix == ".py":
                found.append(entry)
            continue
        below: list[Path] = []
        for root, dirs, files in entry.walk():
            dirs[:] = [
                d
                for d in dirs
                if d not in _SKIP_DIRS
                and not d.startswith(".")
                and not (root / d / "pyvenv.cfg").is_file()
            ]
            below.extend(root / f for f in files if f.endswith(".py"))
        found.extend(sorted(below))
    return found


def parse(path: Path) -> Module | None:
    """Parse a file, or return ``None`` when there is nothing to judge: it
    is unreadable, or its ``ui`` is another library's.

    Read as ``utf-8-sig``: a BOM had taken a file out of seven of this
    repository's gates for months, and the failure was silent. A file that
    does not parse is not a lint finding — it is a syntax error the
    interpreter will report far better than we can.
    """
    try:
        source = path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
    except (OSError, SyntaxError, ValueError):
        return None
    if _ui_of_another_library(tree, path):
        return None
    return Module(path=path, tree=_ui_as_ui(tree, source), source=source)


def _ui_of_another_library(tree: ast.Module, path: Path) -> bool:
    """Whether the module's ``ui`` is not Bretzel's (``from nicegui import
    ui``): its calls are that library's, and no rule has a word on them.

    Only when the module imports nothing from Bretzel, and the ``ui`` comes
    from no file of the project: an app may hand Bretzel's ``ui`` on
    through a module of its own (``from core.kit import ui``).
    """
    giver = ""
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            origin = "" if node.level else node.module or ""
            bound = {alias.asname or alias.name: origin for alias in node.names}
        elif isinstance(node, ast.Import):
            bound = {alias.asname or alias.name: alias.name for alias in node.names}
        else:
            continue
        roots = {name: origin.partition(".")[0] for name, origin in bound.items()}
        if "bretzel" in roots.values():
            return False
        giver = roots.get("ui", giver)
    return bool(giver) and not any(
        (folder / giver).is_dir() or (folder / f"{giver}.py").is_file()
        for folder in path.resolve().parents
    )


#: Where ``ui`` is imported from.
_UI_HOMES = frozenset({"bretzel", "bretzel.components"})


def _ui_as_ui(tree: ast.Module, source: str) -> ast.Module:
    """The tree with every spelling of the ``ui`` namespace written ``ui``.

    The rules read a component call as ``ui.<name>(…)``. An app may write
    ``from bretzel import ui as u`` then ``u.html(…)``, or ``import
    bretzel`` then ``bretzel.ui.html(…)``: it is the same call, and every
    rule must judge it — the XSS rule included. Rewriting the spelling
    once, here, is what lets each rule keep reading ``ui``; positions are
    kept, so a finding points at what was written. A module that names
    ``ui`` plainly — nearly all — is not walked.
    """
    if "ui as" not in source and "import bretzel" not in source:
        return tree
    aliases: set[str] = set()
    packages: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in _UI_HOMES and not node.level:
            aliases.update(a.asname for a in node.names if a.name == "ui" and a.asname)
        elif isinstance(node, ast.Import):
            packages.update(a.asname or a.name for a in node.names if a.name == "bretzel")
    aliases.discard("ui")
    if aliases or packages:
        _UiSpelling(aliases, packages).visit(tree)
    return tree


class _UiSpelling(ast.NodeTransformer):
    def __init__(self, aliases: set[str], packages: set[str]) -> None:
        self.aliases = aliases
        self.packages = packages

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if node.id in self.aliases and isinstance(node.ctx, ast.Load):
            return ast.copy_location(ast.Name(id="ui", ctx=ast.Load()), node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        value = node.value
        if (node.attr == "ui" and isinstance(value, ast.Name)
                and value.id in self.packages and isinstance(node.ctx, ast.Load)):
            return ast.copy_location(ast.Name(id="ui", ctx=ast.Load()), node)
        self.generic_visit(node)
        return node


def modules(paths: Sequence[Path | str]) -> list[Module]:
    """Everything readable under ``paths``, parsed."""
    return [m for m in (parse(p) for p in discover(paths)) if m is not None]


def app_root(path: Path) -> Path | None:
    """The app ``path`` belongs to: the nearest folder, from ``path`` up,
    that holds a ``main.py`` — ``None`` when there is none below the
    project (a ``pyproject.toml`` is a boundary not climbed past).

    A hook checks the file just written; the rules that read the corpus
    (a topic's readers, a theme's variants, the components an app uses)
    must still see the app it belongs to, or they judge an absence.
    """
    here = path.resolve()
    for folder in (here, *here.parents) if here.is_dir() else here.parents:
        if (folder / "main.py").is_file():
            return folder
        if (folder / "pyproject.toml").is_file():
            return None
    return None


def with_their_apps(
    paths: list[Path] | tuple[Path, ...], targets: Sequence[Module]
) -> list[Module]:
    """``targets``, plus every other module of their apps.

    The targets' own objects are kept (a rule may recognise its module in
    the corpus by identity); the rest of each app is read once.
    """
    found = {m.resolved: m for m in targets}
    roots = {root for p in paths if (root := app_root(p)) is not None}
    for path in discover(sorted(roots)):
        # The roots are resolved: only a link inside one needs the second look.
        if path in found or path.resolve() in found:
            continue
        if (module := parse(path)) is not None:
            found[module.resolved] = module
    return list(found.values())


# ───────────────────────────────────────────────────────────────────────────
# The pass's corpus — for the rare rules that cannot judge on their own
# ───────────────────────────────────────────────────────────────────────────
#
# A rule reports on ONE module, and that is what keeps it pure and
# testable. One single question escapes that frame:
# ``ui.button(variant="brand")`` is correct **if** a
# ``Theme(components={"button": {"variants": {"brand": …}}})`` exists —
# and that theme nearly always lives in ANOTHER file. Without the corpus,
# the rule would condemn the documented escape hatch for deviating from
# the shipped theme, that is to say precisely the form we recommend.
#
# ``contextvars`` and not a module variable: the framework
# forbids mutable global state and explicitly allows registries scoped to
# a call. Unbound = an empty tuple, so a rule called outside ``run`` (a
# unit test) degrades cleanly instead of breaking.

_CORPUS: ContextVar[tuple[Module, ...]] = ContextVar("bretzel_lint_corpus", default=())


# What is fixed for a pass — derived ONCE, not once per module
# ───────────────────────────────────────────────────────────────────────────
#
# A rule reports on one module, but those reading ``current()`` compute
# the same thing for each of them. Without memoisation, ``run`` becomes
# quadratic: ``value-outside-table`` would re-walk the AST of every file
# of the corpus for each of those files.
#
# The memo lives in the BINDING, not in a global cache: its lifetime is
# exactly the pass's, so two ``run`` over two corpora cannot contaminate
# each other. Outside ``run`` (a rule
# called on its own in a unit test), there is no binding: we build without
# memoising rather than write into a default shared by every caller.
_DERIVED: ContextVar[dict[str, Any] | None] = ContextVar(
    "bretzel_lint_corpus_derived", default=None
)


@contextmanager
def bound(found: Sequence[Module]) -> Iterator[None]:
    """Expose ``found`` as the current pass's corpus."""
    token = _CORPUS.set(tuple(found))
    memo_token = _DERIVED.set({})
    try:
        yield
    finally:
        _DERIVED.reset(memo_token)
        _CORPUS.reset(token)


def current() -> tuple[Module, ...]:
    """The pass's corpus, or an empty tuple outside ``run``."""
    return _CORPUS.get()


def derived[T](key: str, build: Callable[[], T]) -> T:
    """The pass's ``key`` derivation, built once.

    ``build`` takes no argument: it must derive from what is fixed for the
    pass — the corpus exposed by :func:`current`, or the installed
    framework — otherwise two callers under the same key would read each
    other's result. Outside ``run``, nothing is memoised — ``build`` is
    called every time, which keeps a rule correct when it is exercised on
    its own.
    """
    memo = _DERIVED.get()
    if memo is None:
        return build()
    if key not in memo:
        memo[key] = build()
    return memo[key]


def catalogue() -> dict[str, ComponentInfo | HelperInfo]:
    """``ui.<name>`` → its introspected card, read once per pass — the
    rules consult it for every module or every ``ui.*`` call."""
    from bretzel.introspect import describe_components

    return derived(
        "introspect.catalogue",
        lambda: {info.ui_name: info for info in describe_components()},
    )
