"""Default :class:`Combobox` theme.

Search-as-you-type combobox built on a focusable text input + a
popover panel of filtered options. Single (one value) or multiple
(list of values rendered as removable pills inside the trigger).

The visual identity tracks Select / Input so a form mixing the
three reads as a single family — same border / radius / focus ring
recipe, same size scale.

Slots :
- ``root``     : ``relative w-full`` wrapper anchoring the panel
- ``trigger``  : the bordered shell holding pills + input
- ``pills_row``: ``flex flex-wrap gap-1`` row of pills + input child
- ``input``    : the actual ``<input type="text">`` query field
- ``clear``    : the inline ``×`` to clear the whole picked value
- ``chevron``  : the trailing chevron icon
- ``panel``    : the absolute dropdown holding the filtered options.
                 Its ``max-h`` lives in the size table ; when a custom
                 ``trigger=`` detaches it from the trigger's width,
                 ``sizes[<size>]["panel_free"]`` replaces that row with
                 a ``min-w`` floor and a taller ``max-h``
- ``header_bar`` : the sticky panel header (the picks as pills, or the
                 relocated search field of a custom ``trigger=``)
- ``footer_bar`` : the sticky panel footer (counter + Select all / Clear)
- ``footer_btn_primary`` / ``footer_btn_muted`` : its two commands
- ``option``   : each option button — base + size scaling
- ``option_active``   : highlighted-state modifier (hover / keyboard)
- ``option_current``  : the current value's tint (single mode only)
- ``option_check``    : the ✓ marking a PICKED option (multi only) —
                 the affordance ``option_selected``'s accent text
                 alone cannot carry (colour only, WCAG 1.4.1)
- ``option_box`` : the checkbox drawn on the LEFT of each option in the
                 filter shape (multi + custom ``trigger=``), in place
                 of ``option_check``
- ``option_selected`` : selected-state modifier (matches the value)
- ``empty``    : the "no results" placeholder shown when filter
                 returns 0 matches
"""

from __future__ import annotations

from typing import Any

