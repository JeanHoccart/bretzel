"""``bretzel vendor`` — an app's JavaScript libraries, without npm.

::

    py -m bretzel vendor add leaflet                     # a known library
    py -m bretzel vendor add https://registry.npmjs.org/x/-/x-1.2.3.tgz --sha256 …
    py -m bretzel vendor list
    py -m bretzel vendor remove leaflet
    py -m bretzel vendor verify

``add`` is the only command that touches the network: it downloads the
package's archive from the npm registry (or the URL given), refuses it
unless its SHA-256 is the expected one, keeps the files the page needs
under ``vendor/<name>@<version>/`` and writes the manifest
(:mod:`bretzel.render.libraries`). Run it in the app's folder: the first
``add`` creates ``vendor/`` there, the later commands find it going up.

A known library (:data:`~bretzel.render.libraries.CATALOGUE`) carries its
pinned fingerprint; any other needs ``--sha256``. A library whose module
imports another library is refused: Bretzel does not resolve
dependencies.
"""

from __future__ import annotations

import fnmatch
import io
import json
import posixpath
import re
import shutil
import tarfile
import urllib.request
from collections.abc import Callable
from pathlib import Path

from bretzel.components.meta.anywidget import imports_closure, read_module
from bretzel.render.libraries import (
    CATALOGUE,
    MANIFEST,
    NAME,
    SHA256,
    VENDOR_DIR,
    VERSION,
    Known,
    Library,
    VendorError,
    find_vendor,
    install_command,
    mismatch_message,
    package_name,
    read_vendor,
    sha256_of,
    write_manifest,
)

#: ``…/npm/name@1.2.3/dist/x.mjs`` (jsDelivr, unpkg, esm.sh): the name and
#: version a single-file URL carries.
_PINNED_IN_URL = re.compile(rf"/({NAME.pattern})@({VERSION.pattern})/(.+)$")
_MAX_BYTES = 64 * 1024 * 1024

Fetch = Callable[[str], bytes]


