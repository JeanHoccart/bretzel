"""Finding an element the way a person does: by what it says.

A person clicks « Ajouter », types into the field labelled « Titre »,
ticks « Urgent ». So does the visitor: a button answers to its visible
text or its ``aria-label``, a field to its label (``aria-labelledby``,
``<label for>``, a ``<label>`` around it, ``aria-label``) or its
placeholder. Matching is exact, whitespace collapsed — a near miss is
named in the error, never taken.

Two refusals, both written to be acted on:

- nothing answers → :class:`NoMatchError`, with every name the page
  offers for that gesture and the closest ones first;
- several answer → :class:`AmbiguousMatchError`, with each candidate and
  the ``within=`` (an id around it alone) that picks it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from bretzel.testing._dom import (
    Element,
    input_type,
    is_hidden,
    is_hidden_input,
    normalise,
    select,
    shown_elements,
    visible_text,
)
from bretzel.testing._errors import AmbiguousMatchError, NoMatchError, VisitorError
from bretzel.testing._page import ON_CLICK

_CLICK_ROLES = frozenset({
    "button", "link", "menuitem", "menuitemcheckbox", "menuitemradio", "tab",
    "option", "switch", "checkbox", "radio", "treeitem",
})
_PRESSED_INPUTS = frozenset({"submit", "button", "reset", "image", "checkbox", "radio"})
_NOT_TYPED_INPUTS = frozenset({"hidden", "submit", "button", "reset", "image", "checkbox", "radio", "file"})
_LIST_CAP = 30


def trigger_events(el: Element) -> list[tuple[str, str]]:
    """``hx-trigger`` as ``(event, from_id)`` pairs: filters (``[…]``) and
    timing modifiers dropped, ``from:#id`` kept."""
    out = []
    for part in el.attrs.get("hx-trigger", "").split(","):
        words = part.split()
        if not words:
            continue
        event = words[0].split("[", 1)[0]
        source = next((w[len("from:#"):] for w in words[1:] if w.startswith("from:#")), "")
        out.append((event, source))
    return out


def posts_on(el: Element, *events: str) -> bool:
    """Whether ``el`` posts an action on one of ``events`` fired on itself."""
    return "hx-post" in el.attrs and any(e in events and not src for e, src in trigger_events(el))


def is_clickable(el: Element) -> bool:
    tag, attrs = el.tag, el.attrs
    if tag in ("button", "summary") or (tag == "a" and "href" in attrs):
        return True
    if tag == "input" and input_type(el) in _PRESSED_INPUTS:
        return True
    if attrs.get("role") in _CLICK_ROLES:
        return True
    return posts_on(el, "click") or ON_CLICK in attrs


def is_typed_field(el: Element) -> bool:
    if el.tag == "input":
        return input_type(el) not in _NOT_TYPED_INPUTS
    return el.tag == "textarea" or el.attrs.get("role") == "textbox" \
        or el.attrs.get("contenteditable", "false") != "false"


def is_toggle(el: Element) -> bool:
    if el.tag == "input" and input_type(el) in ("checkbox", "radio"):
        return True
    return el.attrs.get("role") in ("checkbox", "switch", "radio")


def is_chooser(el: Element) -> bool:
    return el.tag == "select" or el.attrs.get("role") in ("combobox", "listbox", "radiogroup")


class Lookup:
    """A page read once for the questions naming asks of it: an element by
    id, the ``<label for=>`` of an id, what points at an id by
    ``aria-labelledby``. One walk per gesture instead of one per candidate."""

    def __init__(self, root: Element) -> None:
        self.root = root
        self._ids: dict[str, Element] = {}
        self._labels: dict[str, list[Element]] = {}
        self._labelled: dict[str, Element] = {}
        for el in root.iter():
            if el.id:
                self._ids.setdefault(el.id, el)
            if el.tag == "label" and el.attrs.get("for"):
                self._labels.setdefault(el.attrs["for"], []).append(el)
            for target in el.attrs.get("aria-labelledby", "").split():
                self._labelled.setdefault(target, el)

    def find_id(self, element_id: str) -> Element | None:
        return self._ids.get(element_id)

    def labels_for(self, element_id: str) -> list[Element]:
        return self._labels.get(element_id, [])

    def labelled_by(self, element_id: str) -> Element | None:
        """The first element ``aria-labelledby`` names ``element_id``."""
        return self._labelled.get(element_id)


