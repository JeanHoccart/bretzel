"""``Carousel`` — snapping scroll through a series of contents.

Usage ::

    with ui.carousel(autoplay=5) as hero:
        ui.image(src="/a.jpg")
        ui.image(src="/b.jpg")

    with ui.carousel(value=state.slide, per_view={"base": 1, "md": 3}):
        for p in ui.each(products):
            ui.card(p.name)

**Every direct child is a slide.** Unlike ``Tabs``, there is only one
kind of child: so there is nothing to tell apart, so nothing to declare.
The decisive benefit is that it composes with ``ui.each`` without a line
of ceremony — the number-one use case. A slide with several elements is
made with a ``ui.vstack``, as everywhere else.

**The engine is CSS scroll-snap**, not a driven ``translateX``. The touch
swipe with inertia, the wheel, the keyboard and the snapping are the
browser's; the runtime only goes to an index and reads the index back
from the position (``$bz.carousel.scope``,
``components/layout/carousel/carousel.js``). That is what makes a responsive
``per_view`` free: the JS knows no breakpoint, it MEASURES what CSS
decided.

**The controls are not props.** They are derived, because rendering them
unconditionally would be wrong in two real cases:

- nothing at all when there is nowhere to go (``len(slides) <=
  per_view``) — and it does happen for real, the content coming from
  data (a single-item list);
- the dots only where ``per_view == 1``. A dot says "there are N slides,
  you are at the k-th"; with 3 slides visible out of 12 it has no
  referent any more. With a responsive ``per_view``, they come out in
  ``md:hidden`` — the decision stays in CSS.

The arrows **show only under a mouse or on keyboard focus**: laid over
the slides, they would hide their edges, and a touch screen swipes. They
**disable themselves at the edges** by
reading the browser's real geometry (``scrollLeft`` vs ``scrollWidth -
clientWidth``), so without the slightest breakpoint computation in Python
or JS.

One accepted asymmetry: **the arrows stop, the autoplay loops.** An arrow
disabled at the end teaches there is nothing left; an automatic rotation
that stops is no longer a rotation.

``autoplay`` carries the activation AND the cadence in a single prop
(``autoplay=5`` → every 5 s, ``None`` → off): two props would make the
absurd state "off but timed" representable. It reuses ``$bz._tick``
(``helpers.js``), the morph-idempotent timer already written for
``ui.interval`` — so the autoplay adds no timer to the runtime. At the
user's first gesture it stops FOR GOOD: no resumption after a delay (a
content that starts moving again while you are reading it is the
number-one a11y complaint about carousels), and no pause on hover (it
does not exist on a coarse pointer).

Imperative API : ``.set(i)`` / ``.next()`` / ``.prev()`` — same family,
same names and same index semantics as :class:`Stepper`. Two components
driven alike are remembered once.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    ComponentUsageError,
    reactive_prop,
)
from bretzel.components.base.commands import IndexCommands
from bretzel.components.base.field_wiring import (
    coerce_index,
    hidden_carrier_attrs,
    relocate_handlers,
)
from bretzel.components.base.responsive import (
    BASE_KEYS,
    responsive_classes,
)
from bretzel.components.base.scope_wiring import bool_attr, scope_literal
from bretzel.components.layout.carousel.theme import (
    CAROUSEL_THEME,
    DOTS_HIDDEN,
    PER_VIEW,
    _slide_basis,
)
from bretzel.components.primitives.icon import Icon
from bretzel.core.tree import Element, Node
from bretzel.render import text
from bretzel.render.fusion import _flatten_fragments
from bretzel.state.scopes.client import ClientAction


def _per_view_class(value: Any, table: dict[str, str]) -> str:
    """One ``per_view`` value → a slide's width class.

    ``N`` → the theme's ``per_view`` table (``1`` → ``basis-full``, ``N``
    → the width that fits N slides AND their gaps, cf.
    ``theme._slide_basis``). A string passes verbatim (the raw Tailwind
    escape hatch, same contract as ``Grid(cols=)``). Breakpoints are NOT
    handled here: :func:`responsive_classes` wraps this function and owns
    the ``{bp}:`` prefixing for every graded prop in the library.
    """
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, str):
        return value
    count = max(1, int(value))
    return table.get(str(count)) or _slide_basis(count)


#: A gap utility of the track: ``gap-4``, ``gap-x-4``, ``gap-px``,
#: ``gap-[20px]``, ``gap-(--my-gap)`` — Tailwind v4's forms.
_GAP_CLASS = re.compile(
    r"^gap(?:-x)?-(?:(\d+(?:\.\d+)?)|(px)|\[(.+)\]|\((--[\w-]+)\))$"
)


def _gap_length(classes: str) -> str:
    """The CSS length the track's gap class sets — for ``--bz-gap``.

    The slide width subtracts the gaps (``theme._slide_basis``), so it
    needs the gap as a LENGTH, and CSS cannot read one property from
    another. Rather than a second table that would have to agree with
    ``gaps`` (and drift the day an app overrides one of the two), the
    length is read off the gap class itself, following Tailwind v4's
    definition: ``gap-N`` is ``calc(var(--spacing) * N)``. An override
    this does not recognise yields ``0px`` — the slides then take
    ``1/N`` of the track, the behaviour before the gap was accounted
    for, never a broken layout.
    """
    for token in classes.split():
        match = _GAP_CLASS.match(token)
        if match is None:
            continue
        step, px, arbitrary, variable = match.groups()
        if step is not None:
            return f"calc(var(--spacing) * {step})"
        if px:
            return "1px"
        if arbitrary:
            return arbitrary.replace("_", " ")
        return f"var({variable})"
    return "0px"


def _per_view_at_base(value: Any) -> int:
    """The ``per_view`` at the smallest breakpoint — the one that decides
    whether the dots exist AT ALL.

    Dots only make sense at ``per_view == 1``. With a responsive dict,
    they are rendered as soon as the base breakpoint is 1, then hidden in
    CSS at the breakpoints where it rises (cf.
    :meth:`Carousel._dots_hidden_class`) — the decision stays where the
    information lives, in the stylesheet.

    ``BASE_KEYS`` and not a list written here: a copy by hand drifts.
    Forgetting ``default``, which ``responsive_classes`` accepts, would
    make ``per_view={"default": 3}`` render one dot per slide while
    showing three — exactly the state the module's docstring declares
    impossible.
    """
    if isinstance(value, dict):
        for key, raw in value.items():
            if key in BASE_KEYS:
                return _per_view_at_base(raw)
        return 1
    if value is None or isinstance(value, (str, bool)):
        return 1
    return max(1, int(value))


class Carousel(IndexCommands, Component):
    """A row of slides the user swipes or steps through; each child is one slide.

    Args:
        value: The index of the slide shown, from 0; a ``ClientState`` field
            follows the slide the user moves to.
        per_view: How many slides show at once, 1 to 12, or a dict by screen
            width such as ``{"base": 1, "md": 3}``.
        autoplay: Seconds between automatic slides; it stops for good at the
            user's first gesture. Without it, no rotation.
        gap: The space between slides: ``none``, ``xs``, ``sm``, ``md`` (the
            default), ``lg`` or ``xl``.
        name: The form field that sends the slide index; without it, the name
            comes from the state field given to ``value``.
    """

    THEME: ClassVar[dict[str, Any]] = CAROUSEL_THEME
    THEME_KEY: ClassVar[str] = "carousel"
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value",)
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("set", "next", "prev")
    EVENTS: ClassVar[tuple[str, ...]] = ("change",)
    # ``per_view`` is the only graded prop; its classes come from the
    # ``per_view`` table, and the hiding of the dots from the
    # ``responsive`` one. Both are declared here so the safelist closes
    # them over the breakpoints.
    RESPONSIVE_THEME_KEYS: ClassVar[tuple[str, ...]] = ("responsive", "per_view")
    RESPONSIVE_PROPS: ClassVar[frozenset[str]] = frozenset({"per_view"})

    value: Any = reactive_prop(
        default=0,
        emit_attr=False,
        writes=True,
        names_field=True,
    )
    # ``Any`` and not ``int``: a graded prop, it takes a breakpoint dict.
    per_view: Any = reactive_prop(default=1, emit_attr=False)
    autoplay: Any = reactive_prop(default=None, emit_attr=False)
    gap: str = reactive_prop(default="md", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    name: str | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        *,
        value: Any = None,
        per_view: int | dict | str | None = None,
        autoplay: float | None = None,
        gap: str | None = None,
        size: str | None = None,
        color: str | None = None,
        name: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            value=value,
            per_view=per_view,
            autoplay=autoplay,
            gap=gap,
            size=size,
            color=color,
            name=name,
            on_change=on_change,
            **kwargs,
        )
        self._check_per_view(per_view)

    @staticmethod
    def _check_per_view(per_view: Any) -> None:
        """Refuse a ``per_view`` the production stylesheet does not hold.

        A slide's width class comes from the theme's ``per_view`` table,
        which the safelist closes over the breakpoints. A count outside
        ``PER_VIEW`` would get a class no source writes and no safelist
        names : right in dev — the browser compiler reads the live DOM —
        and unsized slides in production, with no error. A breakpoint
        dict is checked value by value.
        """
        values = per_view.items() if isinstance(per_view, dict) else (("", per_view),)
        for breakpoint, n in values:
            if isinstance(n, bool) or not isinstance(n, int) or n in PER_VIEW:
                continue
            where = f"per_view[{breakpoint!r}]" if breakpoint else "per_view"
            raise ComponentUsageError(
                f"ui.carousel({where}={n}): a slide count goes from "
                f"{PER_VIEW.start} to {PER_VIEW.stop - 1}. The production "
                f"stylesheet only holds the slide widths of that range — "
                f"this carousel would be right in dev and unsized in "
                f"production. Write the slide width whole at the call "
                f'site instead: per_view="{_slide_basis(n)}".'
            )

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        theme = self._resolved_theme()
        gaps = theme.get("gaps", {})

        size_cfg = self._size_row() or {}
        per_view = self._reactive_values.get("per_view")
        autoplay = self._reactive_values.get("autoplay")
        gap_key = self._reactive_values.get("gap") or "md"

        # ── Binding de ``value`` ─────────────────────────────────────
        value_binding = self._binding_metadata.get("value")
        initial_index = coerce_index(self._reactive_values.get("value"), minimum=0)
        value_server_backed = self._value_server_backed("value")
        scope_key = self._scope_keys("value")[0]
        binding_path = (
            self.path_of(value_binding) if value_binding is not None else None
        )

        # ── The slides = the children, one by one ───────────────────
        per_view_table = theme.get("per_view", {})
        slide_class = self.slot_class(
            "slide",
            responsive_classes(
                per_view, lambda v: _per_view_class(v, per_view_table),
            ),
        )
        slides: list[Element] = []
        # A ``ui.fragment`` is not a slide: each thing it groups is one.
        for rendered in _flatten_fragments([self._render_one(c) for c in self._children]):
            if isinstance(rendered, Element):
                slides.append(
                    Element(
                        tag="div",
                        attrs={"class": slide_class},
                        children=(rendered,),
                    )
                )

        count = len(slides)
        base_per_view = _per_view_at_base(per_view)
        # Nothing to drive if there is nowhere to go — and the case
        # happens for real, the content coming from data.
        has_controls = count > base_per_view
        # The dots only exist where they have a referent.
        has_dots = has_controls and base_per_view == 1

        gap_class = gaps.get(gap_key, "")
        track = Element(
            tag="div",
            attrs={
                "class": self.slot_class("track", gap_class),
                # The gap as a length, inherited by the slides, whose
                # width subtracts it (``theme._slide_basis``).
                "style": f"--bz-gap:{_gap_length(gap_class)}",
                "bz-ref": "bztrack",
                # What makes the bounds be re-measured when the layout
                # changes AFTER the scan (a late stylesheet, a collapsed
                # panel that opens, a breakpoint). Carried by the TRACK
                # and not by the root's ``bz-init``: ``bz-init`` is
                # one-shot per NODE and idiomorph morphs in place, so an
                # observer installed there would never see the slides
                # again. An effect is redone at every rescan. (Reasoned
                # from the code, not proved by a test: the track's box
                # follows its slides', so observing the track covers in
                # practice the cases a test can fabricate.)
                "bz-effect": "_observeGeom()",
                # With no modifier, and it is not an oversight:
                # ``bz-on:`` passes its suffix VERBATIM to
                # ``addEventListener``, so a ``.passive`` would listen
                # for an event named "scroll.passive" and this bridge
                # would be dead in silence. Paid right here (traps.md
                # § "`bz-on:` n'a pas de modificateur"), gated since.
                "bz-on:scroll": "_onScroll()",
                # The first gesture turns the autoplay off.
                # ``pointerdown`` covers finger and mouse, ``wheel`` the
                # scroll wheel.
                **(
                    {
                        "bz-on:pointerdown": "_touch()",
                        "bz-on:wheel": "_touch()",
                    }
                    if autoplay
                    else {}
                ),
            },
            children=tuple(slides),
        )

        # The arrows anchor on the VIEWPORT, not on the root: their
        # ``top-1/2`` would otherwise be computed on a height that
        # includes the dot row, and they would visibly fall below the
        # track's centre.
        viewport_children: list[Node] = [track]
        children: list[Node] = []

        # The prefix that turns the autoplay off, once: arrows AND dots
        # carry it, and ``has_dots`` implies ``has_controls`` — so
        # defining it in the arrows' branch made it available to the dots
        # by a side effect, which reads badly.
        touch = "_touch(); " if autoplay else ""

        if has_controls:
            icon_size = size_cfg.get("arrow_icon", "sm")
            for direction, icon_name, label_key, disabled_call in (
                ("prev", "chevron-left", "carousel.previous", "_atStart()"),
                ("next", "chevron-right", "carousel.next", "_atEnd()"),
            ):
                viewport_children.append(
                    Element(
                        tag="button",
                        attrs={
                            "type": "button",
                            "class": self.slot_class(
                                "arrow", self.slot_class(f"arrow_{direction}"),
                            ),
                            "aria-label": text(label_key),
                            "bz-attr:disabled": disabled_call,
                            "bz-on:click": f"{touch}{direction}()",
                        },
                        children=(
                            Component.render_detached(
                                Icon(icon_name, size=icon_size)
                            ),
                        ),
                    )
                )

        children.append(
            Element(
                tag="div",
                attrs={"class": self.slot_class("viewport")},
                children=tuple(viewport_children),
            )
        )

        if has_dots:
            dot_class = self.compose_class("dot")
            dot_nodes: list[Node] = []
            for index in range(count):
                dot_attrs: dict[str, Any] = {
                    "type": "button",
                    "class": dot_class,
                    "aria-label": text("carousel.go_to_slide", n=index + 1),
                    # ``bool_attr`` and not a hand-written ternary: it
                    # is THE helper for the literal ``"true"``/``"false"``
                    # string (a bare boolean would DROP the attribute at
                    # false and ``data-[selected=…]`` would never match).
                    # Nineteen sites had re-implemented it before its
                    # extraction, ten of them without parenthesising
                    # their operand.
                    "bz-attr:data-selected": bool_attr(
                        f"_selected === {index}"
                    ),
                    "bz-on:click": f"{touch}goTo({index})",
                }
                if index == initial_index:
                    # Static SSR — the active dot is right at the first
                    # paint, before the runtime hydrates.
                    dot_attrs["data-selected"] = "true"
                dot_nodes.append(
                    Element(tag="button", attrs=dot_attrs, children=())
                )
            children.append(
                # No ``role="tablist"``: the ARIA "tabbed carousel"
                # pattern ALSO requires ``role="tab"`` on each dot and
                # ``role="tabpanel"`` on each slide, with the
                # ``aria-controls`` linking them. Declaring half the
                # pattern announces to screen readers a structure that
                # does not exist — worse than declaring none. Labelled
                # buttons in a named group tell the truth.
                Element(
                    tag="div",
                    attrs={
                        "class": self.slot_class("dots", self._dots_hidden_class(
                                per_view,
                                theme.get("responsive", {}).get(
                                    DOTS_HIDDEN, ""
                                ),
                            ),
                        ),
                        "role": "group",
                        "aria-label": text("carousel.choose_slide"),
                    },
                    children=tuple(dot_nodes),
                )
            )

        # ── Hidden input — form data + source of the ``change`` ─────
        root_attrs = self.emit_attrs()
        relocated: dict[str, Any] = {}
        relocate_handlers(root_attrs, {"change": relocated})
        name = self._reactive_values.get("name") or self._derive_field_name()
        if name or relocated:
            hidden_attrs: dict[str, Any] = {
                **hidden_carrier_attrs(
                    binding_path or scope_key, initial=initial_index
                ),
            }
            if name:
                hidden_attrs["name"] = str(name)
            hidden_attrs.update(relocated)
            children.append(
                Element(tag="input", attrs=hidden_attrs, children=())
            )

        # ── Assemblage ───────────────────────────────────────────────
        root_attrs["class"] = self.slot_class("root")
        # The role lives on the ROOT and not on the track: it is the
        # root that ALSO contains the arrows and the dots, so it is the
        # root that is the "carousel" a screen reader must announce as
        # one block.
        root_attrs["role"] = "group"
        root_attrs["aria-roledescription"] = "carousel"
        # The methods (geometry, ``goTo``/``next``/``prev``) live once in
        # ``$bz.carousel.scope``. Four DECLARED client fields:
        #
        # - ``still``, only with an autoplay: the ``$bz._tick($el, !still,
        #   ms)`` effect reads it, and an undeclared field would never
        #   re-run that effect — the rotation would never stop;
        # - ``_selected``, the slide the carousel is on or gliding to
        #   (``carousel.js``): the dots and the arrows read it from the
        #   scan on, so it must exist before their first evaluation. Its
        #   seed is a CONSTANT and the root's ``bz-init`` copies the value
        #   in: ``resyncScopes`` adopts any field whose rendered seed
        #   moved, so a seed taken from the value would pull the dot back
        #   to the server's slide at a re-render landing mid-glide;
        # - ``_geom``, for the same reason: the bound is MEASURED
        #   (``scrollWidth - clientWidth``) and a measurement is not a
        #   signal. Without a declared field to read, the arrows'
        #   ``_atEnd()`` would freeze at scan time — both disabled, so invisible;
        # - ``_track``, filled by the root's ``bz-init``: a scope method
        #   has no ``$refs``, only directives do.
        fields = {"still": "false"} if autoplay else {}
        fields.update({
            "_selected": "0",
            "_geom": "0",
            "_track": "null",
        })
        root_attrs["bz-data"] = scope_literal(
            "$bz.carousel.scope",
            cell=scope_key,
            initial=json.dumps(initial_index),
            binding_path=binding_path,
            server_synced=value_server_backed,
            fields=fields,
        )
        # A scope method has no ``$refs`` — it is here, in directive
        # context, that we capture the track into the scope.
        root_attrs["bz-init"] = (
            "_track = $refs.bztrack; _selected = Number(_read()) || 0"
        )
        effects = ["_syncFromValue()"]
        if autoplay:
            ms = max(1, int(float(autoplay) * 1000))
            # ``$bz._tick`` is ``ui.interval``'s timer:
            # morph-idempotent, self-cleaned when the element leaves the
            # DOM. So the autoplay adds no timer to the runtime.
            effects.append(f"$bz._tick($el, !still, {ms})")
            root_attrs["bz-on:tick"] = "next()"
        root_attrs["bz-effect"] = "; ".join(effects)
        root_attrs["bz-on:bz-set"] = "goTo($event.detail.value)"
        root_attrs["bz-on:bz-next"] = "next()"
        root_attrs["bz-on:bz-prev"] = "prev()"

        return Element(
            tag=self._tag, attrs=root_attrs, children=tuple(children)
        )

    @staticmethod
    def _dots_hidden_class(per_view: Any, hidden: str) -> str:
        """Hide the dots at the breakpoints where ``per_view`` exceeds 1.

        Rendered only when the base is 1 (otherwise there is no dot at
        all). The hiding lives in CSS and not in Python because the
        server does not know which breakpoint is active — it is the same
        reason that makes the geometry be read at runtime rather than
        computed.

        ``hidden`` comes from ``THEME["responsive"]["dots_hidden"]`` and
        is NOT hard-coded here: only a token present in a table declared
        by ``RESPONSIVE_THEME_KEYS`` is closed over the breakpoints by
        the safelist. Hard-coded, ``lg:hidden`` existed in no source, so
        the rule was missing from the compiled CSS and the dots stayed
        visible in production — exactly the behaviour this method exists
        to prevent.
        """
        if not isinstance(per_view, dict) or not hidden:
            return ""
        return " ".join(
            f"{bp}:{token}"
            for bp, raw in per_view.items()
            if bp not in BASE_KEYS
            and isinstance(raw, int)
            and not isinstance(raw, bool)
            and raw > 1
            for token in hidden.split()
        )


__all__ = ["Carousel"]
