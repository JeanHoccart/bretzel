"""An app with a ``vendor/``: its import map, its route, its refusals.

The app is written in ``tmp_path`` — a page, a widget module that imports
``plot`` by name, and a ``vendor/`` filled by ``vendor add`` from an
archive built in memory (no network). Then, through the real ASGI app:

- every page carries the import map, and the CSP allows it by its hash;
- the widget links the library's stylesheet before its own;
- ``/_bretzel/lib/`` serves what the manifest lists, and nothing else;
- a ``vendor/`` that differs from its manifest stops the app at start;
- a widget whose library is not in ``vendor/`` says the command to run.
"""

from __future__ import annotations

import html as html_lib
import importlib
import re
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel
from bretzel.cli.commands.vendor import add
from bretzel.components.base.attrs import ComponentUsageError
from bretzel.render.libraries import VendorError
from bretzel.server.security import script_hash
from tests._fake_registry import ARCHIVE, URL, Registry, known

SECRET = "libraries-integration-secret-32b!"

PAGE = '''
from bretzel import AnyWidget, page, ui


class Chart(AnyWidget):
    _esm = "chart.js"
    _css = "chart.css"
    title: str = ""


@page("/")
def home() -> None:
    Chart(title="t")
    ui.text("ok")
'''


def write_app(folder: Path, name: str, *, vendored: bool = True) -> str:
    """The app's package in ``folder``; its module name."""
    package = folder / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "main.py").write_text(PAGE)
    (package / "chart.js").write_text(
        'import { plot } from "plot";\nexport default { render({ el }) { el.textContent = plot; } };\n')
    (package / "chart.css").write_text(".chart { color: blue }\n")
    if vendored:
        add(package / "vendor", "plot", fetch=Registry({URL: ARCHIVE}), catalogue=known())
    return f"{name}.main"


@pytest.fixture
def app_module(tmp_path: Path, request):
    names: list[str] = []

    def load(**kwargs) -> str:
        name = f"vendored_app_{request.node.name[-20:]}_{len(names)}".replace("[", "_")
        module = write_app(tmp_path, name, **kwargs)
        importlib.import_module(module)
        names.append(name)
        return module

    sys.path.insert(0, str(tmp_path))
    yield load
    sys.path.remove(str(tmp_path))
    for name in names:
        for key in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
            del sys.modules[key]


def make(module: str) -> Bretzel:
    app = Bretzel(secret_key=SECRET, title="t", mode="dev", csp=True)
    app.include(module)
    return app


def test_the_page_maps_the_library_and_the_policy_allows_the_map(app_module) -> None:
    with TestClient(make(app_module())) as client:
        response = client.get("/")
        body = response.text
        found = re.search(r'<script type="importmap">(.*?)</script>', body, re.S)
        assert found, "the page carries no import map"
        assert '"plot":"/_bretzel/lib/plot@1.2.3/dist/plot.mjs"' in found.group(1)
        assert script_hash(found.group(1)) in response.headers["content-security-policy"]

        sheets = html_lib.unescape(re.search(r'data-bz-css="([^"]+)"', body).group(1)).split()
        assert sheets[0] == "/_bretzel/lib/plot@1.2.3/dist/plot.css"
        assert "chart.css" in sheets[1], "the widget's own sheet comes after its library's"


def test_the_route_serves_what_the_manifest_lists_and_nothing_else(app_module) -> None:
    with TestClient(make(app_module())) as client:
        module = client.get("/_bretzel/lib/plot@1.2.3/dist/plot.mjs")
        assert module.status_code == 200
        assert module.headers["content-type"].startswith("text/javascript")
        assert "immutable" in module.headers["cache-control"]
        assert client.get("/_bretzel/lib/plot@1.2.3/dist/plot.css").headers[
            "content-type"].startswith("text/css")
        for refused in ("plot@1.2.3/package.json", "plot@1.2.3/dist/unused.js",
                        "plot@9.9.9/dist/plot.mjs", "plot@1.2.3/..%2F..%2Fmain.py",
                        "other@1.0.0/x.js"):
            assert client.get(f"/_bretzel/lib/{refused}").status_code == 404, refused


def test_a_vendor_folder_that_differs_from_its_manifest_stops_the_app(
        app_module, tmp_path: Path) -> None:
    module = app_module()
    changed = tmp_path / module.split(".")[0] / "vendor" / "plot@1.2.3" / "dist" / "axis.mjs"
    changed.write_text("export const axis = 'patched';\n")
    with pytest.raises(VendorError, match=r"axis\.mjs: changed"), TestClient(make(module)):
        pass


def test_a_widget_whose_library_is_not_vendored_says_the_command(app_module) -> None:
    with (TestClient(make(app_module(vendored=False))) as client,
          pytest.raises(ComponentUsageError, match=r"py -m bretzel vendor add .*plot")):
        client.get("/")
