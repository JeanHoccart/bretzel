"""An app's JavaScript libraries, without npm: its ``vendor/`` folder.

An ``AnyWidget`` module writes ``import * as L from "leaflet"``; the page
resolves the name through an import map, and the app serves the files.
Nothing is fetched from a CDN when the page opens: the files were
downloaded once, by ``py -m bretzel vendor add leaflet``, and committed::

    vendor/
      bretzel-vendor.toml          the manifest
      .gitattributes               `* -text`: a checkout keeps the bytes
      leaflet@1.9.4/
        dist/leaflet-src.esm.js    the files, as the package lays them out
        dist/leaflet.css           (the CSS points at images/…, the paths stay true)
        dist/images/marker-icon.png

The manifest, one table per library::

    [leaflet]
    version = "1.9.4"
    source = "https://registry.npmjs.org/leaflet/-/leaflet-1.9.4.tgz"
    sha256 = "84c65a…"                 # of what was downloaded
    module = "dist/leaflet-src.esm.js" # what `import "leaflet"` gives
    styles = ["dist/leaflet.css"]      # linked when a module imports it
    license = "BSD-2-Clause"

    [leaflet.files]                    # every file, and its SHA-256
    "dist/leaflet-src.esm.js" = "…"

Where ``vendor/`` is: the nearest one going up from a file — the app's
pages for the server, a widget's Python file for ``bretzel check``. The
project's ``pyproject.toml`` (or ``.git``) is a boundary not climbed past.

What the app does with it (:class:`Vendor`):

- the page carries ONE import map, the whole manifest's: a boosted
  navigation keeps the first page's ``<head>``, and a browser takes no
  new map once a module has loaded. It is deterministic, so the CSP
  publishes its SHA-256 like the shell's other inline scripts;
- ``/_bretzel/lib/<name>@<version>/<path>`` serves the files the manifest
  lists, and nothing else;
- a widget whose module imports a library gets its ``styles``;
- the app refuses to start when a file does not match its fingerprint.

Not to be confused with :mod:`bretzel.render.third_party`: the scripts
the FRAMEWORK loads on every page (htmx, idiomorph, iconify), shipped in
the wheel.
"""

from __future__ import annotations

import functools
import hashlib
import inspect
import json
import re
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from bretzel.core.base_path import with_base
from bretzel.core.escape import escape_inline_json
from bretzel.runtime.protocol import ROUTE_LIBRARY

#: The folder, beside the app, and its manifest.
VENDOR_DIR: Final = "vendor"
MANIFEST: Final = "bretzel-vendor.toml"
#: Written in ``vendor/`` so a checkout never turns LF into CRLF: one
#: byte changed and the fingerprint no longer matches.
GITATTRIBUTES: Final = "* -text\n"
#: Written in ``vendor/`` so a project's ``.gitignore`` leaves nothing
#: out: ``dist/`` is a common line, and where packages keep their builds.
GITIGNORE: Final = "!*\n"
#: The files of ``vendor/`` that belong to no library.
OWN_FILES: Final = frozenset({MANIFEST, ".gitattributes", ".gitignore"})


#: An npm name (``leaflet``, ``@scope/pkg``), an exact version (never a
#: range: a range can be neither verified nor reproduced) and a path in
#: a package. Checked when a :class:`Library` is built, so nothing else
#: reaches a URL, a path on disk or the import map.
NAME: Final = re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*")
VERSION: Final = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?")
SHA256: Final = re.compile(r"[0-9a-f]{64}")
_PATH: Final = re.compile(r"[\w@+-][\w@.+-]*(?:/[\w@+-][\w@.+-]*)*")


class VendorError(ValueError):
    """A ``vendor/`` folder that cannot be used as it is."""


def package_name(specifier: str) -> str:
    """The library an import names: ``leaflet`` for ``leaflet`` and
    ``leaflet/dist/x.js``, ``@scope/pkg`` for ``@scope/pkg/sub``."""
    parts = specifier.split("/")
    return "/".join(parts[:2]) if specifier.startswith("@") else parts[0]


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def registry_url(name: str, version: str) -> str:
    """The package's archive on the npm registry."""
    return f"https://registry.npmjs.org/{name}/-/{name.rpartition('/')[2]}-{version}.tgz"


