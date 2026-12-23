"""RECIPES — one complete app per common request, served twice.

The source is ``examples/docs/recipes/*.md`` and nothing else. Each file
is served:

- raw, at ``/recipes/<slug>.md`` (``text/markdown``) — the address
  ``/llms.txt`` lists first, because an assistant learns more from a few
  kilobytes of Markdown read before writing than from a rendered page;
- as a page of the docs, at ``/recipes/<slug>``.

``/recipes`` is an index: it lists the files and links to them, with no
prose of its own beyond its heading.

A recipe also answers at the address its title gives (``title_slug``):
an agent that read the title guesses ``/recipes/screens-in-a-fastapi-app``,
not ``/recipes/existing-fastapi``. The Markdown is served there as it is;
the page sends to its own address. An address that names no recipe says
which ones exist, instead of a bare 404.

The pages are made one per file, at import, so each one has a fixed route
that the sitemap lists — the same shape as the guides (``guides.py``).
"""

from __future__ import annotations

from collections.abc import Callable

from starlette.responses import Response

from bretzel import download, page
from examples.docs.features.shell import shell
from examples.docs.lib.article import index_of, prose
from examples.docs.recipes import BY_SLUG, RECIPES, Recipe

PATH = "/recipes"
#: The address each title gives, when it is not the file's own.
BY_TITLE = {recipe.title_slug: recipe for recipe in RECIPES
            if recipe.title_slug != recipe.slug}


@download(PATH + "/{slug}.md")
def recipe_markdown(slug: str) -> Response:
    """The recipe as it is written — shown by the browser, not saved."""
    recipe = BY_SLUG.get(slug) or BY_TITLE.get(slug)
    if recipe is None:
        return Response(no_such_recipe(), status_code=404,
                        media_type="text/plain; charset=utf-8")
    return Response(recipe.text, media_type="text/markdown; charset=utf-8")


def no_such_recipe() -> str:
    """The 404 that says where the recipes are."""
    lines = [f"- https://docs.bretzel-py.dev{r.markdown_path}  {r.title}" for r in RECIPES]
    return "No such recipe. The recipes, as raw Markdown:\n" + "\n".join(lines) + "\n"


@page(PATH, layout=shell, title="Recipes · Bretzel docs",
      description="Bretzel recipes: one complete, working app per common request, "
                  "each also served as raw Markdown for AI agents.")
def recipes_page() -> None:
    prose("# Recipes\n\n"
          "One complete app per common request, with why it works. Each one is "
          "also served as plain Markdown, the form an AI agent reads best.\n\n"
          "[[recipes]]", PATH,
          drawn={"recipes": lambda: index_of([(r.title, r.need, r.path) for r in RECIPES])})


def make(recipe: Recipe) -> Callable[[], None]:
    def recipe_page() -> None:
        prose(recipe.text, recipe.path, markdown=recipe.markdown_path,
              trail=[("Recipes", PATH)])
    recipe_page.__name__ = recipe_page.__qualname__ = f"recipe_{recipe.slug.replace('-', '_')}"
    return page(recipe.path, layout=shell, title=f"{recipe.title} · Bretzel docs",
                description=recipe.need)(recipe_page)


def alias_url(recipe: Recipe) -> str:
    return f"{PATH}/{recipe.title_slug}"


for _recipe in RECIPES:
    _page = make(_recipe)
    globals()[_page.__name__] = _page
