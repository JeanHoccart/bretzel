"""Default themes for :class:`ToggleGroup` and :class:`ToggleButton`.

One visual contract — a segmented bar. A framed rail holds the items
slightly apart; each selected item is a pill laid on the rail, its
label in ``color`` (a solid pill in ``color``'s fill on the bare
``ghost``). Natural shape for
filters, formatting toolbars, multi-select pills: several selected items
stay separate pills, never one block.

The selected state is driven by ``data-selected="true"`` (Tailwind's
``data-[selected=true]:`` variant) rather than ``aria-pressed:``.
Both attributes ARE emitted by the component (a11y stays correct),
but the visual cue rides on ``data-selected`` because that's the
proven path used by :class:`Tabs` ; we know it composes cleanly with
the Tailwind v4 browser CDN compiler. ``aria-pressed:`` Tailwind
variant works in theory, but binding the visual to ``data-*``
removes any ambiguity.

Vocabulary :
- ``root`` : the container ``<div role="group">``
- ``horizontal`` / ``vertical`` : what the root gains on each axis
- ``item`` : the per-button shell (centered button)

``orientation="vertical"`` stacks the items in a column (a rail of
icons): the root loses its step's height and takes its content's, an
icon-only item is a SQUARE of the height a horizontal item has
(``square_v``), a labelled one a full-width row of that height
(``row_v``). Both are read by hand in ``ToggleGroup.render()``.

``variant`` — the frame around the items, named as on ``ui.button``:
``surface`` (the default: ``bg-interface``, the neutral border, a
``p-0.5`` inset) and ``ghost`` (no background, no border, no inset — a
rail sitting on its column). On the ``surface`` rail the chosen item is a
panel-coloured pill LAID on it (``bg-surface`` + a short shadow), the
way a segmented control reads in current kits; a solid pill in a row of
filters weighed more than the page's main action. Without the rail
there is nothing for a pill to lie on, so ``ghost`` keeps the colour's
solid fill. Without the frame, an item fills the step's whole height, so a
vertical ``ghost`` item is a square of the step (``*_v_ghost``).
"""

from __future__ import annotations

from typing import Any