@dataclass(frozen=True)
class Library:
    """One library of ``vendor/``, as its manifest entry says. Built only
    if valid: what ``vendor add <name>`` writes is what a read takes back."""

    name: str
    version: str
    source: str
    sha256: str
    module: str
    styles: tuple[str, ...] = ()
    license: str = ""
    #: Every file, relative to the library's folder, and its SHA-256.
    files: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not NAME.fullmatch(self.name):
            raise VendorError(f"{self.name!r} is not a package name")
        if not VERSION.fullmatch(self.version):
            raise VendorError(f"version {self.version!r} is not an exact version")
        if not SHA256.fullmatch(self.sha256):
            raise VendorError("sha256 is not 64 hexadecimal digits")
        if not all(isinstance(p, str) and _PATH.fullmatch(p) and ".." not in p.split("/")
                   and isinstance(h, str) and SHA256.fullmatch(h)
                   for p, h in self.files.items()):
            raise VendorError("files is not a table of paths and SHA-256")
        if not all(s in self.files for s in self.styles):
            raise VendorError("styles names a file the entry does not list")
        if self.module not in self.files:
            raise VendorError(f"module {self.module!r} is not one of its files")

    @property
    def folder(self) -> str:
        """``leaflet@1.9.4`` — its folder in ``vendor/`` and in its URLs."""
        return f"{self.name}@{self.version}"

    def url(self, path: str, base: str | None = None) -> str:
        return with_base(f"{ROUTE_LIBRARY}/{self.folder}/{path}", base)


@dataclass(frozen=True)
class Vendor:
    """A ``vendor/`` folder read: where it is, and its libraries by name."""

    root: Path
    libraries: Mapping[str, Library]
    #: :meth:`import_map` by base path: built once, read on every page.
    _maps: dict[str | None, str] = field(default_factory=dict, init=False,
                                         compare=False, repr=False)

    def library_of(self, specifier: str) -> Library | None:
        return self.libraries.get(package_name(specifier))

    def provides(self, specifier: str) -> bool:
        """Whether ``import "<specifier>"`` resolves: the library is here,
        and a subpath (``katex/dist/contrib/x.mjs``) is one of its files."""
        library = self.library_of(specifier)
        if library is None:
            return False
        rest = specifier[len(library.name):].lstrip("/")
        return not rest or rest in library.files

    def import_map(self, base: str | None = None) -> str:
        """The body of the page's ``<script type="importmap">``: each name,
        and its folder for a subpath. Deterministic — its SHA-256 is in the
        CSP — and inert inside ``<script>``."""
        if base not in self._maps:
            imports: dict[str, str] = {}
            for name in sorted(self.libraries):
                library = self.libraries[name]
                imports[name] = library.url(library.module, base)
                imports[f"{name}/"] = library.url("", base)
            self._maps[base] = escape_inline_json(
                json.dumps({"imports": imports}, separators=(",", ":")))
        return self._maps[base]

    def styles_for(self, specifiers: Iterable[str], base: str | None = None) -> list[str]:
        """The stylesheets of the libraries ``specifiers`` import, in order."""
        urls: list[str] = []
        for name in dict.fromkeys(map(package_name, specifiers)):
            library = self.libraries.get(name)
            if library is not None:
                urls.extend(library.url(path, base) for path in library.styles)
        return urls

    def file(self, spec: str) -> Path | None:
        """The file ``/_bretzel/lib/<spec>`` serves (``leaflet@1.9.4/dist/x.js``):
        one the manifest lists, so no path from a URL ever reaches the disk."""
        for library in self.libraries.values():
            path = spec.removeprefix(library.folder + "/")
            if path != spec and path in library.files:
                return self.root / library.folder / path
        return None

    def problems(self) -> list[str]:
        """What does not match the manifest: a file changed, missing or not
        listed, a folder no library owns. Empty when everything does."""
        found: list[str] = []
        owned = OWN_FILES | {lib.folder.split("/")[0] for lib in self.libraries.values()}
        found += [f"{entry.name}: in vendor/ but in no manifest entry"
                  for entry in sorted(self.root.iterdir()) if entry.name not in owned]
        for library in self.libraries.values():
            folder = self.root / library.folder
            for path, expected in sorted(library.files.items()):
                file = folder / path
                if not file.is_file():
                    found.append(f"{library.folder}/{path}: missing")
                elif sha256_of(file.read_bytes()) != expected:
                    found.append(f"{library.folder}/{path}: changed (its SHA-256 is not "
                                 f"the manifest's)")
            if folder.is_dir():
                for file in sorted(p for p in folder.rglob("*") if p.is_file()):
                    path = file.relative_to(folder).as_posix()
                    if path not in library.files:
                        found.append(f"{library.folder}/{path}: not in the manifest")
        return found


