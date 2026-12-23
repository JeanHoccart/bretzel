"""``Text`` — typographic primitive.

Polymorphic over the underlying HTML tag (``span`` by default) so the
same component covers paragraphs, labels, captions, helper text, etc.
without dragging variant-bloat.

Rich text is composed, not written as markup: without a text, a
``with`` block takes inline children, and the modifiers apply to the
whole line::

    with ui.text(size="sm"):
        ui.text("Invoice for ")
        ui.mark("Dupont")
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component, ComponentUsageError, reactive_prop
from bretzel.components.base.theme_values import _ui_name_for_error
from bretzel.components.primitives.text.theme import TEXT_THEME
from bretzel.core import in_a_line
from bretzel.core.tree import Element, TextNode
from bretzel.state.scopes.client import ClientBinding


class Text(Component):
    """A run of text, with its own size, weight, color or alignment.

    Pass the text as a positional argument or via ``text=``. Without
    one, a ``with`` block composes the line from inline children
    (``ui.text``, ``ui.mark``, ``ui.link``, ``ui.icon``…): the modifiers
    apply to the whole, and a child that renders a block is refused.
    A text AND a ``with`` block is refused too. Tag defaults to
    ``span`` so the element drops cleanly inside another flow ; switch
    to ``"p"`` for paragraphs, ``"label"`` for form labels, etc.

    Args:
        text: The text, or a component; without it, a ``with`` block builds
            the line from inline pieces such as ``ui.mark``.
        size: The text size, ``xs`` to ``6xl``; without it, the size of the
            text around it.
        weight: ``normal``, ``medium``, ``semibold`` or ``bold``; without it,
            the weight of the text around it.
        align: ``left``, ``center``, ``right`` or ``justify``; it also makes
            the text a full-width block, so the alignment shows.
        italic: Sets the text in italics.
        decoration: ``underline``, ``line-through`` or ``none``.
        truncate: Keeps the text on one line and cuts it with an ellipsis
            when it does not fit.
    """

    THEME: ClassVar[dict[str, Any]] = TEXT_THEME
    THEME_KEY: ClassVar[str] = "text"
    DEFAULT_TAG: ClassVar[str] = "span"
    # Curated reactive surface — only the text text. Visual axes
    # (size / weight / color / align / italic / decoration / truncate)
    # are design-time. ``text`` is the first positional arg.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()

    # All default to ``None`` so a bare ``ui.text("hi")`` carries only the
    # slot's base classes ; modifiers appear only when opted in. All cosmetic
    # (consumed by ``_compose_classes``) → ``emit_attr=False`` keeps them off
    # the DOM.
    size: str | None = reactive_prop(default=None, emit_attr=False)
    weight: str | None = reactive_prop(default=None, emit_attr=False)
    align: str | None = reactive_prop(default=None, emit_attr=False)
    italic: bool | None = reactive_prop(default=None, emit_attr=False)
    decoration: str | None = reactive_prop(default=None, emit_attr=False)
    truncate: bool | None = reactive_prop(default=None, emit_attr=False)
    color: str | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        text: str | Component | ClientBinding | None = None,
        *,
        size: str | None = None,
        weight: str | None = None,
        align: str | None = None,
        italic: bool | None = None,
        decoration: str | None = None,
        truncate: bool | None = None,
        color: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            size=size,
            weight=weight,
            align=align,
            italic=italic,
            decoration=decoration,
            truncate=truncate,
            color=color,
            **kwargs,
        )
        # Static strings, ClientBindings, ClientExpressions and Components all
        # pass through verbatim — ``render()`` decides how to emit each shape.
        # We skip ``text or ""`` because ``ClientBinding.__bool__``
        # raises (it would freeze a reactive value at server-render time).
        self._has_text = text is not None
        self._text = "" if text is None else text

    def __enter__(self) -> Text:
        if self._has_text:
            raise ComponentUsageError(
                "ui.text() got a text AND a `with` block: the line is one or "
                "the other. Write `ui.text(\"Invoice for Dupont\")`, or drop "
                "the text and compose: `with ui.text(): ui.text(\"Invoice "
                "for \"); ui.mark(\"Dupont\")`."
            )
        super().__enter__()
        return self

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        cls_string = self._compose_classes()
        attrs: dict[str, Any] = self.emit_attrs()
        # ``emit_attrs`` already drops ``None`` values so the modifier
        # props don't surface as bare HTML attrs ; only ``class`` needs
        # to be added explicitly.
        if cls_string:
            attrs = {**attrs, "class": cls_string}

        # Reactive text : emit ``bz-text`` (textContent effect), NOT
        # ``bz-attr:textContent``. Browsers lowercase HTML attributes
        # (``textContent`` → ``textcontent``), so setAttribute would create an
        # inert custom attr and leave the span visually empty. ``bz-text``
        # writes the property directly. ``ClientExpression`` IS a
        # ``ClientBinding`` subclass — the check below covers both, and
        # ``path_of`` resolves each to its full JS expression.
        if self._children:
            children: tuple[Any, ...] = self._render_inline_children()
        elif isinstance(self._text, ClientBinding):
            attrs = {**attrs, "bz-text": self.path_of(self._text)}
            children = ()
        elif isinstance(self._text, Component):
            # Universal contract : every text slot accepts a Component too.
            # The constructor already took it out of its parent
            # (``adopt_owned_arguments``): rendered here, it is rendered once.
            children = (self._text.render(),)
        else:
            children = (TextNode(str(self._text)),)

        return Element(tag=self._tag, attrs=attrs, children=children)

    def _render_inline_children(self) -> tuple[Any, ...]:
        """The children of a composed line, each one refused if it renders a block.

        A block (a ``<div>``, a ``<p>``, a list) inside a ``<span>`` is
        invalid markup, and inside a ``<p>`` the parser closes the
        paragraph before it: the line breaks in two and the next morph no
        longer matches the server's tree. What may sit in a line is HTML's
        phrasing content (``core.in_a_line``: a link is judged by what it holds).

        Judged on the RENDERED element, what the browser parses: a
        ``tooltip=`` on a word wraps it in an anchor that is inline
        because the word is. A child that renders no element
        (``visible=False``, ``ui.fragment``) adds nothing to judge.
        ``_render_one`` returns ``None`` only for a ``None`` child, so the
        nodes line up with the children that are not ``None``.
        """
        nodes = self._render_children()
        present = [child for child in self._children if child is not None]
        for child, node in zip(present, nodes, strict=True):
            if not (isinstance(child, Component) and isinstance(node, Element)):
                continue
            if in_a_line(node):
                continue
            tag = node.tag
            raise ComponentUsageError(
                f"ui.{_ui_name_for_error(child)}() renders a <{tag}> inside ui.text(): a "
                "line of text only holds inline content (text, mark, link, "
                "icon, badge…). Put the block beside the text, in a "
                "ui.vstack or ui.hstack, or give it an inline tag "
                "(`tag=\"span\"`)."
            )
        return nodes

    # ── Class composition ──────────────────────────────────────────────

    def _compose_classes(self) -> str:
        """Text has more axes than the default variant/size/modifiers
        pattern (weight, align, decoration, italic, truncate, color),
        so we don't reuse :py:meth:`Component.compose_class` directly —
        we still pull the theme + template-resolver from the base and
        apply Text's specific lookups on top.
        """
        theme = self._resolved_theme()
        parts: list[str] = []

        root = theme.get("slots", {}).get("root")
        if root:
            parts.append(root)

        for axis, prop in (
            ("sizes", "size"),
            ("weights", "weight"),
            ("alignments", "align"),
            ("decorations", "decoration"),
        ):
            value = self._reactive_values.get(prop)
            if value and value in theme.get(axis, {}):
                parts.append(theme[axis][value])

        # ``text-align`` only shows on a block-level box wider than its
        # text — on the default inline ``<span>`` (or as a flex item
        # that shrinks to text) it's a silent no-op, the text just
        # sits wherever the parent puts it. So when the caller opts into
        # an explicit alignment, promote the element to a full-width
        # block so the alignment is actually observable. ``block w-full``
        # is idempotent on a tag that's already block-level (``tag="p"``).
        align = self._reactive_values.get("align")
        if align and align in theme.get("alignments", {}):
            parts.append("block w-full")

        modifiers = theme.get("modifiers", {})
        if self._reactive_values.get("italic"):
            parts.append(modifiers.get("italic", "italic"))
        if self._reactive_values.get("truncate"):
            parts.append(modifiers.get("truncate", "truncate"))

        color = self._reactive_values.get("color")
        if color:
            template = modifiers.get("color")
            if template:
                parts.append(template)

        # ``classes=`` set by the metaclass wrap — not here (duplicate).
        return " ".join(p for p in parts if p).strip()
