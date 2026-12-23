"""REFERENCE — Theme.

What the theme sets, in the order one uses it: the colors (roles and
hues), light and dark, the shapes and the stroke, the typography, a
component theme's structure, the two scopes of customisation, and a
component coming from another package.

The lists are read from the code when the page is drawn —
``SEMANTIC_COLOR_NAMES``, ``DEFAULT_PALETTE_NAMES``, ``SHAPE_SLOT_NAMES``,
``FONT_SLOT_NAMES``, and ``Theme``'s parameters from its signature — so
the page cannot name a color that does not exist, nor miss a parameter.
"""

from __future__ import annotations

import inspect

from bretzel import page
from bretzel.theme import (
    DEFAULT_PALETTE_NAMES,
    DEFAULT_SPACING,
    FONT_SLOT_NAMES,
    SEMANTIC_COLOR_NAMES,
    SHAPE_SLOT_NAMES,
    TEXT_SLOT_NAMES,
    Theme,
)
from examples.docs.features.shell import shell
from examples.docs.lib.article import prose
from examples.docs.lib.blocks import names, table

PATH = "/theme"

#: What ``Theme(...)`` accepts, read from its signature. The page's table
#: is built from this tuple: a parameter added to the builder appears
#: here without anybody touching this file, and a parameter removed
#: disappears instead of lying.
THEME_PARAMS: tuple[str, ...] = tuple(inspect.signature(Theme).parameters)

#: Each parameter's sentence, shown in a Markdown table cell. Written by hand — a signature says the name and the
#: type, never what it is for. The gate
#: ``test_the_theme_chapter_covers_every_theme_parameter`` checks that
#: both lists coincide in both directions.
ROLES: dict[str, str] = {
    "semantic": f"The {len(SEMANTIC_COLOR_NAMES)} color roles: primary, error, "
                "surface… Change primary and the whole app follows.",
    "semantic_dark": "The same roles in dark mode. A color you give in "
                     "semantic= and not here stays the same in dark mode.",
    "palette": "The named, fixed shades (green, sky…), with a ui- prefix so "
               "they don't collide with Tailwind's.",
    "palette_dark": "The same shades in dark mode.",
    "components": "The theme of one component: its slots, variants, sizes and "
                  "modifiers. Merged with Bretzel's.",
    "fonts": f"The {len(FONT_SLOT_NAMES)} font families "
             f"({', '.join(FONT_SLOT_NAMES)}).",
    "spacing": "The spacing step: one length for everything, or three: field "
               "(the controls), box (the padding inside a card) and gap (the "
               "space between blocks). box and gap follow field unless given, "
               "so a page can tighten without shrinking its buttons. Default: "
               f"Tailwind's {DEFAULT_SPACING}.",
    "text": f"The {len(TEXT_SLOT_NAMES)} text sizes. The middle one is called "
            "base, not md, because md is a size= name.",
    "shape": f"The corner radius of each of the {len(SHAPE_SLOT_NAMES)} families "
             f"({', '.join(SHAPE_SLOT_NAMES)}).",
    "stroke": "The line width. One value: the two thicker steps are worked out "
              "from it (twice and four times).",
    "css": "A CSS file of your own, added as it is: where a @font-face or a "
           "@keyframes goes.",
    "scrollbar": 'The scrollbars\' width and colors, and when they show: '
                 '"hover" (the default) until the pointer is over the region or '
                 'it scrolls, "always" all the time.',
    "icons": "The default icon set, its style and its size.",
    "base": "The theme you start from. None starts from nothing, and then all "
            f"{len(SEMANTIC_COLOR_NAMES)} roles are yours to give.",
}


def roles_table() -> str:
    """Each role in the shipped theme, light and dark, read from the palette
    rather than told: the page cannot name a role that does not exist."""
    palette = Theme().get_palette()
    rows = []
    for name in SEMANTIC_COLOR_NAMES:
        light = palette.resolve(name, mode="light").bg_hex
        dark = palette.resolve(name, mode="dark").bg_hex
        rows.append((f"`{name}`", f"`{light}`", f"`{dark}`" if dark != light else "the same"))
    return table(("Role", "Light", "Dark"), rows)


BADGE_EXCERPT = """# bretzel/components/feedback/badge/theme.py, shortened
BADGE_THEME = {
    "slots": {
        "root": "inline-flex w-fit items-center gap-1 rounded-selector …",
        "label": "truncate",
        "close": "shrink-0 inline-flex items-center justify-center …",
    },
    "variants": {
        "soft": {"root": "bg-(--bz-bg) text-(--bz-text)", "close": "…"},
        "solid": {"root": "bg-(--bz-solid) text-(--bz-on-solid)", "close": "…"},
        "outline": {"root": "border-(--bz-solid) text-(--bz-text) …", "close": "…"},
    },
    "sizes": {
        "xs": {"root": "px-1.5 py-0 text-xs h-4", "close": "h-3 w-3", …},
        …
    },
}
"""


@page(PATH, layout=shell, title="Theme · Bretzel docs",
      description="Theme a Bretzel app from one Theme object: colors, shapes, "
                  "stroke and typography, compiled to Tailwind v4 with no Node.js.")
