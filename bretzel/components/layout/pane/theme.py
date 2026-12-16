"""Default theme for :class:`Pane` — the region that scrolls.

The ``root`` slot carries five utilities of its own, and **two of them
cannot be guessed**. That is the component's reason to be.

``flex-1`` **and** ``h-full``
    Both, because the parent can have two shapes and the component does
    not know which. In a ``flex-col`` parent, ``flex-basis: 0%``
    replaces the main size and ``height: 100%`` is ignored; in a block
    parent with a defined height (a ``ui.resizable_panel``, for
    instance), ``flex-1`` is inert and it is ``h-full`` that renders.
    The combination of both scrolls in all three parent shapes — flex
    column, block, panel; ``flex-1`` alone fails in two (no scrolling),
    ``h-full`` alone misses the remaining space in a flex column.

``min-h-0``
    Load-bearing. Without it, a flex item's automatic minimum height is
    its content's size: the box GROWS instead of scrolling, and nothing
    reports it.

``[&>*]:shrink-0``
    Load-bearing too, and even less guessable. ``ui.card``'s root
    carries ``overflow-hidden``, so its automatic minimum height is
    ZERO: as soon as the list fills the column, the cards compress below
    their content — invisibly on a page with too few rows to fill it.
    ``traps.md`` § *Une colonne qui défile ÉCRASE ses items*.

``[&>main]:…`` — the outlet it holds
    A shell writes ``ui.outlet()`` in its pane, under a top bar. The
    ``<main>`` becomes a column that grows to the room left
    (``flex flex-col grow``): a page whose root writes ``flex-1 min-h-0``
    takes exactly that room, and an ordinary page grows with its content
    — the pane scrolls it, as before. ``basis-0`` on the ``flex-1``
    children is load-bearing, cf. ``traps.md`` §
    *`flex-1` pousse dans une colonne dont la hauteur suit son contenu*.
    The second form reaches a
    root rendered inside a ``@refreshable`` zone's ``contents`` wrapper.
    Gate: ``tests/runtime_js/test_a_page_fills_the_room_under_its_bar.py``.

What is **not** here, and why
------------------------------
``pr-1`` — the gutter that keeps the content away from the scrollbar.
Few sites write it, and above all it fights with
``padding=``: ``p-8`` and ``pr-1`` both set ``padding-right``, and the
winner depends on the Tailwind sheet's order, not on the classes'
order. A per-instance setting that breaks a prop stays in ``classes=``.

The ``directions`` / ``alignments`` / ``justifies`` / ``gaps`` tables are
copied from :data:`FLEX_THEME` rather than shared: the repository's
convention is that a theme is self-sufficient, so an override never has
to guess where a value comes from.
"""

from __future__ import annotations

from typing import Any

PANE_THEME: dict[str, Any] = {
    "slots": {
        # ``flex`` alone: the direction comes from the table below
        # (``col`` by default, sealed — a pane is a column).
        # The focus ring is INSET: a pane holding only text is focusable by
        # the keyboard (Chrome lets one scroll it), and it fills its frame —
        # the browser's outline, drawn outside, was cut on three sides by
        # the ``ui.viewport`` around it (``/screen-demo``, bretzel probe).
        "root": (
            "flex flex-1 h-full min-h-0 overflow-y-auto [&>*]:shrink-0 "
            # The outlet a shell puts under its top bar: cf. the module's
            # docstring, ``[&>main]``.
            "[&>main]:flex [&>main]:flex-col [&>main]:grow "
            "[&>main>.flex-1]:basis-0 [&>main>.contents>.flex-1]:basis-0 "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-inset focus-visible:ring-(--bz-focus)"
        ),
    },
    "directions": {
        "row": "flex-row",
        "col": "flex-col",
        "row-reverse": "flex-row-reverse",
        "col-reverse": "flex-col-reverse",
    },
    # ⚠️ Both CENTRINGS carry the CSS keyword ``safe``, and it is the
    # only place in the catalogue where it counts: a pane SCROLLS
    # (``overflow-y-auto``). Centring content taller than the frame makes
    # it overflow on BOTH sides, yet scrolling never goes back above its
    # origin — so the top part becomes **unreachable**, for good.
    # ``safe`` tells the browser to fall back on ``start`` when it
    # overflows, which is exactly the case where centring harms.
    #
    # The symptom designates nothing — the page simply looks truncated,
    # not broken.
    #
    # The bracketed form rather than ``justify-center-safe``: that
    # utility only exists since Tailwind 4.1, and the dev mode's browser
    # compiler may be older. The arbitrary property, for its part, has
    # worked since v3.
    "alignments": {
        "start": "items-start",
        "center": "[align-items:safe_center]",
        "end": "items-end",
        "stretch": "items-stretch",
        "baseline": "items-baseline",
    },
    "justifies": {
        "start": "justify-start",
        "center": "[justify-content:safe_center]",
        "end": "justify-end",
        "between": "justify-between",
        "around": "justify-around",
        "evenly": "justify-evenly",
    },
    "gaps": {
        "none": "gap-0",
        "xs": "gap-(--bz-gap-1)",
        "sm": "gap-(--bz-gap-2)",
        "md": "gap-(--bz-gap-4)",
        "lg": "gap-(--bz-gap-6)",
        "xl": "gap-(--bz-gap-8)",
    },
    # Same scale as ``ui.card`` — the breathing room of a content region
    # and a card's are compared by eye in the same view, so two competing
    # scales would show.
    "paddings": {
        "none": "",
        "xs": "p-(--bz-pad-2) sm:p-(--bz-pad-3)",
        "sm": "p-(--bz-pad-3) sm:p-(--bz-pad-4)",
        "md": "p-(--bz-pad-4) sm:p-(--bz-pad-6)",
        "lg": "p-(--bz-pad-6) sm:p-(--bz-pad-8)",
        "xl": "p-(--bz-pad-8) sm:p-(--bz-pad-10)",
    },
    # No ``wrap`` key: the prop is SEALED on the component, so the table
    # would be dead theme — and it came out in ``bretzel describe pane``,
    # which made visible a prop refused at the call. Exactly what
    # ``SEALED_PROPS`` exists to avoid.
}