COMBOBOX_THEME: dict[str, Any] = {
    "slots": {
        "root": "bz-combobox relative w-full",
        # The trigger shell holds pills + input. ``cursor-text`` so
        # the whole shell feels like a text input (clicking anywhere
        # focuses the inner ``<input>`` via the runtime).
        "trigger": (
            # The frame and its focus ring are the variant's (``variants``).
            "flex items-center w-full rounded-field text-text "
            "cursor-text outline-none transition duration-200 "
            "has-[input:disabled]:opacity-50 "
            "has-[input:disabled]:cursor-not-allowed"
        ),
        # The flex row holding pills + input. ``min-w-0`` lets pills
        # truncate / wrap correctly when the value list grows.
        # ONE line, a fixed height: a combobox lives in toolbars and
        # filters, and must not move the layout as picks pile up. The
        # pills that fit, then « +N » (``$bz.combobox.fitPills``); the
        # whole list stays in the panel.
        "pills_row": (
            "flex flex-nowrap items-center gap-1 flex-1 min-w-0 overflow-hidden"
        ),
        # No pill classes here : pills source their styling from
        # :data:`bretzel.components.feedback.badge.theme.BADGE_THEME` via
        # ``_badge_pill_classes()`` (bottom of ``combobox.py``) — single
        # source of truth, a Badge tweak propagates here automatically.
        # The actual text input — borderless because the trigger
        # shell already carries the border. ``min-w-[60px]`` so the
        # input retains a typeable area when squeezed by pills.
        "input": (
            "flex-1 min-w-[60px] bg-transparent outline-none "
            "border-none p-0 text-text placeholder:text-placeholder "
            "disabled:cursor-not-allowed"
        ),
        # ``×`` to clear everything. Hidden when there's nothing
        # picked. Hover gated on ``not-disabled:`` so the × stays frozen
        # when the parent Combobox is ``disabled``.
        "clear": (
            "shrink-0 inline-flex items-center justify-center "
            "ml-1 rounded-selector text-muted not-disabled:hover:text-text "
            "not-disabled:hover:bg-hover cursor-pointer outline-none "
            "focus-visible:ring-2 focus-visible:ring-(--bz-focus)"
        ),
        "chevron": (
            "shrink-0 ml-2 text-muted pointer-events-none "
            # Turned by the trigger's OPEN state (``aria-expanded``, an
            # ancestor: ``in-``), the transition with it — it turns
            # opening, snaps back closing with the panel. Static and variant-
            # prefixed: a ``bz-class`` duration would fight the icon's own
            # ``duration-150`` (gate test_bz_class_never_repeats_static_tokens).
            "in-aria-expanded:rotate-180 in-aria-expanded:transition-[rotate] "
            "in-aria-expanded:duration-200"
        ),
        # Positioned by ``$bz.helpers.floating`` (fixed + inline top/left,
        # min-width pinned to the trigger via ``match_width``). NO ``left-0
        # right-0`` : that leaves a ``right: 0`` which, under fixed
        # positioning, stretches the panel to the viewport's right edge
        # (cf. traps.md).
        # The max height lives in ``sizes[<size>]["panel"]`` (not here:
        # frozen, an ``xl`` combobox would cut its options off).
        # ⚠️ ``mt-1`` and ``shadow-md`` are ALIGNED on the anchored-panel
        # family, not chosen here: select, date_picker, date_range_picker,
        # dropdown and popover all carry ``shadow-md``, and the three with
        # an offset carry ``mt-1``. Combobox was the only one in
        # ``mt-2 shadow-xl`` — two neighbouring fields in one form
        # therefore opened panels with different shadows and offsets,
        # while ``select/theme.py`` declares that the two must read as ONE
        # family.
        # Guarded by ``tests/consistency/test_anchored_panels_match.py``.
        "panel": (
            "absolute z-40 mt-1 overflow-y-auto "
            "rounded-box border-(length:--bz-stroke) border-line bg-surface "
            "shadow-md "
            # The enter fade, at the FIELD cadence — half the menus'.
            # The mechanism of the three classes is explained in a single
            # copy in ``overlay/dropdown/theme.py``.
            #
            # Why 75 and not 150: a menu is a DETOUR (you open it, you
            # look, you choose) and 150 ms read there as care; a field is
            # on the PATH, often filled in series, and the same duration
            # reads there as latency. It is the CLASS of component that
            # decides, not the component.
            "transition-opacity duration-75 "
            "starting:opacity-0"
        ),
        # **Header bar** — the strip at the top of the panel. It
        # carries the current picks as removable pills (flex-wrap, so a
        # long list wraps instead of overflowing), or — when a custom
        # ``trigger=`` evicted the search field — that field. Sticky top
        # so it stays visible while the options scroll. With nothing
        # picked and no field, it is hidden (no chrome for nothing).
        "header_bar": (
            "flex flex-wrap items-center gap-2 px-2 py-1.5 "
            "border-b-(length:--bz-stroke) border-line sticky top-0 "
            "bg-glass backdrop-blur z-10"
        ),
        # Counter — "3 / 29" tabular-style. Subtle, secondary
        # information : muted text + small + tabular-nums so the
        # digits don't dance as the count changes.
        # The text size lives in ``sizes[<size>]["footer_counter"]`` — do
        # NOT put it back here: the slot and the table would overwrite
        # each other in an order Tailwind decides (traps.md).
        "footer_counter": (
            "shrink-0 text-muted tabular-nums"
        ),
        # Pills container — ``min-w-0`` lets pills wrap correctly
        # without overflowing.
        "header_pills": (
            "flex flex-wrap items-center gap-1 flex-1 min-w-0"
        ),
        # **Footer bar** — the commands, UNDER the list: counter on the
        # left, Select all / Clear on the right. Above the options they
        # sat between the search field and the list, the two things the
        # reader goes back and forth between. Sticky bottom, the mirror
        # of the header.
        "footer_bar": (
            "flex items-center gap-2 px-2 py-1.5 "
            "border-t-(length:--bz-stroke) border-line sticky bottom-0 "
            "bg-glass backdrop-blur z-10"
        ),
        # Actions container — right-aligned, small gap.
        "footer_actions": (
            "shrink-0 inline-flex items-center gap-1 ms-auto"
        ),
        # Select all — primary action. Subtle by default (no
        # background), primary tint on hover so the constructive
        # nature reads at a glance.
        "footer_btn_primary": (
            "inline-flex items-center px-2 py-1 rounded-selector "
            "font-medium text-(--bz-text) "
            "hover:bg-(--bz-bg) cursor-pointer "
            "outline-none focus-visible:ring-2 "
            "focus-visible:ring-(--bz-focus)"
        ),
        # Clear — destructive action. Muted by default so it
        # doesn't compete visually with Select all ; error tint on
        # hover so the destructive intent is clear before clicking.
        "footer_btn_muted": (
            "bz-c-error inline-flex items-center px-2 py-1 rounded-selector "
            "font-medium text-muted "
            "hover:bg-error-wash hover:text-(--bz-text) "
            "cursor-pointer outline-none focus-visible:ring-2 "
            "focus-visible:ring-error-ring"
        ),
        "option": (
            "flex items-center w-full text-start "
            "px-3 py-2 cursor-pointer outline-none "
            # No fade: a row lights at once and goes out at once — sliding
            # down a list, the previous row would trail behind the pointer.
            # As in a native menu.
            "disabled:opacity-50 disabled:cursor-not-allowed"
        ),
        # Neutral : the hovered / keyboard row wears a control's
        # ``interface`` against the panel's ``surface``. An accent here
        # read as "picked" — hovered and picked looked alike.
        "option_active": "bg-interface",
        # Single mode only : the current value's tint. Keyed on
        # ``aria-selected`` so the variant outranks ``option_active``'s
        # plain ``bg-interface`` when the cursor sits on it. Multi mode
        # leaves it out — its tick (or box) already says "picked", and a
        # list picked through would read as one tinted block.
        "option_current": "aria-selected:bg-(--bz-bg)",
        # A picked option's tick (multi mode). ``ml-auto`` pushes it to
        # the right edge without touching the label's alignment. The
        # glyph's size lives in ``sizes[<size>]["check_icon_size"]`` — an
        # icon is sized in ``text-*``, never in ``w-``/``h-`` (traps.md).
        "option_check": "shrink-0 ms-auto text-(--bz-text)",
        # The filter shape's checkbox (multi + custom ``trigger=``). Same
        # recipe as ``ui.checkbox``'s box, keyed on the option's
        # ``aria-selected`` (``group`` is on the option) instead of a
        # native ``:checked`` — the option, not the box, is the control.
        # The glyph inside is ``text-transparent`` until picked. Its size
        # lives in ``sizes[<size>]["option_box"]``.
        "option_box": (
            "shrink-0 inline-flex items-center justify-center me-2 "
            "rounded-selector border-(length:--bz-stroke) border-line-strong "
            "bg-interface text-transparent transition-colors duration-200 "
            "group-aria-selected:bg-(--bz-solid) "
            "group-aria-selected:border-(--bz-solid) "
            "group-aria-selected:text-(--bz-on-solid)"
        ),
        "option_selected": "font-semibold text-(--bz-text)",
        # No-results placeholder.
        "empty": (
            "px-3 py-6 text-center text-muted"
        ),
    },
    # The full scale. The ``*_size`` keys are NOT classes: they are the
    # size tokens of the subcomponents (Badge for the pills, Icon for the
    # chevron / the cross), read by ``render()`` and passed to the
    # constructor. A convention taken from ``BADGE_THEME``, which already
    # carries ``icon_size`` / ``close_icon_size`` for the same reason:
    # without it, an ``xl`` combobox embeds ``sm`` pills.
    #
    # ⚠️ An icon is sized in ``text-*`` (through the Icon token), NEVER in
    # ``w-``/``h-`` — ``iconify-icon`` renders its glyph at 1em
    # (traps.md).
    #
    # ``md`` = the historical look, unchanged to the pixel.
    "variants": {
        "surface": {
            "trigger": "bg-surface border-(length:--bz-stroke) border-line-strong focus-within:border-(--bz-solid) focus-within:ring-2 focus-within:ring-(--bz-focus-soft) focus-within:ring-offset-2 focus-within:ring-offset-background has-[input:disabled]:bg-tint",
        },
        "ghost": {
            "trigger": "[[data-bz-keyboard]_&]:focus-within:ring-2 [[data-bz-keyboard]_&]:focus-within:ring-(--bz-focus) [[data-bz-keyboard]_&]:focus-within:ring-offset-2 [[data-bz-keyboard]_&]:focus-within:ring-offset-background",
        },
    },
    "sizes": {
        "xs": {
            "trigger": "min-h-7 px-2 py-0.5 text-xs",
            "input": "text-xs",
            "option": "text-xs",
            "check_icon_size": "xs",
            "option_box": "size-3",
            "box_icon_size": "xs",
            "panel": "max-h-48",
            "panel_free": "min-w-44 max-h-76",
            "empty": "text-xs",
            "footer_counter": "text-xs",
            "footer_btn_primary": "text-xs",
            "footer_btn_muted": "text-xs",
            "pill_size": "xs",
            "chevron_size": "xs",
            "clear_icon_size": "xs",
        },
        "sm": {
            "trigger": "min-h-8 px-3 py-0.5 text-sm",
            "input": "text-sm",
            "option": "text-sm",
            "check_icon_size": "xs",
            "option_box": "size-3.5",
            "box_icon_size": "xs",
            "panel": "max-h-52",
            "panel_free": "min-w-48 max-h-84",
            "empty": "text-sm",
            "footer_counter": "text-xs",
            "footer_btn_primary": "text-xs",
            "footer_btn_muted": "text-xs",
            "pill_size": "sm",
            "chevron_size": "xs",
            "clear_icon_size": "xs",
        },
        "md": {
            "trigger": "min-h-10 px-3 py-1.5 text-sm",
            "input": "text-sm",
            "option": "text-sm",
            "check_icon_size": "sm",
            "option_box": "size-4",
            "box_icon_size": "xs",
            "panel": "max-h-60",
            "panel_free": "min-w-56 max-h-96",
            "empty": "text-sm",
            "footer_counter": "text-xs",
            "footer_btn_primary": "text-xs",
            "footer_btn_muted": "text-xs",
            "pill_size": "md",
            "chevron_size": "sm",
            "clear_icon_size": "xs",
        },
        "lg": {
            "trigger": "min-h-12 px-4 py-2 text-base",
            "input": "text-base",
            "option": "text-base",
            "check_icon_size": "md",
            "option_box": "size-5",
            "box_icon_size": "sm",
            "panel": "max-h-72",
            "panel_free": "min-w-64 max-h-96",
            "empty": "text-base",
            "footer_counter": "text-sm",
            "footer_btn_primary": "text-sm",
            "footer_btn_muted": "text-sm",
            "pill_size": "lg",
            "chevron_size": "md",
            "clear_icon_size": "sm",
        },
        "xl": {
            "trigger": "min-h-14 px-5 py-2.5 text-lg",
            "input": "text-lg",
            "option": "text-lg",
            "check_icon_size": "lg",
            "option_box": "size-6",
            "box_icon_size": "md",
            "panel": "max-h-80",
            "panel_free": "min-w-72 max-h-104",
            "empty": "text-lg",
            "footer_counter": "text-base",
            "footer_btn_primary": "text-base",
            "footer_btn_muted": "text-base",
            "pill_size": "xl",
            "chevron_size": "lg",
            "clear_icon_size": "sm",
        },
    },
}
