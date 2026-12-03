"""Default :class:`Carousel` theme.

The track is a **scroll-snap** container: `overflow-x-auto snap-x
snap-mandatory`, each slide in `snap-start`. The gesture (touch swipe
with inertia, wheel, keyboard) is the browser's — the theme only frames
it.

Two details of the ``track`` slot are not cosmetic:

- ``[scrollbar-width:none] [&::-webkit-scrollbar]:hidden`` hides the
  native scrollbar. Without it, a carousel shows a horizontal bar under
  its slides on every platform that draws one (Windows, Linux) — while
  the control already exists as arrows and dots. Both forms are
  necessary, and Tailwind ships NO scrollbar utility (it is a
  third-party plugin): hence the arbitrary variants rather than a
  ``scrollbar-none``, which compiles nowhere.
- ``scroll-smooth`` is ABSENT on purpose: ``goTo`` passes ``behavior``
  explicitly, and wants it ``auto`` on the first snap (a carousel
  rendered at ``value=2`` must show on slide 2, not scroll to it on
  load). A global CSS declaration would win over the argument and make
  that first jump animated.

Slots :
- ``root``       : the wrapper — carries the ``bz-data`` scope; a column
  stacking the viewport then the dots
- ``viewport``   : the ``relative`` container that ANCHORS the arrows.
  Without it they position themselves on a height that INCLUDES the dot
  row, and visibly fall below the track's centre
- ``track``      : the snapping scrollable container
- ``slide``      : a child's wrapper — it is what carries the width (so
  ``per_view``, through the ``per_view`` table) and the ``snap-start``
- ``arrow``      : the two buttons, overlaid on the edges, shown on hover
  and on keyboard focus only
- ``arrow_prev`` / ``arrow_next`` : their lateral position
- ``dots``       : the row of dots
- ``dot``        : one dot — ``data-selected`` drives its active state
"""

from __future__ import annotations

from typing import Any

#: The ``THEME["responsive"]`` key ``_dots_hidden_class`` will read.
#:
#: A CONSTANT and not two literals, for the same reason as the
#: datatable's ``_field()``: the two halves must agree, and a key copied
#: on both sides falls out of step in silence — the lookup returns
#: ``""``, nothing is hidden any more, and the dots reappear where
#: ``per_view`` rises without anything failing. Mutation-tested: it was
#: the only one of the five scenarios the gate did not catch, and making
#: it unrepresentable was better than adding it there as a special
#: case.
DOTS_HIDDEN = "dots_hidden"

#: The ``per_view`` counts the theme table holds — hence the counts the
#: production safelist closes over. ``Carousel`` refuses any other int.
PER_VIEW = range(1, 13)


def _slide_basis(count: int) -> str:
    """The width of one slide when ``count`` of them share the track.

    ``count`` slides AND the ``count - 1`` gaps between them must fill
    the track exactly: ``(100% - (count - 1) × gap) / count``. The gap is
    ``--bz-gap``, which the component sets on the track from the SAME
    theme class that spaces the slides (``Carousel._gap_length``).

    It was ``basis-1/N``, a third of the track per slide PLUS the gaps:
    at ``per_view=3`` and the default 12-px gap, the third card overflowed
    by 24 px — cut by the track's scroll, so it looked cropped.
    """
    if count <= 1:
        return "basis-full"
    return f"basis-[calc((100%_-_{count - 1}*var(--bz-gap))/{count})]"

