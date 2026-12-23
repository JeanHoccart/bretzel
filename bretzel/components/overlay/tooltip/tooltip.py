"""``Tooltip`` — text panel shown on hover / focus of a wrapped trigger.

Usage as a context manager wrapping the trigger ::

    with ui.tooltip("Reclaim 30% of your quota"):
        ui.button("Free up space", on_click=...)

The panel is the page's ONE ``#bz-tip`` (:func:`tooltip_host`), under
``<body>`` — no ancestor's ``overflow-hidden`` (accordion body clip,
sticky page header, table cell, …) can clip it — and ``tip.js``
shows it for the trigger hovered or focused. Positioning rides
``$bz.helpers.floating`` (``position: fixed`` ; its side, the
opposite, then the others ; both axes clamped), so the panel follows
the trigger across scrolls and reflows.

Works on hover AND keyboard focus so the affordance is keyboard-
accessible. The panel is ``pointer-events-none`` so it never
intercepts clicks meant for the trigger or siblings underneath.
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop, stamp_display_none
from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.overlay_wiring import (
    FLOATING_POSITIONS,
    fit_wrapper_class,
)
from bretzel.components.overlay.tooltip.theme import TOOLTIP_THEME
from bretzel.core import in_a_line
from bretzel.core.tree import Element, FragmentNode, Node
from bretzel.state.scopes.client import ClientBinding
from bretzel.theme.bridges import bridge_class

#: What a person operates: the controls a screen reader announces by
#: role AND name, and that a test finds by ``get_by_role(role, name=…)``.
#: Not ``input`` / ``select`` / ``textarea``: a field is named by its label
#: or placeholder, and an ``aria-label`` would override its ``<label>``.
_CONTROL_TAGS = frozenset({"button", "a", "summary"})
_CONTROL_ROLES = frozenset({
    "button", "link", "tab", "menuitem", "menuitemcheckbox", "menuitemradio",
    "option", "switch", "checkbox", "radio", "treeitem",
})
_NAMING_ATTRS = ("aria-label", "aria-labelledby", "title", "bz-text")


def _says_something(node: Node) -> bool:
    """Whether ``node`` carries a name: text, or an attribute that names."""
    if isinstance(node, Element):
        if any(str(node.attrs.get(a) or "").strip() for a in _NAMING_ATTRS):
            return True
        return any(_says_something(c) for c in node.children)
    if isinstance(node, FragmentNode):
        return any(_says_something(c) for c in node.children)
    return bool(str(getattr(node, "content", "") or "").strip())


def name_from_tooltip(node: Element, tooltip: Any) -> Element:
    """A control with nothing to read takes its ``tooltip=`` as its name.

    An icon-only button, tab or toggle has no accessible name: a screen
    reader says "button", and ``get_by_role("tab", name="Drafts")`` finds
    nothing. Its ``tooltip=`` already says in full what it is for — but a
    tooltip is a hover, not a label. So when the wrapped root is a control
    and says nothing (no text, no ``aria-label`` / ``aria-labelledby`` /
    ``title``), the tooltip's text becomes its ``aria-label``. Here, in the
    tooltip that wraps it — ``tooltip=`` and ``with ui.tooltip(…)`` alike —
    rather than in each control: ``ui.icon_button`` did it alone,
    ``ui.tab`` did not.

    Only a string: a ``tooltip=ui.text(...)`` is rich content, and
    flattening a tree into a label would produce a sentence nobody wrote.
    """
    if not isinstance(tooltip, str) or not tooltip.strip():
        return node
    role = str(node.attrs.get("role") or "")
    if node.tag not in _CONTROL_TAGS and role not in _CONTROL_ROLES:
        return node
    if _says_something(node):
        return node
    return Element(node.tag, {**node.attrs, "aria-label": tooltip.strip()}, node.children)


#: What ``disabled`` takes out of the tab order — the same as a native
#: ``disabled`` reaches. A link or a ``summary`` has no ``disabled``.
_DISABLABLE_TAGS = frozenset({"button", "input", "select", "textarea"})


def focus_for_a_disabled_control(children: list[Node]) -> dict[str, str]:
    """The wrapper's focus when a disabled control is among ``children``.

    ``disabled`` takes a control out of the tab order: its tooltip — often
    the reason it is disabled — would exist for the mouse only. The
    tooltip's own wrapper then takes the focus instead (``tabindex="0"``):
    the keyboard reaches the explanation, and the control stays what it is
    — natively disabled, styled as such by every theme, inert without
    anything to add. A ``disabled`` that follows a binding
    (``bz-attr:disabled``) gives the wrapper a ``tabindex`` that follows
    it too: once the control is enabled again, it is the one in the tab
    order, and the wrapper leaves it.
    """
    controls = [c for c in children if isinstance(c, Element) and c.tag in _DISABLABLE_TAGS]
    bound = [str(c.attrs["bz-attr:disabled"]) for c in controls
             if c.attrs.get("bz-attr:disabled")]
    if bound:
        either = " || ".join(f"({expr})" for expr in bound)
        return {"bz-attr:tabindex": f"({either}) ? '0' : null"}
    if any(c.attrs.get("disabled") for c in controls):
        return {"tabindex": "0"}
    return {}


class Tooltip(Component):
    """A short text that appears beside an element on hover or keyboard
    focus.

    Args:
        text: The text in the bubble; a component for richer content, or a
            ``ClientState`` field that it follows live.
        position: The side of the element it appears on: ``auto`` (the
            default, the side with the most room), ``top``, ``bottom``,
            ``left`` or ``right``.
        delay: Milliseconds between a hover or focus and the bubble starting to
            fade in, 225 by default; ``0`` shows it at once.
        color: The bubble's color, a color of the theme such as ``error``
            or ``info``. Without it, the dark neutral ``text``.
        disabled: Keeps the bubble from showing; a ``ClientState`` field or
            an expression such as ``~ui_state.hints`` switches it live.
    """

    THEME: ClassVar[dict[str, Any]] = TOOLTIP_THEME
    THEME_KEY: ClassVar[str] = "tooltip"
    #: Retired names, refused with the new one (``attrs.split_kwargs``).
    RENAMED_PROPS: ClassVar[dict[str, str]] = {
        "enabled": "write ``disabled=`` with the opposite value — "
                   "``enabled=x`` is ``disabled=~x`` for a binding, "
                   "``disabled=not x`` for a literal.",
    }
    # hints, dynamic descriptions). Position/delay/color are
    # design-time. The text is passed as the first positional arg.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("disabled",)

    # Default ``auto`` = best-fit : ``$bz.helpers.floating`` picks the
    # roomiest side that fits (preference bottom → top → right → left)
    # and the arrow follows via ``data-side``. Apps can still pin a side
    # per-tooltip (``position="right"`` for a sidebar rail item that must
    # open away from the rail, etc.) — the pinned side then flips to its
    # opposite only when it lacks room.
    position: str = reactive_prop(default="auto", emit_attr=False, steps=FLOATING_POSITIONS)
    #: The TOTAL budget, from hover to readable text. That is the
    #: number that is felt — not the delay alone.
    #:
    #: The tooltip is the family's ONLY member to pay two waits that ADD
    #: UP: this delay, THEN the enter fade. Writing the whole budget in
    #: ``delay`` would overshoot it by the fade, and a hover that takes
    #: half a second to answer reads as a failure, not as an anti-trigger
    #: guard.
    REVEAL_BUDGET_MS: ClassVar[int] = 300

    #: The fade's duration, mirroring the theme's ``duration-75``.
    #: ⚠️ The two MUST stay in agreement — the budget is split between
    #: them, so changing the class without changing this number would
    #: lengthen the total in silence. Guarded by
    #: ``test_the_tooltip_budget_matches_its_fade``.
    FADE_MS: ClassVar[int] = 75

    #: What we wait BEFORE starting to paint: the budget minus the
    #: fade. Derived, never copied — it is the subtraction done in one's
    #: head that re-drifts.
    DEFAULT_DELAY_MS: ClassVar[int] = REVEAL_BUDGET_MS - FADE_MS

    delay: int = reactive_prop(default=DEFAULT_DELAY_MS, emit_attr=False)
    # ``color="text"`` = neutral dark default ; any theme color works
    # (semantic info/success/warning/error or palette primary/muted/...).
    color: str = reactive_prop(default="text", emit_attr=False)
    # The colour paints the panel only: the root wraps the trigger, which
    # keeps its own (cf. ``base/theme_values.root_color_bridge``).
    _COLOR_ON_ROOT: ClassVar[bool] = False

    def __init__(
        self,
        text: str | Component | ClientBinding | None = None,
        *,
        position: str | None = None,
        delay: int | None = None,
        color: str | None = None,
        disabled: bool | ClientBinding | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            position=position,
            delay=delay,
            color=color,
            **kwargs,
        )
        # ``disabled`` keeps hover/focus from revealing the panel (R4 of
        # the API rules).
        # ``None`` (default) → always on. Accepts a literal ``bool``, a
        # binding of a ``ClientState`` field or an expression composed
        # from one (``~ui_state.hints``). Evaluated at hover against the
        # trigger (``$el``).
        #
        # ⚠️ A plain ``str`` is refused, by the rule « a string given to a
        # component is data » (test_a_string_is_never_code): code says it
        # is code.
        if isinstance(disabled, str):
            raise ComponentUsageError(
                f"ui.tooltip(disabled={disabled!r}): a string is data, not code. "
                f"A client condition is a binding of a ClientState field, or an "
                f"expression composed from one: ``disabled=~ui_state.hints``."
            )
        self._disabled: bool | ClientBinding | None = disabled
        # The wrapper's element follows its trigger unless the caller chose
        # one: decided at render, once the trigger is drawn.
        self._tag_given = "tag" in kwargs
        # ``text`` accepts a literal string, a ``ClientBinding`` (reactive
        # panel content), or a Component. ``ClientBinding.__bool__``
        # RAISES, so the ``or ""`` is reserved for the non-binding case.
        adopted = text
        if isinstance(adopted, (ClientBinding, Component)):
            self._text: str | ClientBinding | Component = adopted
        else:
            self._text = adopted or ""

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        """The wrapper around the trigger, and what it says — nothing more.

        A client scope, four listeners and a teleported panel per tooltip
        would be a heavy way to say « Edit ». The panel is the page's ONE
        ``#bz-tip`` (:func:`tooltip_host`, rendered by the page pipeline
        with the app's merged theme) and ``tip.js`` shows it: the wrapper
        carries the text and the settings that differ from the default, as
        ``data-bz-tip*`` attributes.
        """
        theme = self._resolved_theme()
        slots = theme.get("slots", {})

        children = list(self._render_children())
        attrs = self.emit_attrs()
        # Fill, hug, or hug and shrink with the trigger: shared with
        # Popover / Dropdown. ``classes=`` set by the metaclass wrap — not
        # here (duplicate).
        attrs["class"] = fit_wrapper_class(slots.get("root", ""), self._children, children)
        attrs["data-bz-tip-root"] = ""

        # A trigger in a line of text (a word, a link, a badge) gets an
        # inline anchor: a ``<div>`` inside a ``<p>`` is invalid markup,
        # the parser closes the paragraph before it. The class keeps the
        # box the same (``inline-flex``) whichever element carries it.
        in_line = bool(children) and all(in_a_line(c) for c in children)
        tag = "span" if in_line and not self._tag_given else self._tag
        # The app's own ``tabindex`` (``attrs=``) wins, as on ``ui.card``.
        if "tabindex" not in attrs:
            attrs.update(focus_for_a_disabled_control(children))
        text = self._text
        if isinstance(text, Component):
            # Rich content: rendered here, inert until the runtime clones
            # it into the panel at show time.
            rendered = self.emit_text_slot(text)
            children.append(Element(
                tag="template",
                attrs={"data-bz-tip-content": ""},
                children=(rendered,) if rendered is not None else (),
            ))
        elif isinstance(text, ClientBinding):
            # A bound text: the attribute follows the store, and the
            # runtime follows the attribute while the panel shows.
            attrs["bz-attr:data-bz-tip"] = self.path_of(text)
        else:
            attrs["data-bz-tip"] = str(text or "")
            children = [
                name_from_tooltip(c, text) if isinstance(c, Element) else c
                for c in children
            ]

        position = self._reactive_values.get("position") or "auto"
        if position != "auto":
            attrs["data-bz-tip-position"] = position
        # ``is None``, not ``or``: ``delay=0`` means "at once", and ``0 or
        # DEFAULT`` turned it back into the default.
        raw_delay = self._reactive_values.get("delay")
        delay = self.DEFAULT_DELAY_MS if raw_delay is None else int(raw_delay)
        if delay != self.DEFAULT_DELAY_MS:
            attrs["data-bz-tip-delay"] = str(delay)
        color = self._reactive_values.get("color") or "text"
        if color != "text":
            attrs["data-bz-tip-color"] = color
        # ``slots={"panel": …}`` on ONE tooltip: the shared panel wears it
        # for that show only — the escape hatch stays open.
        extra = _extra_classes(slots.get("panel", ""), _host_slots().get("panel", ""))
        if extra:
            attrs["data-bz-tip-class"] = extra
        off = self._off_expr()
        if off is not None:
            attrs["data-bz-tip-off"] = off

        return Element(tag=tag, attrs=attrs, children=tuple(children))

    def _off_expr(self) -> str | None:
        """``disabled`` as the JS expression the runtime reads at HOVER time
        (``$el`` = the trigger), or ``None`` when it is never off.

        A :class:`ClientBinding` reads the store path, a
        ``ClientExpression`` its expression, verbatim — a DOM or
        media-query guard, which must be re-read on every hover and never
        frozen at mount (the bug of 2026-07, when it rode a ``bz-data``
        field).
        """
        disabled = self._disabled
        if disabled is None:
            return None
        if isinstance(disabled, ClientBinding):
            # ``path_of`` already unifies the ClientBinding /
            # ClientExpression resolution (the latter is a subclass and
            # must NOT get a second ``$bz.state.`` prefix).
            return self.path_of(disabled)
        # ⚠️ A SERVER-BACKED value is not a ``bool`` in the ``isinstance``
        # sense: ``ServerState`` stamps it as a ``_BoundBool``, an ``int``
        # subclass. Emitting ``str()`` of it would write the PYTHON literal
        # ``True`` into JavaScript — a ``ReferenceError`` on the first
        # hover. Hence the truthiness.
        return "true" if disabled else None


def _host_slots() -> dict[str, str]:
    """The tooltip theme's slots, merged with the app's override when a
    render context is active — what the shared panel wears."""
    from bretzel.render.context import maybe_current_context

    theme = TOOLTIP_THEME
    ctx = maybe_current_context()
    getter = getattr(getattr(getattr(ctx, "app", None), "theme", None), "merged_component_theme", None)
    if callable(getter):
        theme = getter("tooltip", TOOLTIP_THEME)
    return theme.get("slots", {})


def _extra_classes(own: str, shared: str) -> str:
    """The classes ONE tooltip's panel adds to the shared one."""
    base = set(shared.split())
    return " ".join(c for c in own.split() if c not in base)