def _labelled_by(el: Element, look: Lookup) -> str:
    ids = el.attrs.get("aria-labelledby", "").split()
    parts = [normalise(found.raw_text()) for i in ids if (found := look.find_id(i)) is not None]
    return " ".join(p for p in parts if p)


def label_names(el: Element, look: Lookup) -> list[str]:
    """The names a control answers to through its labels."""
    names = [_labelled_by(el, look), normalise(el.attrs.get("aria-label", ""))]
    if el.id:
        names += [normalise(visible_text(lab)) for lab in look.labels_for(el.id)]
    names += [normalise(visible_text(a)) for a in el.ancestors() if a.tag == "label"][:1]
    return [n for n in dict.fromkeys(names) if n]


def click_names(el: Element, look: Lookup) -> list[str]:
    """The name a clickable answers to: ``aria-label``, else its text."""
    name = (normalise(el.attrs.get("aria-label", "")) or _labelled_by(el, look)
            or normalise(visible_text(el)))
    if name:
        return [name]
    if el.tag == "input":
        if is_toggle(el):
            return label_names(el, look)
        if el.attrs.get("value"):
            return [normalise(el.attrs["value"])]
    title = normalise(el.attrs.get("title", ""))
    return [title] if title else []


@dataclass(frozen=True)
class Gesture:
    """What a gesture looks for, and how it says so in a message."""

    verb: str                    # "click", "fill", …
    noun: str                    # "to click", "field to fill", …
    accepts: Callable[[Element], bool]
    names: Callable[[Element, Lookup], list[str]]
    hint: str                    # how this gesture's elements get a name


def _field_names(el: Element, look: Lookup) -> list[str]:
    names = label_names(el, look)
    placeholder = normalise(el.attrs.get("placeholder", ""))
    return [*names, placeholder] if placeholder and placeholder not in names else names


CLICK = Gesture("click", "to click", is_clickable, click_names,
        "A clickable answers to its aria-label, else its visible text (exact, spaces collapsed).")
FILL = Gesture("fill", "field to fill", is_typed_field, _field_names,
       "A field answers to its label (ui.form_field(label=...), aria-label) or its placeholder.")
CHECK = Gesture("check", "box or switch to check", is_toggle, label_names,
        "A box or a switch answers to its label (its text, ui.form_field(label=...), aria-label).")
SELECT = Gesture("select", "list to choose from", is_chooser, label_names,
         "A list answers to its label (ui.form_field(label=...), aria-label).")


def scope_of(doc: Element, within: str | None, where: str) -> Element:
    """The element ``within=`` designates — exactly one, visible."""
    if within is None:
        return doc
    found = [el for el in select(doc, within) if not is_hidden(el)]
    if len(found) == 1:
        return found[0]
    if not found:
        raise NoMatchError(f"within={within!r} designates nothing visible on {where}.")
    raise AmbiguousMatchError(
        f"within={within!r} designates {len(found)} elements on {where}: "
        + ", ".join(el.describe() for el in found[:5])
        + ". Give an id-based selector (within=\"#the-id\")."
    )


def candidates(gesture: Gesture, look: Lookup, scope: Element) -> list[tuple[Element, list[str]]]:
    """Every visible element under ``scope`` the gesture can act on, with its names."""
    out = []
    for el in shown_elements(scope):
        if el.tag == "#document" or not gesture.accepts(el):
            continue
        names = gesture.names(el, look)
        if names:
            out.append((el, names))
    return out


def labelled_control(label: Element, look: Lookup) -> Element | None:
    """The control a ``<label>`` names: ``for=``, the field inside it, or
    the element that points back at it by ``aria-labelledby``."""
    if label.attrs.get("for"):
        return look.find_id(label.attrs["for"])
    inside = [el for el in label.iter() if el is not label and el.tag in ("input", "select", "textarea")
              and not is_hidden_input(el)]
    if inside:
        return inside[0]
    return look.labelled_by(label.id) if label.id else None


