"""A component at work on its own page, above the code that draws it.

The examples are the gallery's tiles (``examples/showcase/lib/tiles.py``): one
small use per component, already kept working there. The code shown is read
from the function that ran, with the names it needs from its module.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from collections.abc import Callable
from functools import lru_cache

from bretzel import ui
from examples.docs.lib.article import code_block
from examples.showcase.lib import tiles
from examples.showcase.lib.example import source_of

#: The parts of a component: the example of the whole shows them.
SHOWN_WITH = {
    "accordion_item": "accordion", "column": "table", "dropdown_item": "dropdown",
    "form_field": "form", "radio_group": "radio", "tab": "tabs", "tab_panel": "tabs",
    "toggle_button": "toggle-group", "tree_node": "tree",
}


def slug_of(name: str) -> str:
    """The gallery's name for ``ui.<name>``, or for the whole it is a part of."""
    return SHOWN_WITH.get(name, name.replace("_", "-"))


def example_of(name: str) -> Callable[[], object] | None:
    """The gallery's small example of ``ui.<name>``, when it has one."""
    return tiles.TILES.get(slug_of(name))


def drawing(fn: Callable[[], object]) -> str:
    """What a tile draws: a lambda's expression, or a function's body."""
    source = source_of(fn)
    if fn.__name__ == "<lambda>":
        return source.partition("lambda: ")[2].removesuffix(",")
    return textwrap.dedent(source.partition("\n")[2])


def needed(name: str) -> str:
    """The line, or the function, a tile takes from its module."""
    value = getattr(tiles, name)
    if inspect.isclass(value):
        return f"from {value.__module__} import {name}"
    if inspect.isfunction(value):
        return source_of(value)
    return f"{name} = {value!r}"


@lru_cache(maxsize=256)
def code_of(fn: Callable[[], object]) -> str:
    """The example as a reader would paste it into a page."""
    code = drawing(fn)
    used = dict.fromkeys(node.id for node in ast.walk(ast.parse(code))
                         if isinstance(node, ast.Name))
    return "\n\n".join([*(needed(name) for name in used
                          if name != "ui" and hasattr(tiles, name)), code])


def at_work(name: str) -> None:
    """The example, live, and its code under it."""
    fn = example_of(name)
    if fn is None:
        raise ValueError(f"ui.{name} has no example in the gallery's tiles")
    with ui.vstack(gap="none"):
        with ui.card(padding="lg", classes="rounded-b-none border-b-0"), \
                ui.vstack(gap="none", align="center", justify="center", classes="min-h-28"):
            fn()
        code_block(code_of(fn), "python", f"ui.{name}",
                   classes="[&>pre]:rounded-t-none")