def tooltip_host() -> Element:
    """The page's ONE tooltip panel, ``#bz-tip`` — shown by ``tip.js``.

    Rendered by the page pipeline, inside the render context, so it wears
    the app's MERGED tooltip theme: ``Theme(components={"tooltip": …})``
    reaches every tooltip of the page at once. ``fixed`` and not
    ``absolute``: it lives under ``<body>``, outside every clipping
    ancestor, and ``$bz.helpers.floating`` sets its coordinates. ``group``
    lets the arrow's ``group-data-[side=…]`` variants read the side that
    ``floating`` writes. Hidden until a trigger asks (no flash on load).
    """
    slots = _host_slots()
    panel_class = slots.get("panel", "").replace("absolute", "fixed") + " group"
    attrs: dict[str, Any] = {
        "id": "bz-tip",
        "role": "tooltip",
        "class": f"{panel_class} {bridge_class('text')}",
        "data-side": "bottom",
        # The reveal delay lives in Python (the budget is split with the
        # fade — ``REVEAL_BUDGET_MS``); a trigger overrides it on its own.
        "data-bz-tip-delay": str(Tooltip.DEFAULT_DELAY_MS),
    }
    stamp_display_none(attrs)
    return Element(tag="div", attrs=attrs, children=(
        Element(tag="span", attrs={"data-bz-tip-body": ""}, children=()),
        Element(tag="div", attrs={"class": slots.get("arrow", ""), "aria-hidden": "true"}, children=()),
    ))
