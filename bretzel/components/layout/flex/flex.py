"""``Flex`` — generic CSS-flex container (Archetype 2).

The component is intentionally light : it owns the *axis-agnostic* API
(direction / align / justify / gap / wrap) ; the convenience subclasses
(:class:`VStack`, :class:`HStack`) bake one direction in and expose a
smaller surface for the most common cases.

``direction`` and ``gap`` are **graded** props, so they take the same
``{breakpoint: value}`` dict as :class:`Grid`'s ``cols`` ::

    ui.flex(direction={"base": "col", "md": "row"}, gap={"base": "sm", "md": "lg"})

which is THE canonical "side by side on desktop, stacked on mobile".
``align`` / ``justify`` / ``wrap`` stay scalar — they are not graded, and
a second way to express a binary choice would duplicate ``Screen``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    ComponentUsageError,
    reactive_prop,
    responsive_classes,
)
from bretzel.components.layout.flex.theme import FLEX_THEME
from bretzel.core.tree import Element

# Props whose value may be a ``{breakpoint: value}`` dict. Graded only :
# more than two useful steps. Cf. ``base/responsive.py``.
RESPONSIVE_PROPS = frozenset({"direction", "gap"})



class Flex(Component):
    """A box that lays its children out in a row or a column.

    Children are added via the ordinary ``with`` block ; layout props
    map 1-to-1 onto Tailwind utilities through the theme dict.

    Args:
        direction: ``row`` (the default), ``col``, ``row-reverse`` or
            ``col-reverse``, or a dict by screen width such as
            ``{"base": "col", "md": "row"}``.
        align: How the children line up across the flow: ``start``,
            ``center``, ``end``, ``stretch`` (the default) or ``baseline``.
        justify: How the children spread along the flow: ``start`` (the
            default), ``center``, ``end``, ``between``, ``around`` or
            ``evenly``.
        gap: The space between children: ``none``, ``xs``, ``sm``, ``md``
            (the default), ``lg`` or ``xl``, or a dict by screen width.
        wrap: Lets the children wrap onto a new line when they do not fit.
    """

    THEME: ClassVar[dict[str, Any]] = FLEX_THEME
    THEME_KEY: ClassVar[str] = "flex"
    # Inherited by VStack / HStack via MRO.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()

    #: Prop → theme group, for the family's five props.
    #:
    #: Written once and READ by the render, rather than repeated in every
    #: place that needs it. What made it necessary: ``ui.pane`` and
    #: ``ui.viewport`` each have their own ``THEME``, self-sufficient by
    #: the repository's convention — so a group forgotten in one of the
    #: copies renders the empty string, and the prop becomes a DEAD kwarg
    #: on that component only. No error, no trace: it is exactly the
    #: repository's dominant failure mode.
    #:
    #: The ``test_a_flex_family_declares_every_table`` gate reads this
    #: table and requires the group in every theme of the family, unless
    #: the prop is in ``SEALED_PROPS`` (``ui.pane`` seals ``wrap``).
    THEME_TABLES: ClassVar[dict[str, str]] = {
        "direction": "directions",
        "align": "alignments",
        "justify": "justifies",
        "gap": "gaps",
        "wrap": "wrap",
    }

    #: ``grow=`` is retired. It sized the CHILDREN
    #: (``*:grow *:basis-64``) while every reader — Tailwind, Reflex,
    #: Flutter, SwiftUI — reads "grow" as "this element grows": three
    #: apps wrote ``vstack(grow=True)`` meaning the column, and got a
    #: column at its content's width. Each former use has its place.
    REFUSED_PROPS: ClassVar[dict[str, str]] = {
        "grow": (
            "it was removed — it sized the CHILDREN, not this box. For this "
            "box to take the free space: `classes=\"flex-1\"` (on the child, "
            "as everywhere). For fields that share a line and wrap below a "
            "width: `ui.grid(min_col=\"16rem\")`. For equal shares: "
            "`classes=\"flex-1\"` on each child. To push what follows to the "
            "end of the line: `ui.spacer()`."
        ),
    }

    #: The tables ``RESPONSIVE_PROPS`` goes through — so those whose
    #: classes can come out prefixed (``md:flex-row``, ``md:gap-6``),
    #: which the safelist must cover.
    #:
    #: Derived from ``THEME_TABLES``, and sorted so the order does not
    #: depend on a ``frozenset``'s.
    #: ⚠️ ``map`` and not a generator: in a CLASS BODY, a comprehension
    #: opens its own scope and does not see the class's names there —
    #: ``THEME_TABLES`` would raise a ``NameError``. ``map``'s arguments,
    #: for their part, are evaluated in the class's scope.
    RESPONSIVE_THEME_KEYS: ClassVar[tuple[str, ...]] = tuple(
        sorted(map(THEME_TABLES.__getitem__, RESPONSIVE_PROPS))
    )
    #: The SAME list, seen as prop names — it is the one the base layer
    #: reads to refuse a step dict elsewhere. The module owns it (the
    #: render uses it at line 308); the class exposes it.
    RESPONSIVE_PROPS: ClassVar[frozenset[str]] = RESPONSIVE_PROPS

    # Pure layout cosmetic props — kept off the DOM via emit_attr=False.
    # ``direction`` / ``gap`` are ``Any`` because they also take a
    # breakpoint dict ; the scalar-only ones keep their narrow annotation.
    direction: Any = reactive_prop(default="row", emit_attr=False)
    align: str = reactive_prop(default="stretch", emit_attr=False)
    justify: str = reactive_prop(default="start", emit_attr=False)
    gap: Any = reactive_prop(default="md", emit_attr=False)
    wrap: bool = reactive_prop(default=False, emit_attr=False)

    def __init__(
        self,
        *,
        direction: str | dict | None = None,
        align: str | None = None,
        justify: str | None = None,
        gap: str | dict | None = None,
        wrap: bool | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive ``None`` kwargs
        # (keeps the descriptor's default). Load-bearing case:
        # VStack/HStack do NOT pass ``direction`` → it arrives ``None``
        # here → the base layer drops it → their CLASS default (``col`` /
        # ``row``) wins.
        super().__init__(
            direction=direction,
            align=align,
            justify=justify,
            gap=gap,
            wrap=wrap,
            **kwargs,
        )
        # ⚠️ These props refuse an out-of-table value — validated HERE and
        # not at render, so the raise has the caller's frame. One mechanism
        # for one class of error. With a
        # ``table.get(value, "")``, ``align="stretchy"`` would render an
        # EMPTY class, with no error, no warning, and perfectly valid
        # HTML: the dead kwarg.
        for prop in ("direction", "align", "justify", "gap"):
            value = self._reactive_values.get(prop)
            if value:
                self._table_class(prop, value, self._table_of(prop))

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        cls_string = self._compose_classes()
        attrs = self.emit_attrs()
        if cls_string:
            attrs = {**attrs, "class": cls_string}
        return Element(
            tag=self._tag,
            attrs=attrs,
            children=self._render_children(),
        )

    # ── Class composition ──────────────────────────────────────────────

    def _table_of(self, prop: str) -> dict[str, str]:
        """``prop``'s theme table, user override included.

        ``__init__`` validates and ``_compose_classes`` resolves, and the
        two must look at exactly the same table — otherwise a
        ``Theme(components=…)`` would make validation pass and render
        something else.
        """
        return self._resolved_theme().get(self.THEME_TABLES[prop], {})

    @staticmethod
    def _table_class(prop: str, value: Any, table: dict[str, str]) -> str:
        """``prop``'s class, or a raise that NAMES the values.

        A breakpoint dict is validated step by step: it is each entry's
        VALUE that must be in the table, not the key (which is a
        breakpoint name, ``responsive_classes``'s responsibility).
        """
        if isinstance(value, dict):
            for breakpoint_value in value.values():
                Flex._table_class(prop, breakpoint_value, table)
            return ""
        entry = table.get(value)
        if entry is None:
            accepted = ", ".join(repr(k) for k in table)
            raise ComponentUsageError(
                f"{prop}={value!r} is not a known value. Accepted "
                f"values: {accepted}.\n"
                f"  Without this refusal, the call would render an EMPTY "
                f"class — valid HTML, no error, and the property simply "
                f"absent. For a value outside the table, write it at the "
                f"call site with ``classes=``."
            )
        return entry

    def _compose_classes(self) -> str:
        """Five props, five theme groups (``THEME_TABLES``) — all too
        axis-specific for the base layer's variant/size path. We pull the
        theme and the user classes through the base layer's helpers, and
        apply Flex's own lookups in between.

        Four go through the loop; ``wrap`` is a boolean (its group is a
        string, not a table).
        """
        theme = self._resolved_theme()
        parts: list[str] = []

        root = theme.get("slots", {}).get("root")
        if root:
            parts.append(root)

        for prop in ("direction", "align", "justify", "gap"):
            table_key = self.THEME_TABLES[prop]
            value = self._reactive_values.get(prop)
            if not value:
                continue
            table = theme.get(table_key, {})
            if prop in RESPONSIVE_PROPS:
                # ``_t=table`` binds this iteration's table — a bare closure
                # would read the loop variable after it moved on.
                entry = responsive_classes(value, lambda v, _t=table: _t.get(v, ""))
            else:
                # No refusal here: the base layer already did it at
                # construction, with the component's name in addition.
                entry = table.get(value, "")
            if entry:
                parts.append(entry)

        if self._reactive_values.get("wrap"):
            wrap_class = theme.get(self.THEME_TABLES["wrap"])
            if wrap_class:
                parts.append(wrap_class)

        # User classes set by the ``_apply_universal_modifiers`` wrap on
        # the real root — do not re-append here (a "X X" duplicate,
        # inherited by VStack/HStack). Guarded by
        # test_no_manual_user_class_append.py.

        return " ".join(p for p in parts if p).strip()
