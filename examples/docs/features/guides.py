"""GUIDES — the pages a newcomer reads, from ``examples/docs/guides/*.md``.

Each file is served as a page of the docs, at ``/<slug>``, and raw at
``/<slug>.md`` for an assistant: the same shape as the recipes. ``index.md``
is the first page, ``/``, drawn by ``features/home.py``.

The pages are made one per file, at import, so each one has a fixed route
that the sitemap lists and the sidebar links to.
"""

from __future__ import annotations

from collections.abc import Callable

from starlette.responses import Response

from bretzel import download, page
from examples.docs.features.shell import shell
from examples.docs.guides import GUIDES, Guide
from examples.docs.lib.article import prose


@download("/{slug}.md")
def guide_markdown(slug: str) -> Response:
    """The guide as it is written — shown by the browser, not saved."""
    guide = GUIDES.get(slug)
    if guide is None:
        lines = [f"- https://docs.bretzel-py.dev{g.markdown_path}  {g.title}"
                 for g in GUIDES.values()]
        return Response("No such page. The guides, as raw Markdown:\n" + "\n".join(lines) + "\n",
                        status_code=404, media_type="text/plain; charset=utf-8")
    return Response(guide.text, media_type="text/markdown; charset=utf-8")


def make(guide: Guide) -> Callable[[], None]:
    def guide_page() -> None:
        prose(guide.text, guide.path, markdown=guide.markdown_path)
    guide_page.__name__ = guide_page.__qualname__ = f"guide_{guide.slug.replace('-', '_')}"
    return page(guide.path, layout=shell, title=f"{guide.title} · Bretzel docs",
                description=guide.description)(guide_page)


for _guide in GUIDES.values():
    if _guide.slug != "index":
        _page = make(_guide)
        globals()[_page.__name__] = _page
