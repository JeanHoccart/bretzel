"""Rule: an ``AnyWidget`` whose module cannot do what the Python says.

An ``AnyWidget`` subclass names an ES module (``_esm = "sheet.js"``),
and the page loads it in the browser: what goes wrong there shows as a
blank box and a line in the console nobody opens. The construction
already refuses a path that does not exist (at import); this rule reads
the module itself, beside the Python file, and says at the line:

- ``_esm`` missing, or naming a file that does not exist; the same for
  ``_css``;
- a module with no ``export default``, or one that defines neither
  ``render`` nor ``initialize``: it is loaded and draws nothing;
- an import of a library (``import * as L from "leaflet"``) — in the
  module or a file it imports relatively — that the app's ``vendor/``
  does not have: the message gives the ``vendor add <name>`` command that
  brings it;
- a ``vendor/`` whose files do not match its manifest (a file edited,
  missing or added by hand): the app would refuse to start;
- ``on_message=`` on a widget whose module never calls ``model.send``:
  the handler is never called;
- a keyword that is no trait (``Sheet(tool=…)`` on a class that does not
  declare ``tool``): the construction refuses it.

The module is read, not run (:func:`~bretzel.components.meta.anywidget.read_module`):
what is plainly written, and nothing computed.
"""

from __future__ import annotations

import ast
from pathlib import Path

from bretzel.components.base.metaclass import RESERVED_KWARGS
from bretzel.components.meta.anywidget.module import ModuleFacts, libraries_of, read_module
from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.render.libraries import install_command, missing_libraries, vendor_near

RULE = "anywidget-module"

_HINT = (
    "An AFM module beside the Python file: `export default { render({ model, "
    "el, signal }) { … } }` (`bretzel describe AnyWidget`)."
)


def _is_widget(cls: ast.ClassDef, widgets: dict[str, ast.ClassDef]) -> bool:
    for base in cls.bases:
        name = base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", None)
        if name == "AnyWidget" or name in widgets:
            return True
    return False


def _literal(cls: ast.ClassDef, attr: str) -> tuple[str | None, int]:
    for stmt in cls.body:
        targets = (stmt.targets if isinstance(stmt, ast.Assign)
                   else [stmt.target] if isinstance(stmt, ast.AnnAssign) and stmt.value else [])
        for target in targets:
            if isinstance(target, ast.Name) and target.id == attr:
                value = stmt.value  # type: ignore[union-attr]
                text = value.value if isinstance(value, ast.Constant) else None
                return (text if isinstance(text, str) else None), stmt.lineno
    return None, cls.lineno


def _traits(cls: ast.ClassDef, widgets: dict[str, ast.ClassDef]) -> set[str]:
    names: set[str] = set()
    for base in cls.bases:
        if isinstance(base, ast.Name) and base.id in widgets:
            names |= _traits(widgets[base.id], widgets)
    for stmt in cls.body:
        if (isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
                and not stmt.target.id.startswith("_")
                and "ClassVar" not in ast.unparse(stmt.annotation)):
            names.add(stmt.target.id)
    return names


def _read(path: Path) -> ModuleFacts | None:
    try:
        return read_module(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None


_VENDOR_HINT = (
    "A library comes from the app's vendor/ folder, downloaded once and "
    "committed: `py -m bretzel vendor add <name>` in the app's folder."
)


def check(module: Module) -> list[Finding]:
    widgets: dict[str, ast.ClassDef] = {}
    for node in module.tree.body:
        if isinstance(node, ast.ClassDef) and _is_widget(node, widgets):
            widgets[node.name] = node
    if not widgets:
        return []
    folder = module.path.parent
    findings: list[Finding] = []
    facts: dict[str, ModuleFacts | None] = {}
    def report(line: int, message: str, hint: str = _HINT) -> None:
        findings.append(Finding(rule=RULE, path=module.path, line=line,
                                message=message, hint=hint))

    for name, cls in widgets.items():
        esm, line = _literal(cls, "_esm")
        inherited = any(isinstance(b, ast.Name) and b.id in widgets for b in cls.bases)
        if esm is None:
            facts[name] = next((facts[b.id] for b in cls.bases
                                if isinstance(b, ast.Name) and b.id in facts), None)
            if not inherited:
                report(cls.lineno, f"{name} names no module: `_esm = \"{name.lower()}.js\"`.")
            continue
        path = folder / esm
        found = _read(path) if path.is_file() else None
        facts[name] = found
        if not path.is_file():
            report(line, f"{name}._esm = {esm!r}: no such file beside {module.path.name}.")
            continue
        if found is None:
            continue
        if not found.exports_default or not found.hooks:
            report(line, f"{name}._esm = {esm!r} "
                         + ("has no `export default`" if not found.exports_default
                            else "defines neither `render` nor `initialize`")
                         + ": the page loads it and it draws nothing.")
        libraries = libraries_of(path.resolve(), folder.resolve())
        if libraries:
            vendor, problems = vendor_near(folder)
            for spec in missing_libraries(vendor, libraries):
                report(line, f"{name}._esm imports {spec!r}, a library the app's "
                             f"vendor/ does not have: `{install_command(spec)}`.",
                       _VENDOR_HINT)
            if problems:
                more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
                report(line, f"{name}._esm imports libraries from a vendor/ that does not "
                             f"match its manifest: {problems[0]}{more}. The app would "
                             f"refuse to start.",
                       "`py -m bretzel vendor verify` lists the differences; `vendor add "
                       "<name>` restores a library.")
        css, css_line = _literal(cls, "_css")
        if css and not (folder / css).is_file():
            report(css_line, f"{name}._css = {css!r}: no such file beside {module.path.name}.")

    for node in module.nodes:
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in widgets):
            continue
        name = node.func.id
        traits = _traits(widgets[name], widgets)
        for keyword in node.keywords:
            if keyword.arg is None:
                continue
            if keyword.arg == "on_message":
                found = facts.get(name)
                if found is not None and not found.sends_messages:
                    report(keyword.value.lineno,
                           f"{name}(on_message=…): its module never calls "
                           f"`model.send(…)`, so the handler is never called.")
            elif keyword.arg not in traits and keyword.arg not in RESERVED_KWARGS:
                report(keyword.value.lineno,
                       f"{name}({keyword.arg}=…): {name} declares no trait "
                       f"{keyword.arg!r} — its traits: {', '.join(sorted(traits)) or '(none)'}.",
                       f"A trait is an annotation on the class: `{keyword.arg}: int = 0`.")
    return findings
