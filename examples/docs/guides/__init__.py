"""The guides: the pages a newcomer reads, written in Markdown.

Each ``<slug>.md`` of this folder is the only copy of its page. The docs
serve it twice, like a recipe: raw at ``/<slug>.md`` for an assistant, and
as a page at ``/<slug>`` (``index.md`` is the home page, ``/``).

A guide may show a file of the docs instead of copying it: a line
``{{tutorial/loans.py}}`` inside a code block is replaced by that file,
read from ``examples/docs/``. ``{{tutorial/step2.py#database}}`` keeps only
the lines between the markers ``# [database]`` and ``# [/database]``, which
are themselves left out. The tutorial is written that way, so the code a
reader copies is the code ``tests/consistency/test_the_guides_work.py``
runs. A missing file or marker is refused here, at import.

A guide opens on its ``# Title``; the first paragraph after it is the
page's description.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
DOCS = FOLDER.parent
INCLUDE = re.compile(r"^\{\{([^}#]+)(?:#([a-z-]+))?\}\}$", re.M)


@dataclass(frozen=True, slots=True)
class Guide:
    """One guide file, read and with its includes resolved."""

    slug: str
    title: str
    description: str
    text: str

    @property
    def path(self) -> str:
        return "/" if self.slug == "index" else f"/{self.slug}"

    @property
    def markdown_path(self) -> str:
        return f"/{self.slug}.md"


def included(name: str, part: str | None) -> str:
    """The file ``name`` of the docs, whole or only its marked ``part``."""
    text = (DOCS / name).read_text(encoding="utf-8").strip("\n")
    if part is None:
        return text
    start, end = f"# [{part}]", f"# [/{part}]"
    if start not in text or end not in text:
        raise ValueError(f"{name}: no '{start}' … '{end}' markers")
    return text.split(start, 1)[1].split(end, 1)[0].strip("\n")


def read_guide(path: Path) -> Guide:
    """The guide in ``path``: its title, its first paragraph, its text."""
    raw = path.read_text(encoding="utf-8")
    text = INCLUDE.sub(lambda m: included(m.group(1).strip(), m.group(2)), raw)
    lines = text.splitlines()
    if not lines or not lines[0].startswith("# "):
        raise ValueError(f"{path.name}: a guide opens on its '# Title' line")
    paragraph = []
    for line in lines[1:]:
        if not line.strip():
            if paragraph:
                break
            continue
        paragraph.append(line.strip())
    linked = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", " ".join(paragraph))
    description = re.sub(r"[`*]", "", linked)
    return Guide(slug=path.stem, title=lines[0].removeprefix("# ").strip(),
                 description=description, text=text)


#: Every guide, by slug.
GUIDES: dict[str, Guide] = {
    path.stem: read_guide(path) for path in sorted(FOLDER.glob("*.md"))
}
