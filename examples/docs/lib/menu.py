"""The docs' menu: its sections, in the order a newcomer needs them.

Read by the shell, which draws it, by :mod:`examples.docs.lib.article`, which
finds a page's section and its neighbours in it, and by ``main.py``, which
writes ``/llms.txt`` from it.
"""

from __future__ import annotations

from examples.docs.guides import GUIDES
from examples.docs.recipes import BY_SLUG

RECIPES_SECTION = "Recipes"


def guide(slug: str, icon: str) -> tuple[str, str, str]:
    """A guide's menu entry: its title and address, read from its Markdown."""
    return GUIDES[slug].title, GUIDES[slug].path, icon


def recipe(slug: str, icon: str) -> tuple[str, str, str]:
    """A recipe's menu entry: its title, read from its Markdown, and its page."""
    return BY_SLUG[slug].title, BY_SLUG[slug].path, icon


# (section, [(label, href, icon)]). Four sections: where to start, the guides
# one opens when one has the problem, the recipes (one complete app per common
# request, read from ``examples/docs/recipes/``), and the reference pages one
# looks things up in. Each entry has an icon of its own: one icon repeated down
# a section says nothing. ``test_the_guides_work`` opens every link of the menu,
# and finds every guide and every recipe in it.
NAV = [
    ("Start here", [
        ("Getting started", "/", "compass"),
        ("Tutorial", "/tutorial", "graduation-cap"),
        ("With an AI agent", "/mockup", "pencil-ruler"),
        ("How it compares", "/compare", "scale"),
    ]),
    ("Guides", [
        guide("pages", "layout-template"),
        guide("state", "database"),
        guide("actions", "mouse-pointer-click"),
        guide("refresh", "refresh-cw"),
        guide("forms", "clipboard-list"),
        guide("lists", "table"),
        guide("database", "hard-drive"),
        guide("auth", "key-round"),
        guide("security", "shield-check"),
        guide("languages", "languages"),
        guide("charts", "chart-line"),
        guide("drag", "move"),
        guide("browser", "smartphone"),
        guide("javascript", "puzzle"),
        guide("testing", "flask-conical"),
        guide("deploy", "cloud-upload"),
        ("Growing an app", "/structure", "layers"),
    ]),
    (RECIPES_SECTION, [
        recipe("navbar-pages", "panels-top-left"),
        recipe("edit-dialog", "square-pen"),
        recipe("shared-live-list", "users"),
        recipe("password-login", "log-in"),
        recipe("json-route", "file-json"),
        recipe("existing-fastapi", "plug"),
    ]),
    ("Reference", [
        ("Components", "/components", "shapes"),
        ("Configuration", "/config", "settings"),
        ("Theme", "/theme", "palette"),
        ("Client expressions", "/expressions", "braces"),
        ("The bretzel package", "/cheatsheet", "package"),
    ]),
]

#: The menu read top to bottom: (label, address), what "Next" follows.
READING_ORDER = [(label, href) for _section, items in NAV for label, href, _icon in items]
