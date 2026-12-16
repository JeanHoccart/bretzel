"""``keyshortcuts=`` — a key that acts on a component, in the standard's words.

The name and the format are those of the HTML attribute
``aria-keyshortcuts``: shortcuts separated by spaces, each one modifiers
then a key joined by ``+`` — ``"Control+K Meta+K"``, ``"Escape"``,
``"Alt+Shift+ArrowUp"``. The key is a ``KeyboardEvent.key`` value (one
character, or a name such as ``Escape``), with ``Space`` and ``Plus``
for the two characters the format reserves.

What the component renders is the attribute itself, on the element that
acts: its ``FOCUS_TARGET`` (``base/focus.py``), so the ``<input>`` of an
iconed field and not its frame. The runtime keeps one listener for the
document (``shortcuts.js``): on a match, a field takes the focus and
selects its content, anything else is clicked.

A value off the format is refused at construction, and so is a component
with no element that acts (no ``FOCUS_TARGET``), or whose element moves
with a selection the browser makes (a radio group, a toggle group): a
rendered attribute cannot follow it.
"""

from __future__ import annotations

from typing import Any

from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.focus import amend_focus_target
from bretzel.core.tree import Element, Node

#: The attribute ``keyshortcuts=`` renders.
ARIA_KEYSHORTCUTS = "aria-keyshortcuts"

#: The modifiers, as ``KeyboardEvent.key`` names them.
MODIFIERS = frozenset({"Control", "Meta", "Alt", "Shift"})

#: The named keys accepted besides one character — ``KeyboardEvent.key``
#: values, plus ``Space`` and ``Plus`` (the format's names for `` `` and
#: ``+``). Mirrored in ``shortcuts.js``, which maps those two back.
NAMED_KEYS = frozenset({
    "Escape", "Enter", "Tab", "Space", "Plus", "Backspace", "Delete",
    "Insert", "Home", "End", "PageUp", "PageDown",
    "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
    *(f"F{n}" for n in range(1, 13)),
})

#: The usual other spellings of each word the format uses.
_OTHER_SPELLINGS = {
    "Control": ("ctrl", "control"), "Meta": ("cmd", "command", "meta", "win", "super"),
    "Alt": ("option", "opt", "alt"), "Shift": ("shift",), "Escape": ("esc", "escape"),
    "Enter": ("return", "enter"), "Delete": ("del",), "ArrowUp": ("up",),
    "ArrowDown": ("down",), "ArrowLeft": ("left",), "ArrowRight": ("right",),
    "Space": ("space", "spacebar"), "Plus": ("plus",), "PageUp": ("pgup",),
    "PageDown": ("pgdn",),
}
_SPELLINGS = {other: word for word, others in _OTHER_SPELLINGS.items() for other in others}


def _fault(shortcut: str) -> str | None:
    """What is wrong with one shortcut, ``None`` when it is well formed."""
    *mods, key = shortcut.split("+")
    for part in (*mods, key):
        if not part:
            return "an empty part around a `+` (the key `+` is written `Plus`)"
        if (part not in MODIFIERS and part not in NAMED_KEYS and len(part) > 1
                and part.lower() in _SPELLINGS):
            return f"`{part}` is written `{_SPELLINGS[part.lower()]}`"
    for mod in mods:
        if mod not in MODIFIERS:
            return (f"`{mod}` before a `+` must be a modifier: "
                    f"{', '.join(sorted(MODIFIERS))}")
    if len(set(mods)) != len(mods):
        return "a modifier written twice"
    if key in MODIFIERS:
        return "it ends with a modifier — the key comes last"
    if len(key) != 1 and key not in NAMED_KEYS:
        return (f"`{key}` is neither one character nor a key name such as "
                "Escape, Enter, ArrowUp, F2, Space or Plus")
    return None


def accept_keyshortcuts(component: Any, value: Any) -> str | None:
    """``keyshortcuts=`` checked at construction; the value to render, or
    ``None`` when absent."""
    if value is None:
        return None
    name = type(component).__name__
    if not isinstance(value, str):
        raise ComponentUsageError(
            f"{name}(keyshortcuts={value!r}): a string known on the server, in "
            "the format of `aria-keyshortcuts` — \"Control+K Meta+K\", \"Escape\"."
        )
    shortcuts = value.split()
    if not shortcuts:
        raise ComponentUsageError(
            f"{name}(keyshortcuts=\"\"): no shortcut. Pass None for none, or "
            "shortcuts separated by spaces — \"Control+K Meta+K\"."
        )
    for shortcut in shortcuts:
        fault = _fault(shortcut)
        if fault:
            raise ComponentUsageError(
                f"{name}(keyshortcuts={value!r}): `{shortcut}` — {fault}. The "
                "format is `aria-keyshortcuts`': modifiers (Control, Meta, Alt, "
                "Shift) then one key, joined by `+`; several shortcuts are "
                "separated by spaces — \"Control+K Meta+K\", \"Escape\"."
            )
    target = type(component).FOCUS_TARGET
    if target is None:
        raise ComponentUsageError(
            f"{name}(keyshortcuts=…): {name} has no element that acts "
            "(``FOCUS_TARGET``). A shortcut goes on what it clicks or focuses: "
            "a button, a link, a field — `bretzel describe` lists who accepts it."
        )
    if len(target) > 1:
        raise ComponentUsageError(
            f"{name}(keyshortcuts=…): {name}'s element that acts is the choice "
            "the browser has selected, which a rendered attribute cannot "
            "follow. Put the shortcut on a button whose ``on_click=`` does "
            "what it should."
        )
    return " ".join(shortcuts)


def stamp_keyshortcuts(component: Any, node: Node) -> Element:
    """``node`` with ``aria-keyshortcuts`` on the element that acts — the
    component's focus target. Refused when the render holds none: the
    shortcut would land on nothing, in silence."""
    stamped = amend_focus_target(component, node, {ARIA_KEYSHORTCUTS: component._keyshortcuts})
    if stamped is None:
        name = type(component).__name__
        raise ComponentUsageError(
            f"{name}(keyshortcuts=…): this {name} renders no element that acts "
            f"({type(component).FOCUS_TARGET!r}), so the shortcut would do "
            "nothing. Put it on a button or a field."
        )
    return stamped

