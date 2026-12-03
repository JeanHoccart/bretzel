"""A page whose path no navigation entry covers — the deep tier.

The failure it closes
---------------------

A ``ui.sidebar`` / ``ui.navbar`` entry lights itself for its path and
everything below it (``$bz._navActive``: ``/fil`` lights ``/fil`` and
``/fil/12``; ``/`` lights ``/`` only). A page mounted outside every entry's
path opens with NOTHING lit: Kairos put offers at ``/offre/<id>`` while the
Fil was at ``/``, and an offer page looked like it belonged to no section
— a fault no test saw, and the screen shows in a second.

The remedy is the URL, not a flag: the page moves under the entry it
belongs to, one URL per section when it belongs to several (``/fil/<id>``
and ``/candidatures/<id>``, two ``@page`` functions calling one body).

What it reads, and why it renders
---------------------------------

The entries are often built from a list (``for label, href in NAV``), and
the layout reads states and the app's data, so neither an AST nor an
isolated render says them. The app is STARTED in memory — its lifespan
and startup hooks run, as under ``bretzel probe``, without a browser nor
a port — and for each layout (and shell) the pages share, ONE page
without path parameters is rendered and the ``data-bz-nav`` hrefs of its
entries are read. Every
page of that layout is then judged against them, its path template
included (``/fil/{offer_id}`` is under ``/fil``).

⚠️ A layout none of whose pages renders without parameters or a sign-in
(a 401, a redirect) is not judged, and the report says which: a check
that skips in silence reads as a pass.
"""

from __future__ import annotations

import ast
import inspect
import re
import textwrap
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from bretzel.lint.report import Finding
from bretzel.runtime.protocol import DATA_NAV_HREF

RULE_NAV = "page-outside-its-navigation"

_HREF = re.compile(rf'{DATA_NAV_HREF}="([^"]*)"')


def covers(href: str, path: str) -> bool:
    """``$bz._navActive``'s test, on a path TEMPLATE: ``/`` only for itself,
    any other entry for its path and below."""
    href = href.split("?", 1)[0].split("#", 1)[0] or "/"
    if href == "/":
        return path == "/"
    href = href.rstrip("/")
    return path == href or path.startswith(href + "/")


def _pages(app: Any) -> list[tuple[Callable[..., Any], Any]]:
    return [(fn, meta) for fn in getattr(app, "routables", ())
            if (meta := getattr(fn, "_bz_page", None)) is not None
            and meta.path.startswith("/") and "GET" in meta.methods
            and (meta.layout or meta.shell) and not _only_redirects(fn)]


def _only_redirects(fn: Callable[..., Any]) -> bool:
    """A page whose body is a ``redirect(...)`` and nothing else (its
    docstring aside) never shows its layout: there is nothing to light
    (Kairos's old ``/offre/<id>``, sent on to ``/fil/<id>``)."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    except (OSError, TypeError, SyntaxError):
        return False
    node = tree.body[0] if tree.body else None
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    body = [s for s in node.body
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]

    def redirects(stmt: ast.stmt) -> bool:
        value = getattr(stmt, "value", None) if isinstance(stmt, (ast.Expr, ast.Return)) else None
        if isinstance(stmt, ast.Raise):
            value = stmt.exc
        if not isinstance(value, ast.Call):
            return False
        func = value.func
        return (func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")) == "redirect"

    return bool(body) and all(redirects(s) for s in body)


def _entries(client: Any, pages: Iterable[tuple[Callable[..., Any], Any]]) -> list[str] | None:
    """The nav hrefs the first renderable page of a layout shows; ``None``
    when no page of it renders without parameters."""
    for _fn, meta in pages:
        if "{" in meta.path:
            continue
        try:
            response = client.get(meta.path, follow_redirects=False)
        except Exception:
            continue
        if response.status_code == 200:
            return sorted(set(_HREF.findall(response.text)))
    return None


def _where(fn: Callable[..., Any], fallback: Path) -> tuple[Path, int]:
    try:
        return Path(inspect.getsourcefile(fn) or fallback), inspect.getsourcelines(fn)[1]
    except (OSError, TypeError):
        return fallback, 0


def uncovered_pages(app: Any, origin: Path) -> tuple[list[Finding], list[Finding]]:
    """The pages nothing lights, and a note per layout that could not be judged."""
    from starlette.testclient import TestClient

    groups: dict[tuple[Any, Any], list[tuple[Callable[..., Any], Any]]] = {}
    for fn, meta in _pages(app):
        groups.setdefault((meta.layout, meta.shell), []).append((fn, meta))
    findings: list[Finding] = []
    notes: list[Finding] = []
    if not groups:
        return findings, notes
    with TestClient(app, raise_server_exceptions=False) as client:
        for (layout, shell), pages in groups.items():
            hrefs = _entries(client, pages)
            if hrefs is None:
                name = getattr(layout or shell, "__name__", repr(layout or shell))
                notes.append(Finding(
                    rule=RULE_NAV, path=origin, line=0,
                    message=(f"layout `{name}`: no page of it renders without "
                             f"parameters nor a sign-in — its navigation was not "
                             f"checked."),
                    hint="Give it a page without path parameters, or check it in the browser.",
                ))
                continue
            findings.extend(
                _lost(fn, meta, hrefs, origin) for fn, meta in pages
                if hrefs and not any(covers(href, meta.path) for href in hrefs)
            )
    return findings, notes


def _lost(fn: Callable[..., Any], meta: Any, hrefs: list[str], origin: Path) -> Finding:
    path, line = _where(fn, origin)
    return Finding(
        rule=RULE_NAV, path=path, line=line,
        message=(
            f"`{meta.path}` renders under a navigation whose entries "
            f"({', '.join(hrefs)}) cover none of its path: the page "
            f"opens with nothing lit, and looks lost."
        ),
        hint=(
            "Move it under the entry it belongs to (`/fil/{id}` under "
            "`/fil`); if it belongs to several sections, give it one "
            "URL per section — two `@page` functions calling the same "
            "body. `/` lights only `/` itself."
        ),
    )
