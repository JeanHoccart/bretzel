"""Rule: a feature importing from a folder beside its own.

What the rule keeps true
------------------------

``features/`` may be a tree: a folder per domain, folders inside it. The
tree says something only if sharing goes DOWN it. A file sitting in a
folder is common to everything under that folder; it is not common to
the folder next door::

    features/
        blocks.py              # common to the whole app
        offers/
            common.py          # common to offers/ and offers/kept/
            fil.py
            kept/
                applications.py    # may import offers/common.py, blocks.py
        assistant/
            page.py            # may NOT import offers/common.py

The day ``assistant/page.py`` takes ``offers/common.py``, ``common.py``
is no longer common to ``offers/``: it is common to the app, and sits in
a folder that says otherwise. Nothing breaks — Python imports it — and
the next reader trusts the folder.

What is allowed
---------------

An import whose target lies in the importer's own folder, in one above
it, or in one below it. The last one is the parent composing its
children (a page of ``offers/`` opening ``offers/kept/``); only the
COUSIN — neither above nor below — is refused.

What the rule reads
-------------------

The ``features`` folder nearest above the module is the tree's root. An
absolute import counts when its dotted path goes through ``features``
and what stands before it matches that root's place (``shop.features.…``
for ``shop/features/``; ``features.…`` for an app that puts its own
folder on the path). Relative imports are resolved
from the module's package. A name is placed by what exists on disk: a
folder, a ``.py`` file, or else an attribute of the module it is taken
from. A target that resolves to nothing is left alone.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding

RULE = "sideways-import"

Parts = tuple[str, ...]


def _root(path: Path) -> Path | None:
    """The ``features`` folder nearest above ``path``."""
    return next((p for p in path.parents if p.name == "features"), None)


def _folder(root: Path, parts: Parts) -> Parts | None:
    """The folder ``parts`` lives in: itself for a package, its parent for
    a module, ``None`` for nothing on disk."""
    target = root.joinpath(*parts)
    if target.is_dir():
        return parts
    if target.with_suffix(".py").is_file():
        return parts[:-1]
    return None


def _absolute(root: Path, dotted: str) -> Parts | None:
    """``dotted`` relative to ``root``, when it goes through this tree."""
    parts = tuple(dotted.split("."))
    if "features" not in parts:
        return None
    at = len(parts) - 1 - parts[::-1].index("features")
    before = parts[:at]
    if before and root.parent.parts[-len(before):] != before:
        return None
    return parts[at + 1:]


def _within(inner: Parts, outer: Parts) -> bool:
    return inner[:len(outer)] == outer


def _targets(node: ast.Import | ast.ImportFrom, root: Path, here: Parts) -> list[Parts]:
    """The folders the import ``node`` reaches into, inside ``root``. An
    import from the module's own folder or below is allowed whatever it
    names, so it is answered without reading the disk."""
    if isinstance(node, ast.Import):
        found = [_absolute(root, alias.name) for alias in node.names]
        return [f for p in found if p is not None and (f := _folder(root, p)) is not None]
    if node.level:
        up = node.level - 1
        if up > len(here):
            return []
        base = (*here[:len(here) - up], *(node.module.split(".") if node.module else ()))
    else:
        base = _absolute(root, node.module or "")
        if base is None:
            return []
    if _within(base, here):
        return []
    fallback = _folder(root, base)
    folders = (_folder(root, (*base, alias.name)) or fallback for alias in node.names)
    return [f for f in folders if f is not None]


def _shown(parts: Parts) -> str:
    return "/".join(("features", *parts))


def check(module: Module) -> list[Finding]:
    root = _root(module.resolved)
    if root is None:
        return []
    here = module.resolved.parent.relative_to(root).parts
    out: list[Finding] = []
    for node in module.nodes:
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for there in _targets(node, root, here):
            if _within(here, there) or _within(there, here):
                continue
            above = _shown(tuple(os.path.commonprefix([here, there])))
            out.append(
                Finding(
                    rule=RULE,
                    path=module.path,
                    line=node.lineno,
                    message=(
                        f"`{_shown(here)}/` takes from `{_shown(there)}/`, a folder beside "
                        "its own: what a folder holds is common to what is "
                        "under it, not to its neighbours."
                    ),
                    hint=(
                        f"Move what both use up to `{above}/`, the first "
                        "folder above both — app-structure.md § 4."
                    ),
                )
            )
            break
    return out