TOGGLE_GROUP_THEME: dict[str, Any] = {
    "slots": {
        # ``w-fit h-fit`` : forces intrinsic sizing on both axes so the
        # root doesn't get stretched by a parent flex/grid with
        # ``align-items: stretch`` (the default). Without this, the
        # cluster claims the full cross-axis width of its container ;
        # any tooltip / popover that anchors on the cluster centers on
        # the STRETCHED width, not on the actual button row, and the
        # panel floats off to the side. Same fix Popover + Dropdown
        # carry.
        #
        # Tight border-radius family from the form input design — same
        # scale as Input / Select / Combobox so a toggle group sits
        # naturally in a form row.
        # ⚠️ No ``h-fit`` here, and the step's height lives on THIS box
        # (``sizes[…]["root"]``), not on the item. The frame's border is
        # set on the root: an ``h-10`` on the item would make the cluster
        # 2 px taller than a select placed beside it in the same grid.
        #
        # The spacing between items belongs to the ROW (``gap``): an item
        # wrapped in its tooltip is the only child of that wrapper, so any
        # ``first:`` / ``last:`` on the item reads the wrapper, not the row.
        #
        # Too narrow for its column, it SCROLLS (``max-w-full
        # overflow-x-auto``) rather than overflow onto its neighbour, wrap
        # (no longer a bar) or shrink (« Trim… »). The bar is hidden, since a 40 px rail
        # has no room for it; a trackpad, a finger, or Tab reaching an
        # item scroll it. The items do not shrink (``shrink-0``). A
        # vertical group too short for its column scrolls the same way,
        # on its own axis.
        "root": (
            "inline-flex items-stretch w-fit max-w-full select-none "
            "transition-colors duration-150 rounded-field "
            "[scrollbar-width:none] gap-0.5"
        ),
        "horizontal": "overflow-x-auto",
        "vertical": "flex-col max-h-full overflow-y-auto",
        # Item shell : a pill nested in the rail (``rounded-selector``,
        # the family of a control nested inside another). Three states:
        # - base   : ``text-muted``
        # - hover  : ``text-(--bz-text)`` on an unselected item, a colour
        #   preview of the selection
        # - active : the variant's (``selected`` below): a pill laid
        #   on the rail, or the colour's solid fill without a rail
        # ``whitespace-nowrap``: the row has a fixed height; a label that
        # wrapped in a narrow vertical group would spill out of it.
        "item": (
            "inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap "
            "rounded-selector font-medium text-muted cursor-pointer "
            "transition-colors duration-200 ease-out "
            "not-disabled:not-data-[selected=true]:hover:text-(--bz-text) "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-(--bz-focus) "
            "focus-visible:ring-inset "
            "disabled:opacity-50 disabled:cursor-not-allowed"
        ),
    },
    "variants": {
        "surface": "bg-interface border-(length:--bz-stroke) border-line p-0.5",
        "ghost": "",
    },
    # How an item reads once chosen, per variant — read by hand in
    # ``ToggleGroup.render()`` and added to every item. On the rail, a
    # panel-coloured pill LAID on it, edged and labelled in the colour: a
    # solid pill in a row of filters weighed more than the page's main
    # action. The edge is what carries the state: white on the grey rail
    # is 1.14:1, under the 3:1 a state needs (WCAG 1.4.11) — and an item
    # holding an avatar has no label to colour. Every item keeps a
    # transparent edge, so choosing one moves nothing.
    # Without a rail there is nothing to lie on, so ``ghost`` keeps the
    # colour's solid fill (``--bz-solid``, with a dark value that reads on
    # a dark column, ``palette.py``).
    # Gate: ``tests/runtime_js/test_a_selection_is_visible.py``.
    "selected": {
        "surface": (
            "border-(length:--bz-stroke) border-transparent "
            "data-[selected=true]:border-(--bz-solid) "
            "data-[selected=true]:bg-surface "
            "data-[selected=true]:text-(--bz-text) "
            "data-[selected=true]:shadow-sm"
        ),
        "ghost": (
            "data-[selected=true]:bg-(--bz-solid) "
            "data-[selected=true]:text-(--bz-on-solid)"
        ),
    },
    # Sizes scale the root height and the item padding. ``root`` and
    # ``item`` keys per size — read by hand in ``ToggleGroup.render()``
    # (a multi-slot component, it composes its own classes).
    #
    # The height is on ``root`` (the element carrying the border) and
    # the item fills it with ``h-full``: it is what aligns the cluster
    # with a select / input / button of the same size to the pixel.
    #
    # Vertical, the item carries the size instead (``square_v`` /
    # ``row_v``): the step's height minus the frame (border + ``p-0.5``),
    # so an item is as tall in a column as in a row — 34 px at ``md``.
    "sizes": {
        "xs": {
            "root": "h-7", "item": "h-full px-2 text-xs",
            "square_v": "size-5.5 text-xs", "row_v": "h-5.5 w-full px-2 text-xs",
            "square_v_ghost": "size-7 text-xs", "row_v_ghost": "h-7 w-full px-2 text-xs",
        },
        "sm": {
            "root": "h-8", "item": "h-full px-3 text-sm",
            "square_v": "size-6.5 text-sm", "row_v": "h-6.5 w-full px-3 text-sm",
            "square_v_ghost": "size-8 text-sm", "row_v_ghost": "h-8 w-full px-3 text-sm",
        },
        "md": {
            "root": "h-10", "item": "h-full px-4 text-sm",
            "square_v": "size-8.5 text-sm", "row_v": "h-8.5 w-full px-4 text-sm",
            "square_v_ghost": "size-10 text-sm", "row_v_ghost": "h-10 w-full px-4 text-sm",
        },
        "lg": {
            "root": "h-12", "item": "h-full px-5 text-base",
            "square_v": "size-10.5 text-base", "row_v": "h-10.5 w-full px-5 text-base",
            "square_v_ghost": "size-12 text-base", "row_v_ghost": "h-12 w-full px-5 text-base",
        },
        # ``xl`` traces Select's step (``h-14 px-5 text-lg``), so the
        # cluster stays aligned with an ``xl`` select/combobox placed
        # beside it in the same form.
        "xl": {
            "root": "h-14", "item": "h-full px-5 text-lg",
            "square_v": "size-12.5 text-lg", "row_v": "h-12.5 w-full px-5 text-lg",
            "square_v_ghost": "size-14 text-lg", "row_v_ghost": "h-14 w-full px-5 text-lg",
        },
    },
}