def missing_libraries(vendor: Vendor | None, specifiers: Iterable[str]) -> list[str]:
    """The ``specifiers`` that ``vendor`` (``None``: no ``vendor/``) does
    not resolve — the one test of the renderer, ``bretzel check`` and
    ``bretzel describe``."""
    return [spec for spec in specifiers if vendor is None or not vendor.provides(spec)]


def mismatch_message(root: Path, problems: list[str]) -> str:
    return (f"{root} does not match its manifest:\n  - " + "\n  - ".join(problems)
            + "\nA vendored file is never edited by hand: `py -m bretzel vendor add <name>` "
              "restores it.")


# ── Finding and reading ───────────────────────────────────────────────────


def find_vendor(start: Path) -> Path | None:
    """The ``vendor/`` folder ``start`` belongs to: the nearest, going up,
    that holds a manifest. The project root (``pyproject.toml``, ``.git``)
    is the last folder looked at."""
    here = start.resolve()
    for folder in (here, *here.parents) if here.is_dir() else here.parents:
        if (folder / VENDOR_DIR / MANIFEST).is_file():
            return folder / VENDOR_DIR
        if (folder / "pyproject.toml").is_file() or (folder / ".git").exists():
            return None
    return None


def read_vendor(root: Path) -> Vendor:
    """``root`` (a ``vendor/`` folder) read from its manifest. A malformed
    entry raises :class:`VendorError`; the files are not hashed here
    (:meth:`Vendor.problems` does)."""
    manifest = root / MANIFEST
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise VendorError(f"{manifest}: unreadable ({exc}).") from None
    return Vendor(root=root, libraries={
        name: _library(manifest, name, entry) for name, entry in data.items()})


def _library(manifest: Path, name: str, entry: Any) -> Library:
    def refuse(what: object) -> VendorError:
        return VendorError(f"{manifest}: [{name}] {what}. `py -m bretzel vendor remove "
                           f"{name}` then `vendor add {name}` writes a correct entry.")

    if not isinstance(entry, dict):
        raise refuse("is not a library table")
    text = {key: entry.get(key, "") for key in ("version", "source", "sha256", "module", "license")}
    files, styles = entry.get("files", {}), entry.get("styles", [])
    if not (all(isinstance(v, str) for v in text.values()) and isinstance(files, dict)
            and isinstance(styles, list)):
        raise refuse("has a value of the wrong type")
    try:
        return Library(name=name, styles=tuple(styles), files=dict(files), **text)
    except VendorError as exc:
        raise refuse(exc) from None


@functools.lru_cache(maxsize=16)
def _checked_at(root: Path, signature: tuple) -> tuple[Vendor | None, tuple[str, ...]]:
    try:
        vendor = read_vendor(root)
    except VendorError as exc:
        return None, (str(exc),)
    return vendor, tuple(vendor.problems())


def vendor_near(start: Path) -> tuple[Vendor | None, tuple[str, ...]]:
    """The ``vendor/`` ``start`` belongs to and what is wrong with it —
    ``bretzel check`` and ``bretzel describe`` read it there. Hashed once
    per state of the folder, however many widgets ask."""
    root = find_vendor(start)
    if root is None:
        return None, ()
    signature = []
    for path in sorted(root.rglob("*")):
        stat = path.stat()
        signature.append((path.as_posix(), stat.st_size, stat.st_mtime_ns))
    return _checked_at(root, tuple(signature))


def import_map_of(app: Any) -> str:
    """The body of the app's import map, ``""`` when it has no ``vendor/``
    (or is a test double with no ``libraries``)."""
    libraries = getattr(app, "libraries", None)
    return libraries.import_map() if libraries is not None else ""


