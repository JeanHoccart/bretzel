"""``Divider`` — horizontal or vertical separator with optional label.

Renders ``[line, label?, line]`` — a present label is flanked by two lines.
The line is a border, in the framework's border colour (cf. ``theme.py``).
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.primitives.divider.theme import DIVIDER_THEME
from bretzel.core.tree import Element
from bretzel.state.scopes.client import ClientBinding


class Divider(Component):
    """A thin line between sections, with an optional label in its middle.

    Args:
        label: A text in the middle of the line, between its two halves.
        orientation: ``horizontal`` (the default) or ``vertical``, for a line
            between the items of a row.
        gap: The space on each side of the line: ``none``, ``xs``, ``sm``
            (the default), ``md``, ``lg`` or ``xl``.
    """

    THEME: ClassVar[dict[str, Any]] = DIVIDER_THEME
    THEME_KEY: ClassVar[str] = "divider"
    IS_CONTAINER: ClassVar[bool] = False
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()

    orientation: str = reactive_prop(default="horizontal", emit_attr=False)
    color: str = reactive_prop(default="muted", emit_attr=False)
    #: The space on each side of the line — the steps of every ``gap``.
    gap: str = reactive_prop(default="sm", emit_attr=False,
                             steps=("none", "xs", "sm", "md", "lg", "xl"))

    def __init__(
        self,
        label: str | Component | ClientBinding | None = None,
        *,
        orientation: str | None = None,
        color: str | None = None,
        gap: str | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(orientation=orientation, color=color, gap=gap, **kwargs)
        self._label = label

    def render(self) -> Element:
        theme = self._resolved_theme()
        orientation = self._reactive_values.get("orientation") or "horizontal"
        color = self._reactive_values.get("color") or "muted"
        ovr = theme.get("orientations", {}).get(orientation, {})

        # Root : base slot + orientation override + ``text-{color}`` for
        # the label.
        # ``classes=`` set by the metaclass wrap — not here (duplicate).
        root_class = " ".join(
            p
            for p in (
                theme.get("slots", {}).get("root", ""),
                ovr.get("root", ""),
                theme.get("gaps", {}).get(orientation, {}).get(
                    self._reactive_values.get("gap") or "sm", ""),
            # The STEP: the root's bridge carries the colour.
                "text-(--bz-text)" if color else "",
            )
            if p
        )
        # The neutral divider draws the framework's border, the one of the
        # sidebar's edge and the card's outline; a coloured one, its
        # colour's resting border step. Same split as ``ui.empty_state``'s
        # icon box: ``muted`` is a resting grey, not a component colour.
        tint = "line_neutral" if color == "muted" else "line_tinted"
        line_class = " ".join(
            p
            for p in (
                theme.get("slots", {}).get("line", ""),
                ovr.get("line", ""),
                theme.get("slots", {}).get(tint, ""),
            )
            if p
        )

        line = Element(tag="div", attrs={"class": line_class}, children=())
        children: list[Any] = []
        has_label = self._label is not None and (
            not isinstance(self._label, str) or self._label != ""
        )
        if has_label:
            children.append(line)
            children.append(
                Element(
                    tag="span",
                    attrs={"class": theme.get("slots", {}).get("label", "")},
                    children=(self.emit_text_slot(self._label),),
                )
            )
            # Re-emit a fresh second line — Element is immutable so
            # we can't reuse the same instance as a sibling twice.
            children.append(
                Element(tag="div", attrs={"class": line_class}, children=())
            )
        else:
            children.append(line)

        attrs = self.emit_attrs()
        attrs["class"] = root_class
        # Accessibility : ``role="separator"`` so screen readers
        # announce the visual cue.
        attrs.setdefault("role", "separator")
        attrs.setdefault(
            "aria-orientation",
            "vertical" if orientation == "vertical" else "horizontal",
        )
        return Element(tag=self._tag, attrs=attrs, children=tuple(children))