def fetch(url: str) -> bytes:
    """The bytes at ``url`` — the one network call of the command."""
    request = urllib.request.Request(url, headers={"User-Agent": "bretzel-vendor/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:  # URL given or pinned
        return response.read(_MAX_BYTES + 1)


def vendor_root(start: Path) -> Path:
    """The ``vendor/`` the command works on: the one found going up from
    ``start``, else ``start/vendor`` (created by the first ``add``)."""
    return find_vendor(start) or start.resolve() / VENDOR_DIR


def _libraries(root: Path) -> dict[str, Library]:
    return dict(read_vendor(root).libraries) if (root / MANIFEST).is_file() else {}


# ── add ───────────────────────────────────────────────────────────────────


def add(root: Path, spec: str, *, sha256: str | None = None, fetch: Fetch = fetch,
        catalogue: dict[str, Known] | None = None) -> Library:
    """Bring the library ``spec`` names into ``root`` (a ``vendor/``
    folder): a known name (``leaflet``, ``leaflet@1.9.4``) or a URL with
    its ``sha256``. Nothing is written unless everything checks."""
    known_list = CATALOGUE if catalogue is None else catalogue
    if sha256 is not None and not SHA256.fullmatch(sha256.lower()):
        raise VendorError(f"--sha256 {sha256!r} is not 64 hexadecimal digits.")
    expected = sha256.lower() if sha256 else None
    if spec.startswith(("https://", "http://")):
        if expected is None:
            raise VendorError(
                f"{spec} is not a known library, so its fingerprint must be given: "
                f"`py -m bretzel vendor add {spec} --sha256 <its SHA-256>`. The known "
                f"ones: {', '.join(sorted(known_list))}.")
        data = _download(spec, expected, fetch)
        if spec.split("?")[0].endswith((".tgz", ".tar.gz")):
            library, files = _from_archive(spec, data, expected)
        else:
            library, files = _from_file(spec, data, expected)
    else:
        at = spec.rfind("@")  # ``leaflet@1.9.4``, ``@scope/pkg@1.0.0``
        name, version = (spec[:at], spec[at + 1:]) if at > 0 else (spec, "")
        known = known_list.get(name)
        if known is None:
            raise VendorError(
                f"{name!r} is not a known library ({', '.join(sorted(known_list))}). "
                f"Give its archive on the npm registry and its SHA-256: "
                f"`{install_command(name)}`.")
        if version and version != known.version:
            raise VendorError(f"{name} is known at {known.version}, not {version}: "
                              f"`py -m bretzel vendor add {name}`, or its archive's URL "
                              f"with --sha256 for another version.")
        if expected is not None and expected != known.sha256:
            raise VendorError(f"--sha256 differs from the one Bretzel pins for "
                              f"{name} {known.version}: nothing was written.")
        data = _download(known.source, known.sha256, fetch)
        library, files = _from_known(known, data)
    _write(root, library, files)
    return library


def _download(url: str, expected: str, fetch: Fetch) -> bytes:
    data = fetch(url)
    if len(data) > _MAX_BYTES:
        raise VendorError(f"{url}: more than {_MAX_BYTES // (1024 * 1024)} MB, refused.")
    got = sha256_of(data)
    if got != expected:
        raise VendorError(f"{url}: unexpected SHA-256.\n  expected: {expected}\n"
                          f"  got:      {got}\nNothing was written.")
    return data


def _package(data: bytes, url: str) -> dict[str, bytes]:
    """The regular files of an npm archive, by path inside the package
    (its ``package/`` prefix removed). A path that would leave the folder
    is refused, not skipped."""
    files: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                path = member.name.split("/", 1)[1] if "/" in member.name else member.name
                if path.startswith("/") or ".." in path.split("/") or "\\" in path:
                    raise VendorError(f"{url}: the archive holds {member.name!r}, a path "
                                      f"outside the package. Refused.")
                handle = archive.extractfile(member)
                if handle is not None:
                    files[path] = handle.read()
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise VendorError(f"{url}: not a package archive ({exc}).") from None
    return files


def _refuse_dependencies(name: str, module: str, files: dict[str, bytes]) -> list[str]:
    """The module and the files it imports relatively; a library import
    among them is a dependency, refused."""
    kept, libraries = imports_closure(
        module, lambda path: files[path].decode("utf-8", errors="replace") if path in files else None)
    if module not in kept:
        raise VendorError(f"{name}: its module {module} is not in the package.")
    others = [spec for spec in libraries if package_name(spec) != name]
    if others:
        raise VendorError(
            f"{name} imports {', '.join(repr(s) for s in others)}: a library with "
            f"dependencies of its own is not taken — Bretzel does not resolve them. "
            f"Take a build of it that bundles them (one file, no import).")
    return kept


def _from_known(known: Known, data: bytes) -> tuple[Library, dict[str, bytes]]:
    package = _package(data, known.source)
    kept = {path: raw for path, raw in package.items()
            if any(fnmatch.fnmatchcase(path, pattern) for pattern in known.keep)}
    _refuse_dependencies(known.name, known.module, kept)
    missing = [p for p in (known.module, *known.styles) if p not in kept]
    if missing:
        raise VendorError(f"{known.name}: the archive lacks {', '.join(missing)}.")
    return _library(known.name, known.version, known.source, known.sha256, known.module,
                    known.styles, known.license, kept), kept


def _from_archive(url: str, data: bytes, digest: str) -> tuple[Library, dict[str, bytes]]:
    package = _package(data, url)
    try:
        meta = json.loads(package["package.json"])
    except (KeyError, ValueError):
        raise VendorError(f"{url}: no readable package.json in the archive.") from None
    name, version = str(meta.get("name", "")), str(meta.get("version", ""))
    module = _entry(meta)
    if module is None:
        raise VendorError(f"{name or url}: its package.json names no ES module "
                          f"(`module` or `exports`), so `import \"{name}\"` has nothing "
                          f"to load.")
    kept_paths = _refuse_dependencies(name, module, package)
    kept_paths += [p for p in package if p.upper().startswith(("LICENSE", "LICENCE"))]
    kept = {p: package[p] for p in dict.fromkeys(kept_paths)}
    return _library(name, version, url, digest, module, (), str(meta.get("license", "")),
                    kept), kept


def _entry(meta: dict) -> str | None:
    """The ES module ``package.json`` names: ``exports["."]`` (its
    ``browser``/``import``/``module``/``default`` branch), else ``module``."""
    exports = meta.get("exports")
    target = exports.get(".", exports) if isinstance(exports, dict) else exports
    while isinstance(target, dict):
        target = next((target[k] for k in ("browser", "import", "module", "default")
                       if k in target), None)
    if not isinstance(target, str):
        target = meta.get("module")
    if not isinstance(target, str) or not target.endswith((".js", ".mjs")):
        return None
    return posixpath.normpath(target.removeprefix("./"))


def _from_file(url: str, data: bytes, digest: str) -> tuple[Library, dict[str, bytes]]:
    pinned = _PINNED_IN_URL.search(url.split("?")[0])
    if pinned is None:
        raise VendorError(f"{url}: the address names no `<name>@<exact version>/`, "
                          f"so neither can be known. Give the package's archive (.tgz).")
    name, version, path = pinned.groups()
    files = {path: data}
    relative = read_module(data.decode("utf-8", errors="replace")).relative_imports
    if relative:
        raise VendorError(f"{url} imports {relative[0]!r}, a file beside it: take the "
                          f"package's archive (.tgz), which has both.")
    _refuse_dependencies(name, path, files)
    return _library(name, version, url, digest, path, (), "", files), files


def _library(name: str, version: str, source: str, digest: str, module: str,
             styles: tuple[str, ...], license: str, files: dict[str, bytes]) -> Library:
    # ``Library`` makes the checks a read makes: what is written reads back.
    return Library(name=name, version=version, source=source, sha256=digest,
                   module=module, styles=styles, license=license,
                   files={path: sha256_of(raw) for path, raw in files.items()})


def _write(root: Path, library: Library, files: dict[str, bytes]) -> None:
    libraries = _libraries(root)
    previous = libraries.get(library.name)
    if previous is not None:
        shutil.rmtree(root / previous.folder, ignore_errors=True)
    folder = root / library.folder
    shutil.rmtree(folder, ignore_errors=True)
    for path, raw in files.items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    libraries[library.name] = library
    write_manifest(root, libraries.values())


# ── remove, list, verify ──────────────────────────────────────────────────


def remove(root: Path, name: str) -> Library:
    libraries = _libraries(root)
    library = libraries.pop(name, None)
    if library is None:
        raise VendorError(f"{name!r} is not in {root} "
                          f"({', '.join(sorted(libraries)) or 'empty'}).")
    shutil.rmtree(root / library.folder, ignore_errors=True)
    scope = (root / library.folder).parent
    if scope != root and scope.is_dir() and not any(scope.iterdir()):
        scope.rmdir()
    write_manifest(root, libraries.values())
    return library


def run_vendor(action: str, *, spec: str | None = None, sha256: str | None = None,
               start: Path | None = None) -> int:
    """The ``bretzel vendor`` command; 1 when ``verify`` finds a problem."""
    root = vendor_root(start or Path.cwd())
    if action == "add":
        assert spec is not None
        library = add(root, spec, sha256=sha256)
        size = sum((root / library.folder / p).stat().st_size for p in library.files)
        print(f"{library.name} {library.version} → {root / library.folder} "
              f"({len(library.files)} files, {size // 1024} KB).")
        print(f"  A widget module imports it by name: import … from \"{library.name}\".")
        if library.styles:
            print(f"  Its stylesheet comes with it: {', '.join(library.styles)}.")
        known = CATALOGUE.get(library.name)
        if known is not None and known.note:
            print(f"  {known.note}")
        return 0
    if action == "remove":
        assert spec is not None
        library = remove(root, spec)
        print(f"{library.name} {library.version} removed from {root}.")
        return 0
    vendor = read_vendor(root) if (root / MANIFEST).is_file() else None
    libraries = dict(vendor.libraries) if vendor is not None else {}
    if action == "list":
        if not libraries:
            print(f"No library in {root}.")
        for library in sorted(libraries.values(), key=lambda lib: lib.name):
            known = CATALOGUE.get(library.name)
            newer = (f"  (known at {known.version})"
                     if known is not None and known.version != library.version else "")
            styles = f"  ·  {', '.join(library.styles)}" if library.styles else ""
            print(f"{library.name} {library.version}  {library.module}{styles}{newer}")
        return 0
    problems = vendor.problems() if vendor is not None else []
    if problems:
        print(mismatch_message(root, problems))
        return 1
    if not libraries:
        print(f"No library in {root}: nothing to verify.")
        return 0
    files = sum(len(library.files) for library in libraries.values())
    print(f"{root}: {len(libraries)} libraries, {files} files, each matches its fingerprint.")
    return 0
