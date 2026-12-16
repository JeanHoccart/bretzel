"""``bretzel vendor``: add, remove, list, verify — never on the network.

Every download goes through a fake ``fetch`` that serves an archive built
here, in memory; the catalogue is a test one pinned to that archive's
fingerprint. What is checked is the approved contract of 2026-12-05: a
library comes with its fingerprint (known, or ``--sha256``), nothing is
written when a check fails, a library that imports another is refused.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bretzel.cli.commands.vendor import add, remove, run_vendor
from bretzel.render.libraries import MANIFEST, VendorError, read_vendor, sha256_of
from tests._fake_registry import ARCHIVE, DIGEST, PLOT, URL, Registry, known, tgz


def test_a_known_library_comes_with_what_its_entry_keeps(tmp_path: Path) -> None:
    root = tmp_path / "vendor"
    registry = Registry({URL: ARCHIVE})
    library = add(root, "plot", fetch=registry, catalogue=known())
    assert registry.asked == [URL]
    assert library.folder == "plot@1.2.3"
    assert sorted(library.files) == ["LICENSE", "dist/axis.mjs", "dist/plot.css",
                                     "dist/plot.mjs"]
    vendor = read_vendor(root)
    assert vendor.libraries["plot"] == library
    assert vendor.problems() == []
    assert (root / ".gitattributes").read_text() == "* -text\n"
    assert vendor.styles_for(["plot"]) == ["/_bretzel/lib/plot@1.2.3/dist/plot.css"]
    assert json.loads(vendor.import_map())["imports"] == {
        "plot": "/_bretzel/lib/plot@1.2.3/dist/plot.mjs",
        "plot/": "/_bretzel/lib/plot@1.2.3/",
    }


def test_an_unexpected_fingerprint_writes_nothing(tmp_path: Path) -> None:
    root = tmp_path / "vendor"
    tampered = tgz({**PLOT, "dist/axis.mjs": "export const axis = 2;\n"})
    with pytest.raises(VendorError, match="unexpected SHA-256"):
        add(root, "plot", fetch=Registry({URL: tampered}), catalogue=known())
    assert not root.exists()


def test_a_url_needs_its_fingerprint(tmp_path: Path) -> None:
    registry = Registry({URL: ARCHIVE})
    with pytest.raises(VendorError, match="--sha256"):
        add(tmp_path / "vendor", URL, fetch=registry, catalogue=known())
    assert registry.asked == [], "nothing is downloaded without a fingerprint"


def test_an_archive_url_takes_the_module_package_json_names(tmp_path: Path) -> None:
    root = tmp_path / "vendor"
    library = add(root, URL, sha256=DIGEST, fetch=Registry({URL: ARCHIVE}), catalogue={})
    assert (library.name, library.version, library.module) == ("plot", "1.2.3", "dist/plot.mjs")
    assert sorted(library.files) == ["LICENSE", "dist/axis.mjs", "dist/plot.mjs"]
    assert library.source == URL and library.sha256 == DIGEST
    assert read_vendor(root).problems() == []


def test_a_library_that_imports_another_is_refused(tmp_path: Path) -> None:
    archive = tgz({**PLOT, "dist/axis.mjs": 'import * as d3 from "d3";\nexport const axis = d3;\n'})
    url = "https://registry.npmjs.org/plot/-/plot-1.2.4.tgz"
    with pytest.raises(VendorError, match=r"'d3'.*does not resolve them"):
        add(tmp_path / "vendor", url, sha256=sha256_of(archive),
            fetch=Registry({url: archive}), catalogue={})
    assert not (tmp_path / "vendor").exists()


def test_an_archive_path_leaving_the_package_is_refused(tmp_path: Path) -> None:
    data = tgz({"../../evil.mjs": ""})
    with pytest.raises(VendorError, match="outside the package"):
        add(tmp_path / "vendor", URL, sha256=sha256_of(data),
            fetch=Registry({URL: data}), catalogue={})


def test_a_single_file_url_names_its_version(tmp_path: Path) -> None:
    body = b"export default function tiny() {}\n"
    url = "https://cdn.jsdelivr.net/npm/tiny@2.0.1/dist/tiny.mjs"
    library = add(tmp_path / "vendor", url, sha256=sha256_of(body),
                  fetch=Registry({url: body}), catalogue={})
    assert (library.name, library.version, library.module) == ("tiny", "2.0.1", "dist/tiny.mjs")

    loose = "https://example.org/tiny.mjs"
    with pytest.raises(VendorError, match="exact version"):
        add(tmp_path / "vendor", loose, sha256=sha256_of(body),
            fetch=Registry({loose: body}), catalogue={})


def test_a_known_name_refuses_another_version_and_an_unknown_name(tmp_path: Path) -> None:
    registry = Registry({})
    with pytest.raises(VendorError, match=r"known at 1\.2\.3, not 9\.9\.9"):
        add(tmp_path / "vendor", "plot@9.9.9", fetch=registry, catalogue=known())
    with pytest.raises(VendorError, match=r"not a known library.*registry\.npmjs\.org/d3/-/d3-"):
        add(tmp_path / "vendor", "d3", fetch=registry, catalogue=known())
    assert registry.asked == []


def test_remove_takes_the_folder_and_the_entry(tmp_path: Path) -> None:
    root = tmp_path / "vendor"
    add(root, "plot", fetch=Registry({URL: ARCHIVE}), catalogue=known())
    remove(root, "plot")
    assert read_vendor(root).libraries == {}
    assert sorted(p.name for p in root.iterdir()) == [".gitattributes", ".gitignore", MANIFEST]
    with pytest.raises(VendorError, match="not in"):
        remove(root, "plot")


def test_verify_says_which_file_differs(tmp_path: Path, capsys) -> None:
    root = tmp_path / "vendor"
    add(root, "plot", fetch=Registry({URL: ARCHIVE}), catalogue=known())
    assert run_vendor("verify", start=tmp_path) == 0

    (root / "plot@1.2.3" / "dist" / "axis.mjs").write_text("export const axis = 3;\n")
    (root / "stray.js").write_text("")
    capsys.readouterr()
    assert run_vendor("verify", start=tmp_path) == 1
    out = capsys.readouterr().out
    assert "plot@1.2.3/dist/axis.mjs: changed" in out
    assert "stray.js: in vendor/ but in no manifest entry" in out


def test_list_finds_the_vendor_folder_going_up(tmp_path: Path, capsys) -> None:
    add(tmp_path / "vendor", "plot", fetch=Registry({URL: ARCHIVE}), catalogue=known())
    deeper = tmp_path / "features" / "chart"
    deeper.mkdir(parents=True)
    assert run_vendor("list", start=deeper) == 0
    assert "plot 1.2.3  dist/plot.mjs  ·  dist/plot.css" in capsys.readouterr().out


def test_a_hand_edited_manifest_is_refused_on_read(tmp_path: Path) -> None:
    root = tmp_path / "vendor"
    add(root, "plot", fetch=Registry({URL: ARCHIVE}), catalogue=known())
    manifest = root / MANIFEST
    manifest.write_text(manifest.read_text().replace('"1.2.3"', '"^1.2"'), encoding="utf-8")
    with pytest.raises(VendorError, match="not an exact version"):
        read_vendor(root)
