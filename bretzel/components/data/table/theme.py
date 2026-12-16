"""Default :class:`Table` theme.

Clean tabular layout : soft border around the whole table, a neutral
header, and ONE opinionated row treatment — a rule between rows + a hover
highlight, always on. Matches the Card / Input radius family so it sits
naturally next to the rest of the design system.

No per-instance ``striped`` / ``hover`` / ``bordered`` / ``compact``
props : rules + hover are the baked-in look, vertical rules go through
a ``classes=`` override, and density uses the standard ``size=`` scale.

The table sits on a panel (``bg-surface``) and its header is no band:
the same panel, its names in the text colour at a medium weight, the
rule under them. A grey band under grey labels, side by side with grey
fields, is what made a Bretzel screen read heavy (measured against the
hub and NiceGUI). Not tinted by ``color=`` either: a tinted
band drew the eye before the data it names.

Every other row takes the PAGE colour (``bg-background``), two percent
off the panel: enough for the eye to follow a wide row, too faint to
compete with the rule under it. It was once removed for separating the
rows twice; on a white table the rule alone left long rows hard to
follow, and the user asked for the stripes back.

Slots :
- ``root``     : the scroll container ``<div>`` wrapping the table — the
  visual shell (rounded card + border) AND the horizontal-scroll viewport.
  A ``<table>`` can't scroll its own content, so this wrapper is what makes
  a wide table responsive : it stays put and scrolls sideways instead of
  clipping columns or forcing the whole page wider. It is the component's
  TRUE root — ``id`` / ``classes=`` / ``attrs=`` / ``visible`` / ``tooltip``
  all land here.
- ``table``    : the ``<table>`` element (``w-full`` + hover). Fills
  the wrapper when narrow ; grows past it (→ the wrapper scrolls) when the
  columns need more room than the viewport gives.
- ``head``     : the ``<thead>`` row container
- ``head_cell``: each ``<th>`` cell (padding comes from ``sizes``)
- ``body``     : the ``<tbody>``
- ``row``      : each ``<tr>`` in the body
- ``cell``     : each ``<td>`` (padding comes from ``sizes``)
- ``empty_cell``: the "no rows" placeholder row (``p-0`` — keeps its own
  spacing, deliberately NOT sized so the size scale can't crush it)

``sizes`` drives the cell density (``sm`` / ``md`` / ``lg``) — padding
lives here, one entry per cell slot, and ``compose_class`` lays it on
the head / body cells like any slot's size (NOT as a root ``[&_td]``
modifier, which would also hit the empty cell's ``p-0``). Through the
composer, the app's ``slots={"cell": "px-2"}`` wins over it. Each step
also gives the cells the HEIGHT of a control of the same step (``h-8`` / ``h-10`` / ``h-12``, a minimum on a table
cell): the header row lines up with a search field or a filter button of
that step above it, and a row holding a badge or a small button no longer
stands taller than the header.

Modifiers :
- ``clickable``: cursor + select affordance for interactive rows

``color=`` no longer paints the header: it is the bridge set on the root,
echoed by a composed ``ui.pagination`` and by the datatable's active sort
arrow.
"""

from __future__ import annotations

from typing import Any

TABLE_THEME: dict[str, Any] = {
    "slots": {
        # Scroll container = visual shell (border + rounding) AND the
        # horizontal-scroll viewport. ``overflow-x-auto`` gives a wide table
        # a sideways scrollbar instead of clipping columns, and clips the
        # inner table's corners to the ``rounded-box``. ``max-w-full`` stops
        # the table inside dragging the container past its parent.
        "root": (
            "bz-table "  # audit marker — cf. tests/audit/checklist.py
            "max-w-full overflow-x-auto "
            "border-(length:--bz-stroke) border-line rounded-box bg-surface"
        ),
        # The ``<table>``. ``border-separate`` + zero spacing keeps the
        # rounded corners clean. Hover is baked in; the rows are told apart
        # by the rule under each cell and a faint stripe. ``w-full`` fills the
        # wrapper when narrow ; the intrinsic width takes over (→ scroll)
        # when wide.
        "table": (
            "w-full text-sm text-text "
            "border-separate border-spacing-0 "
            "[&>tbody>tr:nth-child(even):not(:hover)]:bg-background "
            "[&>tbody>tr:hover]:bg-hover"
        ),
        # No band: the header names the columns, it does not compete with
        # them. Opaque all the same, for the sticky header of a datatable.
        "head": "bg-surface",
        # Padding comes from the size row (see ``sizes``).
        # ⚠️ NORMAL case: at 12 px, spaced capitals read markedly slower
        # than an ordinary word. What
        # separates a header from data is the WEIGHT and the colour — the
        # convention of current libraries.
        #
        # This slot is the SOURCE of the decision:
        # ``Datatable.head_button`` copies it so its sortable column
        # aligns with its static neighbour. Changing one without the
        # other breaks that alignment.
        # No text alignment here: every ``<th>`` gets its column's from
        # ``aligns`` below. A ``text-start`` in this slot would compete
        # with it at equal specificity and win by sheet order — a column
        # set ``align="right"`` would keep a left-aligned header over
        # right-aligned figures.
        "head_cell": (
            "text-sm font-medium "
            "text-text border-b-(length:--bz-stroke) border-line whitespace-nowrap"
        ),
        "body": "",
        # No fade on a row: sliding down a table, the previous row would
        # trail behind the pointer.
        "row": "",
        # Padding comes from the size row (see ``sizes``).
        "cell": (
            "border-b-(length:--bz-stroke) border-line align-middle"
        ),
        # The empty-state lives in a full-width cell that hosts the
        # ``ui.empty_state`` component — ``p-0`` (and NOT sized) so the
        # component owns its own spacing.
        "empty_cell": "p-0 border-b-(length:--bz-stroke) border-line",
    },
    # Cell density — composed onto head / body cells.
    # Keyed by slot, so ``compose_class`` lays each row on its cells and
    # an app's ``slots={"head_cell": "px-3"}`` is merged over it, last.
    # The vertical padding leaves a control of the step BELOW room to sit
    # in a cell without growing the row (a ``sm`` button in an ``md``
    # table): ``h-10`` less ``py-0.5`` twice and the 1 px rule still holds
    # ``h-8``. Guarded by ``test_a_table_row_is_a_control_high``.
    "sizes": {
        step: {"head_cell": cells, "cell": cells}
        for step, cells in (("sm", "h-8 px-3 py-0"), ("md", "h-10 px-4 py-0.5"),
                            ("lg", "h-12 px-5 py-0.5"))
    },
    "modifiers": {
        # Clickable rows : the pointer affordance. Their text stays
        # selectable — an address is copied from a row; a drag that selects
        # sends nothing (the bridge's ``selectedIn``).
        "clickable": "[&>tbody>tr]:cursor-pointer",
    },
    # Per-column alignment modifiers — applied on the th + td of the
    # corresponding column.
    "aligns": {
        "left":   "text-start",
        "center": "text-center",
        "right":  "text-end",
    },
}
