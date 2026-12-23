"""Growing an app: features that mark themselves, gathered by ``main``.

The table of markers resolves every symbol it names (:data:`MARQUEURS`)
before showing it, and the ``Feature`` kinds are read from
``FEATURE_KINDS`` through ``bretzel.server``, the layer's public door. A
renamed decorator shows as such on the page, and
``test_a_reference_chapter_names_real_symbols`` fails first.
"""

from __future__ import annotations

import importlib

from bretzel import page
from bretzel.server import FEATURE_KINDS
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose
from examples.docs.lib.blocks import table

PATH = "/structure"

#: What a feature may declare: the decorator's dotted path, the form one
#: writes, and what it sets.
#:
#: The order is the one in which they are met while building an app — the
#: views first, the machinery next.
MARQUEURS: tuple[tuple[str, str, str], ...] = (
    ("bretzel.page", '@page("/pricing")',
     'a page at an address'),
    ("bretzel.layout", "@layout",
     'a frame shared by pages, named in their layout='),
    ("bretzel.error_page", "@error_page(404)",
     'what an error, such as a missing page, shows'),
    ("bretzel.download", '@download("/export.csv")',
     'an address that returns a file instead of a page'),
    ("bretzel.refreshable", "@refreshable",
     'a part of a page drawn again when its data changes'),
    ("bretzel.background", "@background",
     'work that runs after the answer is sent'),
    ("bretzel.idempotent", "@idempotent",
     'an action a double click must not run twice'),
    ("bretzel.auth.source", "@auth.source",
     'another way to tell who is calling, such as an API token'),
    ("bretzel.auth.door", "@auth.door(OIDC(...))",
     'sign-in with Google, Microsoft or another provider'),
)

#: The three that register on the app itself, written in ``main.py``.
APP_MARKERS: tuple[tuple[str, str, str], ...] = (
    ("bretzel.Bretzel.middleware", "@app.middleware", "code that runs on every request"),
    ("bretzel.Bretzel.startup", "@app.startup",
     "what the app opens before serving, such as a connection pool"),
    ("bretzel.Bretzel.shutdown", "@app.shutdown", "what it closes when it stops"),
)


def resolve(chemin: str) -> bool:
    """Does the symbol really exist?

    ⚠️ We import the longest importable prefix then descend by
    ``getattr``: ``bretzel.auth`` is a module, ``bretzel.page`` an
    attribute of the package, and cutting the path in two would fail on
    one or the other.
    """
    parts = chemin.split(".")
    objet = None
    reste = list(parts)
    for coupe in range(len(parts), 0, -1):
        try:
            objet = importlib.import_module(".".join(parts[:coupe]))
        except ImportError:
            continue
        reste = parts[coupe:]
        break
    if objet is None:
        return False
    for attribut in reste:
        if not hasattr(objet, attribut):
            return False
        objet = getattr(objet, attribut)
    return True


def marqueurs_table(markers: tuple[tuple[str, str, str], ...]) -> str:
    """The markers, as a table. Each one resolves, which
    ``test_a_marker_resolves_as_the_reader_writes_it`` checks."""
    return table(("You write", "It declares"),
                 ((f"`{forme}`", pose) for _chemin, forme, pose in markers))


#: What each ``kind=`` means, in the reader's words. The gate
#: ``test_a_reference_chapter_names_real_symbols`` holds it to
#: ``FEATURE_KINDS``.
KINDS: dict[str, str] = {
    "shell": "the frame around every page: the menu, the header",
    "layout": "a frame some pages name in their `layout=`",
    "page": "one or more pages",
    "error": "the page shown for an error, such as 404",
    "state": "a state class other features read",
    "data": "what is kept in the database, and how it is read and written",
    "logic": "plain functions, with no page and no state",
    "infra": "what talks to the outside: a database, a cache, another service",
    "facade": "the front of a group of features, which the others go through",
    "job": "work that runs on its own, on a schedule or in the background",
}


SKELETON = """myapp/
├── main.py          # Bretzel(...) and app.include(...)
└── features/
    ├── shell.py     # @layout: the menu around every page
    ├── orders.py    # @page("/orders")
    ├── customers.py # @page("/customers")
    └── errors.py    # @error_page(404)
"""

FEATURE = """# features/orders.py
from bretzel import page, ui
from myapp.features.shell import shell


@page("/orders", layout=shell, title="Orders")
def orders() -> None:
    ui.heading("Orders", level=1)
"""

MAIN = """# main.py
from bretzel import Bretzel
from myapp.features import customers, errors, orders

app = Bretzel(title="My app")
app.include(orders, customers, errors)
"""

AREA = """myapp/
├── main.py
└── billing/
    ├── __init__.py   # from myapp.billing.quotes import quotes_page …
    ├── quotes.py     # @page("/quotes")
    └── invoices.py   # @page("/invoices")
"""

CONTRACT = """# features/cart/feature.py
from bretzel import Feature
from .state import CartState
from .ui import cart_page

feature = Feature(
    name="cart",
    kind="page",
    provides=[CartState, cart_page],
    uses=["catalog_data", "money"],
)
"""


@page(PATH, layout=shell, title="Growing an app · Bretzel docs",
      description="How to split a Bretzel app into features: one module per screen, "
                  "a main.py that gathers them, and contracts once it grows.")
def structure_page() -> None:
    prose(f"""# Growing an app

A small app fits in one file. When it grows, split it into features: one
module per screen or per piece of logic, each one marking its own functions,
and a `main.py` that gathers them.

## One folder of features

```text
{SKELETON}```

A decorator such as `@page` only marks the function. Pages are registered
when `main.py` calls `app.include`, so the order of imports never matters.

```python
{FEATURE}```

```python
{MAIN}```

The layout doesn't need including: each page names it in `layout=`. These docs
are built this way.

The imports start with `myapp.`, so run the app from the folder that holds
`myapp/`:

```bash
bretzel dev myapp.main:app
```

## One folder per area

Folders work too. `app.include` looks at the functions a module holds, so the
folder's `__init__.py` imports its pages and `main.py` includes the folder.

```text
{AREA}```

If `__init__.py` imports the modules (`from . import quotes`) instead of the
functions, `include` finds no page and the addresses answer 404, with no error
at startup. Then include the modules themselves:
`app.include(billing.quotes, billing.invoices)`.

## Everything a module can mark

Pages aren't the only thing. Each of these marks a function at the top of a
module, and `app.include` picks it up.

{marqueurs_table(MARQUEURS)}

Three more register on the app itself, in `main.py`:

{marqueurs_table(APP_MARKERS)}

## Saying what a feature uses

With many features, nothing stops one from quietly importing another. A
`Feature` says what a feature offers and which others it may use. The graph is
checked at startup: an unknown name, a cycle or two features with the same
name stop the app with an error.

```python
{CONTRACT}```

`kind=` says what the feature is, and `bretzel check --deep` holds it to what
the feature gives: a feature that gives a page is a `page`, and a `page` gives
at least one.

{table(("kind=", "The feature holds"), ((f"`{kind}`", KINDS[kind]) for kind in sorted(FEATURE_KINDS)))}

## Checking the structure

`bretzel check` reads the files. With `--deep` it also starts the app and
compares each feature's contract with what it really imports.

```bash
bretzel check .
bretzel check --deep myapp.main:app
```

""", PATH)