def theme_page() -> None:
    roles = names(SEMANTIC_COLOR_NAMES)
    shades = names(DEFAULT_PALETTE_NAMES)
    shapes = names(SHAPE_SLOT_NAMES)
    fonts = names(FONT_SLOT_NAMES)
    prose(f"""# Theme

The theme sets how the app looks: colors, corner radii, line width, fonts and
spacing. Underneath it's Tailwind v4, compiled by a small Rust program, so
there's no Node.js involved.

## What you can set

It's one object, `Theme(...)`. Pass only what you change; everything else
keeps Bretzel's defaults.

```python
app = Bretzel(theme=Theme(semantic={{"primary": "#27754a"}}))
```

{table(("Parameter", "What it sets"), ((f"`{name}`", ROLES[name]) for name in THEME_PARAMS))}

## Your own classes

Components are drawn with Tailwind v4 classes. Any component takes
`classes=` for your own, and yours come last, so they win.

```python
ui.button("Pay", classes="rounded-full px-8 shadow-lg")
ui.card(classes="border-2 border-dashed")
```

Write each class whole. `f"bg-{{shade}}-500"` works in dev, where the browser
compiles the page as it is, and disappears in production, where the compiler
only finds whole class names in your files.

## Color roles

{len(SEMANTIC_COLOR_NAMES)} roles, given to a component with `color=`: {roles}.
They follow the theme: change `primary` and the whole app follows. Each role
comes with a text color for what sits on it, worked out by contrast, so it
stays readable in light and in dark.

```python
ui.button("OK", color="primary")
ui.alert("Failed", color="error")
```

## Light and dark

Bretzel's theme gives some roles a dark value and keeps the others:

{roles_table()}

A color you give in `semantic=` stays the same in dark mode, unless you also
give one in `semantic_dark=`. It's only needed when the light value doesn't
work on a dark page, like a dark green:

```python
Theme(
    semantic={{"primary": "#14532d"}},
    semantic_dark={{"primary": "#4ade80"}},
)
```

The person picks the mode, or follows their system. A button can set it, and
the page reads it like any client state:

```python
from bretzel import ColorScheme

ui.button("Dark", on_click=ColorScheme.set("dark"))
ui.badge("Dark mode", visible=ColorScheme().mode == "dark")
```

The mode is applied before anything is drawn, so a dark page doesn't flash
white while it loads.

## Fixed colors

{len(DEFAULT_PALETTE_NAMES)} named colors that don't change with the theme:
{shades}. Give one with `color=`, or write its class with a `ui-` prefix, which
keeps them apart from Tailwind's own `bg-green-500`:

```python
ui.badge("New", color="green")
ui.badge("New", classes="bg-ui-green text-ui-green-foreground")
```

## Shapes and stroke

Corner radii are set per family, not per component: {shapes}. `box` for what
contains, `field` for a control you aim at, `selector` for a small mark or a
nested control. An unknown family stops the app at startup, with a message
naming the valid ones.

```python
Theme(
    shape={{"box": "1rem", "field": "0.5rem"}},
    stroke="1.5px",   # the thicker lines are worked out from it
)
```

## Typography

`fonts=` names the family for each of the {len(FONT_SLOT_NAMES)} slots
({fonts}), and `css=` carries the `@font-face` that loads it.

```python
Theme(
    fonts={{"sans": "Inter, ui-sans-serif, system-ui, sans-serif"}},
    css=Path("app/identity.css"),   # @font-face, keyframes
)
```

Bretzel doesn't download fonts or link to a font service. Serve the font files
from your `static_dir=` like your other files: no visitor's address is sent to
anyone else.

## Inside a component theme

A component's theme is one dict: its pieces (`slots`, `root` first), then its
`variants` and `sizes`, and on some components `modifiers`, flags that can be
on together (a table's `clickable` rows). The class of a piece is put together
in that order: the slot, the variant, the size, then each modifier that is on.

```python
{BADGE_EXCERPT}```

`bretzel describe badge` prints a component's slots, variants and sizes.

## For the whole app, or for one component

The app's theme replaces the entry it names; `classes=` or `slots=` on one
component adds to it.

```python
from bretzel.theme import Theme

# The whole app: every button. An entry given here replaces
# Bretzel's; the entries you don't give are kept.
app = Bretzel(theme=Theme(
    semantic={{"primary": "#27754a"}},
    components={{"button": {{"sizes": {{"md": "h-11 px-5 text-sm gap-2"}}}}}},
))

# One button: the classes are added to its piece.
ui.button("Just this one", slots={{"root": "rounded-2xl"}})
```

## A component from another package

A library can publish its components so they're themed like Bretzel's own.
Otherwise the only way to style them would be `classes=` at every call, with
no dark mode.

```toml
# the library's pyproject.toml
[project.entry-points."bretzel.scan_roots"]
my-components = "my_components"     # read my files for classes

[project.entry-points."bretzel.components"]
my-components = "my_components"     # load my code
```

The app that installs it then themes it like any other:
`Theme(components={{"gauge": {{"slots": {{"root": "…"}}}}}})`. A name that
clashes with one of Bretzel's components stops the app at startup.
""", PATH)