def _one_per_control(found: list[tuple[Element, list[str]]], look: Lookup) -> list[tuple[Element, list[str]]]:
    """Drop what doubles another hit: a candidate holding another (a row
    around its own button), a ``<label>`` whose control is a hit too."""
    els = [el for el, _ in found]
    return [(el, names) for el, names in found
            if not any(other is not el and el.contains(other) for other in els)
            and not (el.tag == "label" and labelled_control(el, look) in els)]


def separating_id(el: Element, others: list[Element]) -> str | None:
    """The widest id around ``el`` (itself included) that holds none of
    ``others``: the form or the zone it sits in, which the next gestures
    on that part of the page can reuse."""
    found = None
    for a in el.ancestors():
        if any(a.contains(o) for o in others if o is not el):
            break
        if a.id:
            found = a.id
    return found


def locate(gesture: Gesture, doc: Element, name: str, *, within: str | None, where: str) -> Element:
    """The one element named ``name`` the gesture acts on, or a refusal."""
    scope = scope_of(doc, within, where)
    look = Lookup(doc)
    every = candidates(gesture, look, scope)
    wanted = normalise(name)
    hits = _one_per_control([(el, names) for el, names in every if wanted in names], look)
    if len(hits) == 1:
        return hits[0][0]
    place = where + (f" within {within!r}" if within else "")
    if not hits:
        raise NoMatchError(_nothing_named(gesture, wanted, every, place))
    els = [el for el, _ in hits]
    lines = []
    for el in els:
        pick = separating_id(el, els)
        lines.append(f"  - {el.describe()}  ->  within=\"#{pick}\"" if pick
                     else f"  - {el.describe()}  (no id around it alone: give it id= in the app)")
    raise AmbiguousMatchError(
        f"{len(els)} elements {gesture.noun} answer to {wanted!r} on {place}:\n"
        + "\n".join(lines)
        + f"\nPass within= to say which: v.{gesture.verb}({wanted!r}, ..., within=\"#...\")."
    )


def _nothing_named(gesture: Gesture, wanted: str, every: list[tuple[Element, list[str]]], place: str) -> str:
    offered = list(dict.fromkeys(n for _, names in every for n in names))
    low = wanted.lower()
    close = [n for n in offered if n.lower() == low or low in n.lower() or n.lower() in low]
    lines = [f"Nothing {gesture.noun} answers to {wanted!r} on {place}."]
    if close:
        lines.append("Closest names: " + ", ".join(repr(n) for n in close[:5]) + ".")
    if offered:
        shown = offered[:_LIST_CAP]
        more = f"\n  ... and {len(offered) - len(shown)} more" if len(offered) > len(shown) else ""
        lines.append(f"What there is {gesture.noun} here:\n"
                     + "\n".join(f"  - {n!r}" for n in shown) + more)
    else:
        lines.append(f"There is nothing {gesture.noun} here at all.")
    lines.append(gesture.hint)
    return "\n".join(lines)




def _option_value(option: Element, native: bool) -> str:
    if native:
        return option.attrs.get("value", normalise(option.raw_text()))
    return option.attrs.get("data-bz-value", option.attrs.get("value", ""))


def _option_text(option: Element, look: Lookup) -> str:
    if option.tag == "input":
        return " ".join(label_names(option, look))
    return normalise(option.raw_text())


def option_of(chooser: Element, label: str) -> tuple[Element, str]:
    """The option of ``chooser`` whose text is ``label``, and its value."""
    wanted = normalise(label)
    native = chooser.tag == "select"
    options = select(chooser, "option" if native else "[role=option], input[type=radio]")
    look = Lookup(chooser)
    named = [(o, _option_text(o, look)) for o in options]
    hits = [o for o, text in named if text == wanted]
    if len(hits) == 1:
        return hits[0], _option_value(hits[0], native)
    if not hits:
        raise NoMatchError(
            f"{chooser.describe()} has no option {wanted!r}. Its options: "
            + ", ".join(repr(t) for _, t in named[:_LIST_CAP]) + "."
        )
    raise VisitorError(f"{chooser.describe()} has {len(hits)} options named {wanted!r}.")
