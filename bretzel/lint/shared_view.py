"""Note: what ONE person looks at, kept in an ``AppState``.

The silence it closes
---------------------

An ``AppState`` is one record for the whole app. Right for what the app
does for everybody (a job running, a board's revision), wrong for where
somebody stands in a screen::

    class ChatView(AppState):
        current: int = field(default=0)     # the conversation on screen

Tested alone, nothing shows. With two people, opening a conversation
changes the one the other is reading, live: the write reaches every tab
by design. The excuse that writes it is always "this app has one user",
and an app gains users without anyone rereading its states.

What is noted
-------------

A field of an ``AppState`` whose NAME says a position or a choice on
screen: ``current``, ``selected``, ``selected_id``, ``active_tab``,
``open``, ``is_open``, ``editing``, ``search``… One note per class, on
the first such field, naming them all.

Spared: a total (``merge="add"``) and the tests (a test pins its
conditions). Names that go both ways are left out rather than guessed at:
``page`` and ``zoom`` (a lesson projected to a whole class is shared on
purpose), ``running``, ``status``, ``active_users``, ``open_count``.

A note, not a finding: it reads names, and a name does not say who the
value belongs to. A till that is ``open`` for everyone, a slide
``current`` for the whole room are right where they are.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence

from bretzel.lint.corpus import Module
from bretzel.lint.mode import is_test_module
from bretzel.lint.report import Finding
from bretzel.lint.rules.shared_counter import _declares_add
from bretzel.lint.symbols import symbols

NOTE = "personal-view-in-app-state"

#: The names that say where somebody stands, or what they picked.
_PERSONAL = frozenset({
    "current", "current_id", "selected", "selection",
    "active_tab", "current_tab", "tab",
    "open", "opened", "is_open", "expanded", "collapsed",
    "editing", "dragging", "search", "query",
})


def _is_personal(name: str) -> bool:
    return name in _PERSONAL or name.startswith("selected_")


def _noted(module: Module, node: ast.ClassDef) -> Finding | None:
    picked = [
        stmt for stmt in node.body
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
        and _is_personal(stmt.target.id) and not _declares_add(stmt.value)
    ]
    if not picked:
        return None
    names = ", ".join(f"`{stmt.target.id}`" for stmt in picked
                      if isinstance(stmt.target, ast.Name))
    return Finding(
        rule=NOTE,
        path=module.path,
        line=picked[0].lineno,
        message=(f"`{node.name}` is an `AppState`, one record for EVERYONE, and {names} "
                 "reads like what one person looks at or picked: whoever changes it "
                 "changes it on everybody's screen."),
        hint=("Whose is it? One tab's: `PageState`; one browser's: `SessionState`; one "
              "signed-in account's, on all its devices: `UserState` (it needs a login). "
              "\"The app has one user\" is no reason: it gains others. If the value is "
              "really the same for all (a slide projected to a room), leave it."),
    )


def notes(found: Sequence[Module]) -> list[Finding]:
    """One note per ``AppState`` that holds somebody's view. Called inside
    the pass, where the corpus's symbols are already resolved."""
    out: list[Finding] = []
    for module in found:
        if is_test_module(module.path):
            continue
        states = symbols().states(module)
        for name, node in symbols().names(module).classes.items():
            if (state := states.get(name)) is not None and state.scope == "app":
                noted = _noted(module, node)
                if noted is not None:
                    out.append(noted)
    return out