CAROUSEL_THEME: dict[str, Any] = {
    "slots": {
        # ``group/carousel``: what the arrows' hover reveal listens to.
        "root": "group/carousel flex flex-col gap-3 w-full",
        # The container that ANCHORS the arrows. They were set on the
        # root, so their ``top-1/2`` took the dot row's height into its
        # computation and they fell below the track's visual centre. It
        # is what this slot exists to fix.
        "viewport": "relative",
        # ``bz-no-scrollbar`` is a hook of the FRAMEWORK CSS, not a
        # Tailwind utility (cf. ``theme/css.py`` ``_NO_SCROLLBAR``, and
        # the same choice at Sidebar with ``bz-rail-scroll``).
        # ⚠️ The equivalent arbitrary variants compile perfectly well in
        # PROD — it is the dev mode's browser compiler that does not
        # handle them. The hook stays because it works on both sides.
        "track": (
            "bz-no-scrollbar flex overflow-x-auto snap-x snap-mandatory"
        ),
        # ``shrink-0`` is what stops flexbox squeezing the slides to
        # make them all fit — without it there is nothing to scroll. The
        # WIDTH comes from ``per_view``, composed at render.
        "slide": "shrink-0 snap-start",
        "arrow": (
            "absolute top-1/2 -translate-y-1/2 z-10 "
            "flex items-center justify-center rounded-full "
            "bg-glass backdrop-blur-sm text-text "
            "border-(length:--bz-stroke) border-line shadow-md "
            "transition-[opacity,background-color] duration-200 ease-out "
            "not-disabled:cursor-pointer not-disabled:active:scale-95 "
            "not-disabled:hover:bg-surface "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-background "
            "focus-visible:ring-(--bz-focus) "
            # Hidden and inert at rest: laid over the slides, a visible
            # arrow hides their edge. A mouse over the carousel or the
            # keyboard reveals it; ``pointer-fine:`` keeps a tap's sticky
            # hover from doing so on touch (``traps.md``). At an edge it
            # fades rather than leaving the DOM: the layout stays still.
            "opacity-0 pointer-events-none "
            "pointer-fine:group-hover/carousel:not-disabled:opacity-100 "
            "pointer-fine:group-hover/carousel:not-disabled:pointer-events-auto "
            "focus-visible:opacity-100"
        ),
        "arrow_prev": "left-2",
        "arrow_next": "right-2",
        "dots": "flex items-center justify-center gap-2",
        "dot": (
            "rounded-full cursor-pointer bg-faint "
            "transition-[width,background-color] duration-200 ease-out "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-offset-2 "
            "focus-visible:ring-offset-background "
            "focus-visible:ring-(--bz-focus) "
            # The active dot LENGTHENS as well as taking a tint: on a
            # screen where colour comes across badly (brightness, colour
            # blindness), the shape stays readable.
            "data-[selected=true]:bg-(--bz-solid)"
        ),
    },
    # Same scale as Flex / Grid, on purpose: the spacing between two
    # slides is the same design gesture as between two cells, and a
    # `gap="md"` must mean the same thing everywhere.
    "gaps": {
        "none": "gap-0",
        "xs": "gap-(--bz-gap-1)",
        "sm": "gap-(--bz-gap-2)",
        "md": "gap-(--bz-gap-4)",
        "lg": "gap-(--bz-gap-6)",
        "xl": "gap-(--bz-gap-8)",
    },
    # The classes ``_dots_hidden_class`` returns PREFIXED by a
    # breakpoint (``md:hidden``). In the theme and not hard-coded in the
    # component: it is what makes them visible to the safelist, which
    # closes this table over the five breakpoints. Hard-coded, the class
    # existed literally nowhere — except ``md:hidden``, present by pure
    # chance in a docstring, which was enough to fool
    # ``test_emitted_classes_exist_in_source``.
    "responsive": {
        DOTS_HIDDEN: "hidden",
    },
    # ``per_view`` → the slide's width class. A TABLE and not an f-string
    # at render: declared in ``RESPONSIVE_THEME_KEYS``, it is what the
    # safelist closes over the breakpoints — the formula carries the
    # count, so no source file writes ``md:basis-[calc(…/3)]`` literally,
    # and without the safelist the production CSS would not have it.
    # Twelve, like ``ui.grid``'s column counts; ``Carousel`` refuses a
    # larger one rather than render a class only dev would have.
    "per_view": {str(n): _slide_basis(n) for n in PER_VIEW},
    "sizes": {
        "xs": {
            "arrow": "w-7 h-7",
            "arrow_icon": "xs",
            "dot": "h-1 w-1 data-[selected=true]:w-4",
        },
        "sm": {
            "arrow": "w-8 h-8",
            "arrow_icon": "xs",
            "dot": "h-1.5 w-1.5 data-[selected=true]:w-5",
        },
        "md": {
            "arrow": "w-10 h-10",
            "arrow_icon": "sm",
            "dot": "h-2 w-2 data-[selected=true]:w-6",
        },
        "lg": {
            "arrow": "w-12 h-12",
            "arrow_icon": "md",
            "dot": "h-2.5 w-2.5 data-[selected=true]:w-8",
        },
        "xl": {
            "arrow": "w-14 h-14",
            "arrow_icon": "lg",
            "dot": "h-3 w-3 data-[selected=true]:w-10",
        },
    },
}