def write_manifest(root: Path, libraries: Iterable[Library]) -> None:
    """Write ``root/bretzel-vendor.toml``, ``.gitattributes`` and ``.gitignore``.
    The format's only writer; every value is a checked name, version,
    URL, path or digest, so a JSON string is a valid TOML one."""
    lines = ["# Written by `py -m bretzel vendor`: add, remove, verify. Committed with",
             "# the files; `bretzel check` refuses a vendor/ that differs from it.", ""]
    for library in sorted(libraries, key=lambda lib: lib.name):
        q = json.dumps
        lines += [f"[{q(library.name)}]", f"version = {q(library.version)}",
                  f"source = {q(library.source)}", f"sha256 = {q(library.sha256)}",
                  f"module = {q(library.module)}",
                  f"styles = [{', '.join(q(s) for s in library.styles)}]",
                  f"license = {q(library.license)}", "",
                  f"[{q(library.name)}.files]"]
        lines += [f"{q(path)} = {q(digest)}" for path, digest in sorted(library.files.items())]
        lines.append("")
    root.mkdir(parents=True, exist_ok=True)
    (root / MANIFEST).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (root / ".gitattributes").write_text(GITATTRIBUTES, encoding="utf-8", newline="\n")
    (root / ".gitignore").write_text(GITIGNORE, encoding="utf-8", newline="\n")


def app_vendor(routables: Iterable[Any]) -> Vendor | None:
    """The ``vendor/`` of the app whose pages are ``routables``, checked:
    ``None`` when its pages find none, :class:`VendorError` when they find
    two, or when a file does not match the manifest."""
    folders: set[Path] = set()
    for fn in routables:
        try:
            source = inspect.getsourcefile(inspect.unwrap(fn))
        except TypeError:
            continue
        if source:
            folders.add(Path(source).parent)
    roots = {root for folder in folders if (root := find_vendor(folder)) is not None}
    if not roots:
        return None
    if len(roots) > 1:
        raise VendorError("This app's pages find several vendor/ folders: "
                          + ", ".join(map(str, sorted(roots)))
                          + ". An app has one, beside its main.py.")
    vendor = read_vendor(roots.pop())
    problems = vendor.problems()
    if problems:
        raise VendorError(mismatch_message(vendor.root, problems))
    return vendor


# ── The catalogue ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Known:
    """A library ``vendor add <name>`` takes without ``--sha256``: pinned
    here, downloaded from the npm registry, checked against ``sha256``."""

    name: str
    version: str
    #: The SHA-256 of the package's archive on the registry.
    sha256: str
    module: str
    styles: tuple[str, ...]
    #: The package's files to keep (``fnmatch`` patterns): the module, its
    #: stylesheets, what they point at, the licence.
    keep: tuple[str, ...]
    license: str
    #: What the page will still need from the CSP, said after ``add``.
    note: str = ""

    @property
    def source(self) -> str:
        return registry_url(self.name, self.version)


#: The known libraries. One entry at a time, each with a page that shows
#: it (the playground's ``/leaflet`` and ``/katex``).
CATALOGUE: Final[Mapping[str, Known]] = {
    "leaflet": Known(
        name="leaflet", version="1.9.4",
        sha256="84c65a256e50657896f54c33bd857b6849ebe94c817803be818bf32a3dde0b77",
        module="dist/leaflet-src.esm.js",
        styles=("dist/leaflet.css",),
        # The marker's 2x icon and shadow are named by the module, not the
        # stylesheet: the whole images/ folder comes.
        keep=("dist/leaflet-src.esm.js", "dist/leaflet.css", "dist/images/*.png", "LICENSE"),
        license="BSD-2-Clause",
        note=("The map tiles come from a tile server: allow it in the CSP, "
              "`Bretzel(csp_sources={\"img-src\": [\"https://tile.openstreetmap.org\"]})`."),
    ),
    "katex": Known(
        name="katex", version="0.19.1",
        sha256="24da5a599eb2fcede2e270b99a6ff48bca816beecc95feeb84e8cccbd1bb34fd",
        module="dist/katex.mjs",
        styles=("dist/katex.min.css",),
        # Every browser takes the woff2 its stylesheet names first.
        keep=("dist/katex.mjs", "dist/katex.min.css", "dist/fonts/*.woff2", "LICENSE"),
        license="MIT",
    ),
}


def install_command(specifier: str) -> str:
    """The command that brings the library ``specifier`` imports."""
    name = package_name(specifier)
    if name in CATALOGUE:
        return f"py -m bretzel vendor add {name}"
    return (f"py -m bretzel vendor add {registry_url(name, '<version>')} "
            f"--sha256 <the archive's SHA-256>")
