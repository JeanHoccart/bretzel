"""Where a component takes the focus — one declaration, three readers.

A component declares :attr:`Component.FOCUS_TARGET`; from it come

- ``autofocus=True`` (any component that declares it): the element
  carrying the id is stamped :data:`DATA_BZ_AUTOFOCUS`, and the runtime
  focuses the target when that element ENTERS the page (rules in
  ``$bz.helpers.autofocus``, ``helpers.js``);
- ``.focus()`` / ``.blur()`` (the fields, through :class:`FocusCommands`);
- ``keyshortcuts=``, whose ``aria-keyshortcuts`` lands on the target
  itself (``base/shortcuts.py``, through :func:`amend_focus_target`).

Before, each field wrote its selector inside its own ``focus()`` — eight
hand-written copies plus the six pickers' ``focus_selector=``, and four
fields had none at all. A selector moved in one render and not in its
``focus()`` failed silently: ``querySelector`` returns ``null``.

Why the buttons have ``autofocus=`` and not ``.focus()``
--------------------------------------------------------
``.focus()`` finds its element by ``id``, and a component exposing an
imperative method carries an ``id`` on EVERY render
(``Component._needs_identity``). A button has none today; giving one to
every button of every page to serve a method nobody calls is not worth
it. ``autofocus=`` needs no id: the marker sits on the element itself.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from functools import cache
from typing import Any, ClassVar

from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.nodes import amend_first, replace_first
from bretzel.core.escape import escape_js
from bretzel.core.tree import Element, Node
from bretzel.runtime.protocol import DATA_BZ_AUTOFOCUS
from bretzel.state.scopes.client import ClientAction


def _selectors(cls: type) -> str:
    return json.dumps(list(cls.FOCUS_TARGET or ()))


def accept_autofocus(component: Any, value: Any) -> bool:
    """``autofocus=`` checked at construction: a bool known on the server
    — a literal, or a server state's field (``autofocus=form.in_error``,
    a stamped bool) — on a component that has a place to put the focus.

    Not a CLIENT binding: the mark is decided at render, and a client
    value can change with no render at all."""
    if getattr(value, "_is_bound_bool", False):
        value = bool(value)
    if value is False or value is None:
        return False
    name = type(component).__name__
    if value is not True:
        raise ComponentUsageError(
            f"{name}(autofocus={value!r}): True or False, known on the "
            "server (a literal or a server state's field). The focus goes "
            "to the field when its mark appears; to give it from the "
            "browser, call the field's ``.focus()`` in a handler."
        )
    if type(component).FOCUS_TARGET is None:
        raise ComponentUsageError(
            f"{name}(autofocus=True): {name} declares no place to put the "
            "focus (``FOCUS_TARGET``). ``autofocus=`` goes on a field "
            "(``ui.input``, ``ui.select``…), on the group that holds the "
            "choices (``ui.radio_group``, ``ui.toggle_group``) or on a "
            "button — `bretzel describe` lists who accepts it."
        )
    return True


def stamp_autofocus(component: Any, node: Element) -> Element:
    """``node`` with the autofocus marker on the element carrying the
    component's id — the root when no element carries it.

    On the id, not the root: the ``<input>`` of an iconed field, not its
    frame. A morph pairs that element by id, so a field the zone merely
    redraws keeps its node and is not focused again (the runtime's
    "entered the page" is "a node it has not seen")."""
    return amend_own_element(component, node, {DATA_BZ_AUTOFOCUS: _selectors(type(component))})[0]


def amend_own_element(
    component: Any, node: Element, add: Mapping[str, Any], *, give_id: bool = False,
) -> tuple[Element, str | None]:
    """``node`` with ``add`` on the element carrying the component's id —
    the root when none does, given that id if ``give_id`` and it has none —
    and the id of the element amended. The element ``autofocus=`` and
    ``on_visible=`` both mark."""
    own = amend_first(node, carries_id(component.id), add)
    if own is not None:
        return own, component.id
    attrs = {"id": component.id, **node.attrs, **add} if give_id else {**node.attrs, **add}
    return Element(node.tag, attrs, node.children), attrs.get("id")


def carries_id(ident: str) -> Callable[[Element], bool]:
    """The match (:func:`~bretzel.components.base.nodes.amend_first`) of
    the element carrying ``ident``."""
    return lambda element: element.attrs.get("id") == ident


def amend_focus_target(component: Any, node: Node, add: Mapping[str, Any]) -> Element | None:
    """``node`` with ``add`` on the element the component acts with, its
    ``FOCUS_TARGET``, found as the runtime finds it (``resolveTarget``,
    ``helpers.js``): from the element carrying the id, or the root when
    none does; that element itself for ``()``, else the first element its
    selector matches. ``None`` when the render holds no such element.

    Read on the server for what must be IN the HTML (``keyshortcuts=``'s
    ``aria-keyshortcuts``). The first selector only: the next ones are the
    fallbacks a group's focus moves between with the selection, which a
    rendered attribute cannot follow (``shortcuts.accept_keyshortcuts``
    refuses those groups)."""
    sels = type(component).FOCUS_TARGET or ()
    match = css_match(sels[0]) if sels else (lambda element: True)
    own = replace_first(node, carries_id(component.id), lambda e: amend_first(e, match, add))
    return own if own is not None else amend_first(node, match, add)


#: One part of a compound selector — a tag, ``[attr]``, ``[attr=value]``,
#: ``:not(…)``: what the first selector of a ``FOCUS_TARGET`` writes.
_PART = re.compile(
    r"(?P<tag>[a-z][a-z0-9-]*)|\[(?P<attr>[a-z-]+)(?:=(?P<value>[^\]]+))?\]"
    r"|:not\((?P<neg>[^()]+)\)"
)


def _present(value: Any) -> bool:
    return value is not None and value is not False


def _attr_text(value: Any) -> str:
    return "true" if value is True else str(value)


@cache
def css_match(selector: str) -> Callable[[Element], bool]:
    """``selector`` as a test on a rendered :class:`Element`: the compound
    selectors ``FOCUS_TARGET`` writes, without combinators. Anything else
    raises, so a new selector is taught here instead of matching nothing."""
    tests: list[Callable[[Element], bool]] = []
    pos = 0
    while pos < len(selector):
        m = _PART.match(selector, pos)
        if m is None or (m.group("tag") and pos):
            raise ComponentUsageError(
                f"FOCUS_TARGET {selector!r}: css_match (base/focus.py) does not read "
                "this selector — teach it there, or write the selector it reads."
            )
        pos = m.end()
        if (tag := m.group("tag")) is not None:
            tests.append(lambda e, tag=tag: e.tag == tag)
        elif (name := m.group("attr")) is not None:
            want = m.group("value")
            if want is None:
                tests.append(lambda e, name=name: _present(e.attrs.get(name)))
            else:
                tests.append(lambda e, name=name, want=want: _present(e.attrs.get(name))
                             and _attr_text(e.attrs.get(name)) == want)
        else:
            inner = css_match(m.group("neg"))
            tests.append(lambda e, inner=inner: not inner(e))
    return lambda element: all(test(element) for test in tests)


class FocusCommands:
    """``.focus()`` / ``.blur()`` read from ``FOCUS_TARGET``.

    Mixed into the fields (before :class:`Component` in the bases).
    ``.blur()`` blurs whatever has the focus INSIDE the component — a
    toggle group's second button, a date range's end field — not the
    target, which may not be the focused one.
    """

    FOCUS_TARGET: ClassVar[tuple[str, ...] | None] = ()
    id: str

    def focus(self) -> ClientAction:
        return ClientAction(
            f"$bz.helpers.focusIn('{escape_js(self.id)}', {_selectors(type(self))})")

    def blur(self) -> ClientAction:
        return ClientAction(f"$bz.helpers.blurIn('{escape_js(self.id)}')")
