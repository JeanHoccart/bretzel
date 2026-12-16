"""``bretzel.render.libraries``: the ``vendor/`` folder, read.

The command that writes it is ``tests/unit/cli/test_vendor_command.py``;
the app that serves it, ``tests/integration/server/test_an_app_serves_its_libraries.py``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bretzel.cli.commands.vendor import add
from bretzel.render.libraries import (
    MANIFEST,
    Library,
    Vendor,
    VendorError,
    find_vendor,
    install_command,
    package_name,
    read_vendor,
    write_manifest,
)
from tests._fake_registry import ARCHIVE, URL, Registry, known

DIGEST = "0" * 64


def library(name: str = "plot", **files: str) -> Library:
    return Library(name=name, version="1.0.0", source="s", sha256=DIGEST,
                   module="index.mjs", styles=("style.css",),
                   files={"index.mjs": DIGEST, "style.css": DIGEST, **files})


def test_a_name_is_the_package_a_specifier_imports() -> None:
    assert package_name("katex") == "katex"
    assert package_name("katex/dist/contrib/auto-render.mjs") == "katex"
    assert package_name("@scope/pkg/sub.js") == "@scope/pkg"


def test_a_subpath_resolves_only_to_a_listed_file() -> None:
    vendor = Vendor(root=Path("."), libraries={"plot": library(**{"extra/x.mjs": DIGEST})})
    assert vendor.provides("plot")
    assert vendor.provides("plot/extra/x.mjs")
    assert not vendor.provides("plot/extra/y.mjs")
    assert not vendor.provides("d3")


def test_each_library_brings_its_stylesheets_once() -> None:
    vendor = Vendor(root=Path("."), libraries={"plot": library()})
    assert vendor.styles_for(["plot", "plot/index.mjs", "d3"], base="/app") == [
        "/app/_bretzel/lib/plot@1.0.0/style.css"]


def test_the_import_map_is_the_same_text_every_time() -> None:
    one = Vendor(root=Path("."), libraries={"b": library("b"), "a": library("a")})
    two = Vendor(root=Path("."), libraries={"a": library("a"), "b": library("b")})
    assert one.import_map() == two.import_map()
    assert one.import_map().index('"a"') < one.import_map().index('"b"')


def test_a_url_path_reaches_only_a_listed_file(tmp_path: Path) -> None:
    vendor = Vendor(root=tmp_path, libraries={"plot": library()})
    assert vendor.file("plot@1.0.0/index.mjs") == tmp_path / "plot@1.0.0" / "index.mjs"
    assert vendor.file("plot@1.0.0/../secret") is None
    assert vendor.file("plot@2.0.0/index.mjs") is None
    scoped = Vendor(root=tmp_path, libraries={"@s/plot": library("@s/plot")})
    assert scoped.file("@s/plot@1.0.0/style.css") == tmp_path / "@s/plot@1.0.0" / "style.css"


def test_a_path_leaving_its_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(VendorError, match="files is not a table"):
        library(**{"../../main.py": DIGEST})
    write_manifest(tmp_path, [library()])
    manifest = tmp_path / MANIFEST
    manifest.write_text(manifest.read_text().replace('"style.css" =', '"../style.css" ='))
    with pytest.raises(VendorError, match=r"\[plot\] files is not a table"):
        read_vendor(tmp_path)


def test_the_vendor_folder_is_looked_for_up_to_the_project(tmp_path: Path) -> None:
    add(tmp_path / "app" / "vendor", "plot", fetch=Registry({URL: ARCHIVE}), catalogue=known())
    feature = tmp_path / "app" / "features" / "chart"
    feature.mkdir(parents=True)
    assert find_vendor(feature / "ui.py") == tmp_path / "app" / "vendor"

    (feature / "pyproject.toml").write_text("")
    assert find_vendor(feature / "ui.py") is None, "a project's root is the last folder seen"
    assert (tmp_path / "app" / "vendor" / MANIFEST).is_file()


def test_the_install_command_needs_a_fingerprint_outside_the_catalogue() -> None:
    assert install_command("leaflet") == "py -m bretzel vendor add leaflet"
    assert install_command("katex/dist/contrib/mhchem.mjs") == "py -m bretzel vendor add katex"
    assert "--sha256" in install_command("@scope/pkg")
    assert "registry.npmjs.org/@scope/pkg/-/pkg-" in install_command("@scope/pkg")
