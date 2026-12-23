"""What each parameter does, in a sentence, read where it is declared.

The sentence lives in the docstring of the class or function that takes
the parameter, in an ``Args:`` section — the Google style, the one editors
show on hover::

    class Badge(Component):
        \"\"\"A short label beside a title or in a table cell.

        Args:
            label: The text of the badge.
            dot: Draws a small dot before the text.
        \"\"\"

A parameter a component inherits is described once, on the class that
declares it: the lookup walks the MRO and the nearest description wins.
Five names mean the same thing on every component, so they are described
here once (:func:`shared_doc`), and a component whose parameter differs
says so in its own ``Args:``. The universal keyword arguments every
component takes (``RESERVED_KWARGS``) have theirs in ``UNIVERSAL_DOCS``.

``tests/consistency/test_every_parameter_says_what_it_does.py`` keeps the
two in step: every parameter of every ``ui.*`` has its sentence, and an
``Args:`` entry names a parameter that exists.
"""

from __future__ import annotations

import inspect
import re
from functools import cache

from bretzel.components.base import SIZE_SCALE

ARGS_HEADING = "Args:"

_ENTRY = re.compile(r"^\*{0,2}(?P<name>\w+)(?: \([^)]*\))?:(?: (?P<text>.*))?$")


def split_args(doc: str | None) -> tuple[str | None, dict[str, str]]:
    """Separate a docstring's ``Args:`` section from the rest of its prose.

    Returns the prose without the section, and each parameter's sentence
    joined on one line. A docstring without the section comes back as is.
    """
    if not doc:
        return doc, {}
    lines = doc.splitlines()
    start = next((i for i, line in enumerate(lines) if line == ARGS_HEADING), None)
    if start is None:
        return doc, {}

    entries: dict[str, list[str]] = {}
    current: str | None = None
    indent: int | None = None
    end = len(lines)
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if not line.strip():
            continue
        depth = len(line) - len(line.lstrip())
        if depth == 0:
            end = index
            break
        if indent is None:
            indent = depth
        entry = _ENTRY.match(line.strip()) if depth == indent else None
        if entry:
            current = entry["name"]
            entries[current] = [entry["text"] or ""]
        elif current is not None:
            entries[current].append(line.strip())

    before = "\n".join(lines[:start]).rstrip()
    after = "\n".join(lines[end:]).strip()
    prose = "\n\n".join(part for part in (before, after) if part) or None
    return prose, {name: " ".join(words).strip() for name, words in entries.items()}


def class_args(cls: type) -> dict[str, str]:
    """The ``Args:`` of ``cls`` and of its bases, the nearest first."""
    found: dict[str, str] = {}
    for klass in cls.__mro__:
        for name, text in own_args(klass).items():
            found.setdefault(name, text)
    return found


@cache
def own_args(cls: type) -> dict[str, str]:
    """The ``Args:`` written on ``cls`` itself, not inherited. Shared: read
    it, never change it."""
    own = cls.__dict__.get("__doc__")
    return split_args(inspect.cleandoc(own))[1] if isinstance(own, str) else {}


def shared_doc(
    name: str, *, variants: tuple[str, ...] = (), sizes: tuple[str, ...] = (),
) -> str | None:
    """The sentence of a parameter that means the same on every component.

    ``variant`` and ``size`` list the values the component's theme has,
    so a component without such a table describes them itself.
    """
    if name.startswith("on_"):
        event = name.removeprefix("on_").replace("_", " ")
        return (
            f"What runs on {event}: a Python function on the server, a client "
            "action in the browser, or a list of them."
        )
    if name == "variant" and variants:
        return f"The style: {', '.join(variants)}."
    if name == "size" and sizes:
        ordered = [s for s in SIZE_SCALE if s in sizes]
        ordered += sorted(set(sizes) - set(ordered))
        return f"The size: {', '.join(ordered)}."
    if name == "color":
        return (
            "A color of the theme, such as primary, success, warning, error "
            "or info; `Theme(palette=…)` adds your own."
        )
    if name == "disabled":
        return "Greys it out; it takes no input until it is enabled again."
    return None


#: What each universal keyword argument does, one sentence each — the
#: section every component's card points to.
UNIVERSAL_DOCS: dict[str, str] = {
    "classes": (
        "Tailwind classes added to the component's outer element; written as a string or "
        "list, they win over the theme's where they clash, and a `ClientState` field "
        "changes them live."
    ),
    "style": (
        'Inline CSS added to the outer element\'s `style`, such as `style="max-width: 40rem"`; '
        "a string, or a `ClientState` field that changes it live."
    ),
    "slots": (
        'Tailwind classes for the named parts of the component, as a dict such as '
        '`{"label": "font-bold"}`; `"root"` is the outer element, and an unknown part '
        "name is refused."
    ),
    "key": (
        "A stable identity for a repeated component, such as a row's id, so it keeps its "
        "focus and open or closed state when the list is redrawn or reordered."
    ),
    "id": (
        "Sets the component's HTML `id` instead of the one Bretzel generates, for example "
        'to link to it with `href="#prices"` or to find it in a test.'
    ),
    "tag": (
        'The HTML element the component renders as, such as `tag="section"` or '
        '`tag="nav"` instead of a `div`; components whose element is fixed, like a field '
        "or a heading, refuse it."
    ),
    "attrs": (
        'Extra HTML attributes as a dict, such as `{"data-testid": "save"}`, put on the '
        "component's element; attributes that would run JavaScript, like `onclick`, are "
        "refused."
    ),
    "visible": (
        "Whether the component shows: a false value leaves it out of the page, and a "
        "`ClientState` field such as `visible=state.open` shows or hides it in the browser."
    ),
    "tooltip": (
        "Text shown in a small bubble when the pointer rests on the component or it gets "
        "keyboard focus; a string, a component, or a `ClientState` field that updates it."
    ),
    "debounce": (
        "Milliseconds to wait, after the last event, before calling the Python functions in "
        "its `on_…` arguments, as in `debounce=300` on a search box's `on_input`; client "
        "actions are not delayed."
    ),
    "throttle": (
        "Calls the Python functions in its `on_…` arguments at most once per this many "
        "milliseconds: the first event goes at once, later ones in that window are dropped."
    ),
    "outlet": (
        "On a link (a component with `href=`), the `@layout` function whose `ui.outlet()` "
        "the click fills; without it, nested layouts are redrawn from the outermost one."
    ),
    "loading": (
        "`loading=False` turns off the busy look (a progress cursor, a spinner on buttons) "
        "that it and everything inside it show while their request takes over 200 ms."
    ),
    "autofocus": (
        "`autofocus=True` puts the keyboard focus on the component (its field, its button) "
        "when it first appears on the page; a bool known on the server, not a `ClientState` "
        "field."
    ),
    "keyshortcuts": (
        'Keys that act on the component from anywhere on the page, written like '
        '`"Control+K Meta+K"` or `"Escape"`: a field takes the focus, anything else is '
        "clicked."
    ),
    "on_visible": (
        "What runs each time the component comes into view: a Python function, a client "
        "action, or a list of them, such as one that loads a list's next rows."
    ),
}
