"""Doc vivante Bretzel — ``py -m examples.docs.main`` (port 8006).

Structure plate : pas de dossier ``app/``. Chaque feature se décore
elle-même et référence le shell par import direct ; ``main`` include les
modules. Le ``shell`` (``@layout``) n'est pas inclus — il se résout par
référence (``layout=shell``).

TROIS NATURES DE PAGE
=====================
**Un GUIDE** enseigne un sujet, pour quelqu'un qui débute. Il est écrit
en Markdown dans ``guides/`` (``features/guides.py`` le sert, et brut en
``/<slug>.md``) ; le code qu'il montre est soit écrit dans le texte, et
jugé par les gates du code publié, soit inclus depuis un fichier qui
tourne (``tutorial/``, joué par ``test_the_guides_work``).

**Une RECETTE** est une appli complète pour une demande courante
(``recipes/``), lancée telle quelle par ``test_a_recipe_is_a_working_app``.

**Une page de RÉFÉRENCE** est GÉNÉRÉE d'une source unique et RENVOIE :
``/components`` (``introspect.describe_components``), ``/expressions``
(l'algèbre de ``ClientBinding``), ``/cheatsheet`` (la surface du paquet),
``/config`` et ``/theme`` (les signatures). Elle ne porte pas d'autre
prose que ce qui la rend lisible.

Chaque entrée de :data:`~bretzel.introspect.CAPABILITIES` déclare le
guide qui l'enseigne (``chapter="/browser"``), et
``test_a_capability_is_anchored`` vérifie que la route existe.

Une adresse qui a servi une page continue de répondre : ``features/moved``
mène chacune à la page qui couvre désormais son sujet.
"""

import os
from html import escape

from starlette.responses import Response

from bretzel import Bretzel
from examples.shared.brand import INKS, STATIC

mode = os.environ.get("BRETZEL_DOCS_MODE", "dev")
secret_key = os.environ.get("BRETZEL_DOCS_SECRET_KEY")
if secret_key is None:
    if mode == "prod":
        raise RuntimeError(
            "BRETZEL_DOCS_SECRET_KEY is required when BRETZEL_DOCS_MODE=prod"
        )
    secret_key = "dev-docs-secret-change-me"

app = Bretzel(
    title="Bretzel · Docs",
    description="Bretzel documentation: a Python web framework for the small apps you build at work.",
    secret_key=secret_key,
    mode=mode,
    lang="en",
    theme=INKS,
    static_dir=STATIC,
)


@app.fastapi.get("/robots.txt", include_in_schema=False)
async def robots_txt() -> Response:
    """Expose crawler policy at the documentation host root."""
    return Response(
        "User-agent: *\nAllow: /\n\nSitemap: https://docs.bretzel-py.dev/sitemap.xml\n",
        media_type="text/plain",
    )


@app.fastapi.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml() -> Response:
    """List every public documentation route for search-engine discovery.

    Read from ``app.fastapi.routes`` — the routes as they are MOUNTED,
    at request time. The first version walked ``app._pages`` and each
    page's ``._bz_page``, two private attributes; the gate
    ``test_no_example_reads_a_private_attribute`` says why, and it is
    the shape ``app.config._auth_key`` had before ``auth.user_id``
    existed. Nothing private is needed here: a page that is mounted has
    a route, and a route is public.

    The three filters are the definition of "public documentation
    route": the framework's own endpoints (``/_bretzel/…``), the
    parameterised ones (no single URL to publish), and this file's
    non-HTML routes.
    """
    hidden = {"/sitemap.xml", "/robots.txt", "/llms.txt", "/llms-full.txt",
              # An address that only leads to another one is not published.
              *moved.addresses()}
    paths = sorted({
        route.path
        for route in app.fastapi.routes
        if getattr(route, "methods", None)  # a mounted folder (/static) has none
        and route.path.startswith("/")
        and not route.path.startswith("/_")
        and "{" not in route.path
        and route.path not in hidden
    })
    entries = "".join(
        f"  <url><loc>https://docs.bretzel-py.dev{escape(path)}</loc></url>\n"
        for path in paths
    )
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}</urlset>\n",
        media_type="application/xml",
    )


@app.fastapi.get("/llms.txt", include_in_schema=False)
async def llms_txt() -> Response:
    """The documentation map for language models (llmstxt.org).

    An assistant asked about Bretzel reads this file before the pages.
    The recipes come first, each with the address of its raw Markdown
    and the need it answers: one complete app per common request is what
    an agent should read before writing. Then one line per chapter, in
    the order of the sidebar. Both are read from their own source — the
    recipe files and ``NAV`` — so an addition there is listed here with
    no second edit.
    """
    from examples.docs.guides import GUIDES
    from examples.docs.lib.menu import NAV, RECIPES_SECTION
    from examples.docs.recipes import RECIPES

    markdown = {guide.path: guide.markdown_path for guide in GUIDES.values()}

    lines = [
        "# Bretzel documentation",
        "",
        "> Bretzel is a Python web framework for the small apps you build at "
        "work: you write Python, it draws the page, sends each click back to "
        "one of your functions and keeps every open screen up to date. Typed "
        "state, over a hundred components, no JavaScript to write, nothing "
        "to install with npm. `bretzel describe` gives the exact API of the "
        "installed version, `bretzel check` reviews the code written against "
        "it. Early alpha, made by one person: the API can still change.",
        "",
        "Install with `pip install bretzel` (Python 3.12, 3.13 or 3.14). "
        "Source: https://github.com/JeanHoccart/bretzel — "
        "component gallery: https://ui.bretzel-py.dev",
        "",
        "The whole API in one file, with every component and its parameters: "
        "https://docs.bretzel-py.dev/llms-full.txt",
        "",
        "## Recipes: one complete app per common request, read these first",
        "",
    ]
    lines += [
        f"- [{recipe.title}](https://docs.bretzel-py.dev{recipe.markdown_path}): {recipe.need}"
        for recipe in RECIPES
    ]
    for section, items in NAV:
        if section == RECIPES_SECTION:
            continue  # listed first, above, as raw Markdown
        lines += ["", f"## {section.capitalize()}", ""]
        for label, href, _icon in items:
            href = markdown.get(href, href)
            url = href if href.startswith("http") else f"https://docs.bretzel-py.dev{href}"
            lines.append(f"- [{label}]({url})")
    return Response("\n".join(lines) + "\n", media_type="text/plain; charset=utf-8")


@app.fastapi.get("/llms-full.txt", include_in_schema=False)
async def llms_full_txt() -> Response:
    """The map of ``/llms.txt``, then every card ``bretzel describe`` prints
    for the version this site runs: the ``ui.*`` index, each component and
    helper, each public module. Generated, so it cannot drift from the code:
    what an assistant reads here is what it will import."""
    from bretzel.introspect import describe, index, module_names, ui_symbol_names

    cards = [describe(name) for name in (*sorted(ui_symbol_names()), *module_names())]
    text = "\n\n".join([bytes((await llms_txt()).body).decode(), index(), *cards])
    return Response(text + "\n", media_type="text/plain; charset=utf-8")

from examples.docs.features import (  # noqa: E402 — marks ramassées par include
    cheatsheet,
    compare,
    components,
    config,
    errors,
    expressions,
    guides,
    home,
    mockup,
    moved,
    recipes,
    structure,
    theme,
)

app.include(
    home, guides, mockup, compare, structure,
    recipes,
    components, config, theme, expressions, cheatsheet,
    errors,
)
moved.mount(app)


if __name__ == "__main__":
    app.run(port=8006, reload=True)
