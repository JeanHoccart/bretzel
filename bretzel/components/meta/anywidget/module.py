"""What an AFM module says of itself, read from its source.

Four readers share it: :class:`~bretzel.components.meta.anywidget.AnyWidget`
(its assets, the libraries it imports), ``bretzel check`` (the
``anywidget-module`` rule), ``bretzel describe module:Class`` (what the
module listens to) and ``bretzel vendor add <name>`` (whether a library imports
another). The source
is read, never run: a regular expression over JavaScript is a reading, not
a parse — good enough to name what is plainly written
(``model.on("change:tool", …)``), silent on what is computed.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

#: ``// …`` and ``/* … */`` — dropped before reading, so a commented-out
#: hook or import says nothing.
_COMMENT: Final = re.compile(r"/\*.*?\*/|(?<![:\\\w])//[^\n]*", re.DOTALL)
#: A hook of the AFM interface, written as a method, a property or a
#: function: ``render({ model, el })``, ``render: (…) =>``,
#: ``function initialize(…)``.
_HOOK: Final = re.compile(
    r"\b(?:async\s+)?(?:function\s+)?(render|initialize)\s*(?:\(|:)"
)
_EXPORT_DEFAULT: Final = re.compile(r"\bexport\s+default\b")
#: A static import (``import x from "m"``, ``import "m"``,
#: ``export … from "m"``) and a dynamic one (``import("m")``).
_IMPORT: Final = re.compile(
    r"""(?:^|[;\n])\s*(?:import|export)\b[^'"`;]*?\bfrom\s*(['"])([^'"]+)\1"""
    r"""|(?:^|[;\n])\s*import\s*(['"])([^'"]+)\3"""
    r"""|\bimport\s*\(\s*(['"])([^'"]+)\5\s*\)""",
)
_LISTEN: Final = re.compile(r"""\.on\s*\(\s*(['"])((?:change:[\w$]+)|msg:custom)\1""")
_SEND: Final = re.compile(r"\.send\s*\(")
_RELATIVE: Final = ("./", "../")


@dataclass(frozen=True)
class ModuleFacts:
    """What a module plainly writes."""

    #: It has an ``export default``.
    exports_default: bool
    #: The AFM hooks it defines: ``render``, ``initialize``.
    hooks: tuple[str, ...]
    #: The traits it listens to (``model.on("change:<trait>", …)``).
    listens_to: tuple[str, ...]
    #: It listens to ``msg:custom`` — the messages ``widget.send(...)`` sends.
    hears_messages: bool
    #: It calls ``model.send(...)`` — the messages ``on_message=`` receives.
    sends_messages: bool
    #: Every import specifier, in order.
    imports: tuple[str, ...]

    @property
    def bare_imports(self) -> tuple[str, ...]:
        """The imports that name a library (``"leaflet"``) rather than a
        file beside the module: the app's ``vendor/`` serves them."""
        return tuple(spec for spec in self.imports if not spec.startswith(_RELATIVE))

    @property
    def relative_imports(self) -> tuple[str, ...]:
        return tuple(spec for spec in self.imports if spec.startswith(_RELATIVE))


def read_module(source: str) -> ModuleFacts:
    """The facts of an AFM module's ``source``."""
    code = _COMMENT.sub("", source)
    listened = [m.group(2) for m in _LISTEN.finditer(code)]
    imports = [next(g for g in m.groups()[1::2] if g) for m in _IMPORT.finditer(code)]
    return ModuleFacts(
        exports_default=bool(_EXPORT_DEFAULT.search(code)),
        hooks=tuple(dict.fromkeys(m.group(1) for m in _HOOK.finditer(code))),
        listens_to=tuple(dict.fromkeys(
            name.removeprefix("change:") for name in listened if name.startswith("change:"))),
        hears_messages="msg:custom" in listened,
        sends_messages=bool(_SEND.search(code)),
        imports=tuple(imports),
    )


def imports_closure(entry: str, read: Callable[[str], str | None]) -> tuple[list[str], list[str]]:
    """``(files, libraries)``: ``entry`` and every file it imports
    relatively, transitively, then the library imports of all of them.

    Paths are POSIX, relative to one folder; ``read(path)`` gives a file's
    text, ``None`` when there is none. A relative import that leaves the
    folder is not followed: nothing would serve it."""
    files: list[str] = []
    libraries: dict[str, None] = {}
    pending = [posixpath.normpath(entry)]
    while pending:
        path = pending.pop(0)
        if path in files or path.startswith("../"):
            continue
        source = read(path)
        if source is None:
            continue
        files.append(path)
        if not path.endswith((".js", ".mjs")):
            continue
        facts = read_module(source)
        libraries.update(dict.fromkeys(facts.bare_imports))
        pending.extend(posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
                       for spec in facts.relative_imports)
    return files, list(libraries)


def libraries_of(module: Path, folder: Path) -> tuple[str, ...]:
    """The libraries the module file imports, its relative imports
    included (``./map.js`` importing ``"leaflet"``), followed within
    ``folder``."""

    def read(path: str) -> str | None:
        file = folder / path
        try:
            return file.read_text(encoding="utf-8") if file.is_file() else None
        except (OSError, UnicodeDecodeError):
            return None

    return tuple(imports_closure(module.relative_to(folder).as_posix(), read)[1])
