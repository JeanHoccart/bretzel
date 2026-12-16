"""A fake npm registry for ``bretzel vendor``: an archive built in memory,
its fingerprint, a test catalogue pinned to it, and a ``fetch`` that
records what it was asked. No test of the command touches the network.
"""

from __future__ import annotations

import io
import json
import tarfile

from bretzel.render.libraries import Known, sha256_of


def tgz(files: dict[str, str]) -> bytes:
    """An npm archive: every path under ``package/``."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path, text in files.items():
            raw = text.encode()
            info = tarfile.TarInfo(f"package/{path}")
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return buffer.getvalue()


PLOT = {
    "package.json": json.dumps({"name": "plot", "version": "1.2.3", "license": "MIT",
                                "exports": {".": {"import": "./dist/plot.mjs"}}}),
    "dist/plot.mjs": 'import { axis } from "./axis.mjs";\nexport const plot = axis;\n',
    "dist/axis.mjs": "export const axis = 1;\n",
    "dist/plot.css": ".plot { color: red }\n",
    "dist/unused.js": "export const nope = 0;\n",
    "LICENSE": "MIT\n",
    "README.md": "# plot\n",
}
ARCHIVE = tgz(PLOT)
DIGEST = sha256_of(ARCHIVE)
URL = "https://registry.npmjs.org/plot/-/plot-1.2.3.tgz"


def known(**overrides) -> dict[str, Known]:
    fields = dict(name="plot", version="1.2.3", sha256=DIGEST, module="dist/plot.mjs",
                  styles=("dist/plot.css",), keep=("dist/*.mjs", "dist/plot.css", "LICENSE"),
                  license="MIT")
    fields.update(overrides)
    return {"plot": Known(**fields)}


class Registry:
    """The fake network: the bytes for each URL, and the URLs asked."""

    def __init__(self, served: dict[str, bytes]) -> None:
        self.served = served
        self.asked: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.asked.append(url)
        return self.served[url]
