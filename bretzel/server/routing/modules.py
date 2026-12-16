"""The files of the app's widgets: ``AnyWidget`` modules and stylesheets,
and the libraries of its ``vendor/``.

``GET /_bretzel/module/<python module>:<class>/<file>`` serves a file of
the folder an :class:`~bretzel.components.meta.anywidget.AnyWidget`
subclass names with ``_esm`` — the module, its stylesheet, and the files
the module imports relatively (``import { draw } from "./draw.js"``
resolves under the same prefix).

What it serves, and what it never does:

- the class is looked up among the modules **already imported** — a URL
  never imports code;
- it must be a component that names its folder (:data:`MODULE_DIR_ATTR`,
  set when an ``AnyWidget`` subclass is defined): any other class has no
  folder to serve, and the answer is a 404;
- the file is resolved inside the class's folder, ``..`` or not, and must
  be a ``.js``, ``.mjs`` or ``.css`` file — a route that joins a path from
  the URL serves the whole disk to whoever writes ``../``;
- ``no-cache``: the address carries the file's date (``?v=``), and a module
  edited in development is fetched again.

The route is **closed** (it is not in ``PUBLIC_ASSET_ROUTES``): a widget
is app code, and a guard that keeps the app's pages keeps its modules.

``GET /_bretzel/lib/<name>@<version>/<path>`` serves a file of the app's
``vendor/`` (:mod:`bretzel.render.libraries`): only one its manifest
lists, so no path from the URL reaches the disk. The version is in the
address and the bytes are checked against their fingerprint at startup,
so the answer is ``immutable``. Closed too: the libraries serve the
widgets, which the guard keeps.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import HTTPException
from starlette.responses import FileResponse

from bretzel.components.base import Component
from bretzel.runtime.protocol import (
    MODULE_DIR_ATTR,
    MODULE_SUFFIXES,
    ROUTE_LIBRARY,
    ROUTE_MODULE,
)
from bretzel.server.routing.static import IMMUTABLE_CACHE

if TYPE_CHECKING:
    from fastapi import FastAPI

    from bretzel.server.app import Bretzel

_MEDIA = {".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css"}
#: What a library ships beside its module: images, fonts, data. Anything
#: else is served as bytes (``nosniff`` keeps it inert).
_LIBRARY_MEDIA = {**_MEDIA, ".json": "application/json", ".png": "image/png",
                  ".svg": "image/svg+xml", ".gif": "image/gif", ".jpg": "image/jpeg",
                  ".webp": "image/webp", ".woff2": "font/woff2", ".woff": "font/woff",
                  ".ttf": "font/ttf", ".wasm": "application/wasm"}


def module_folder(owner: str) -> Path | None:
    """The folder of the component class ``"<module>:<qualname>"`` names,
    if its module is already imported and the class names one."""
    module_name, _, qualname = owner.partition(":")
    found: object = sys.modules.get(module_name)
    for part in qualname.split(".") if qualname else ():
        found = getattr(found, part, None)
    if not (isinstance(found, type) and issubclass(found, Component)):
        return None
    folder = getattr(found, MODULE_DIR_ATTR, None)
    return folder if isinstance(folder, Path) else None


def module_file(owner: str, path: str) -> Path | None:
    """The file ``path`` of the class ``owner``, when the route may serve it."""
    folder = module_folder(owner)
    if folder is None:
        return None
    file = (folder / path).resolve()
    if not file.is_relative_to(folder) or file.suffix not in MODULE_SUFFIXES:
        return None
    return file if file.is_file() else None


def register_module_route(fastapi: FastAPI) -> None:
    """Mount the widget files route."""

    @fastapi.get(f"{ROUTE_MODULE}/{{owner}}/{{path:path}}", include_in_schema=False)
    async def _serve_module(owner: str, path: str) -> FileResponse:
        file = module_file(owner, path)
        if file is None:
            raise HTTPException(status_code=404)
        return FileResponse(file, media_type=_MEDIA[file.suffix],
                            headers={"Cache-Control": "no-cache"})


def register_library_route(fastapi: FastAPI, app: Bretzel) -> None:
    """Mount the ``vendor/`` route, after reading the folder: one that
    does not match its manifest stops the app here."""
    vendor = app.libraries

    @fastapi.get(f"{ROUTE_LIBRARY}/{{spec:path}}", include_in_schema=False)
    async def _serve_library(spec: str) -> FileResponse:
        file = vendor.file(spec) if vendor is not None else None
        if file is None or not file.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(file, media_type=_LIBRARY_MEDIA.get(file.suffix,
                                                                "application/octet-stream"),
                            headers={"Cache-Control": IMMUTABLE_CACHE})
