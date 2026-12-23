"""``Calendar`` — month-grid date picker, single or range.

Standalone primitive used directly OR wrapped by
``ui.date_picker`` / ``ui.date_range_picker``. Renders as a
**`<bz-calendar>` custom element** (cf. ``bretzel/components/inputs/calendar/calendar.js``)
which owns its internal day-grid state ; configuration lives in
observed HTML attributes that idiomorph can morph freely on every
server refresh. Each attribute change triggers
``attributeChangedCallback`` in JS, which re-renders the internal
day grid.

This is the Web Component escape hatch documented in
``02_morph_hook.js`` philosophy : stateful widgets where the
"scope init-once" friction with idiomorph is intractable get to be
custom elements with their own attribute observers. Iconify-icon
already follows this pattern.

DatePicker and DateRangePicker are not custom elements: their root is a
``<div>`` that hosts a ``<bz-calendar>`` and syncs with it through
``bz-effect`` + ``setAttribute``.

Two modes :

- ``picker`` (default) : single date pick. ``value: date`` (or ``None``).
- ``range`` : start + end pick. ``value: tuple[date, date]`` (or ``None``).
  First click sets start ; second click closes the range. Hovering
  between the two highlights the preview.

Form integration : ``AUTONAME_FROM = "value"`` derives the HTML
``name`` from the bound field. A hidden ``<input type="hidden">``
child of ``<bz-calendar>`` serialises the value (ISO ``YYYY-MM-DD``
for single, JSON-stringified ISO pair for range) and the relocated
change handler rides onto it.

Runtime notes :

- Only the Python plumbing AROUND ``<bz-calendar>`` is framework-wired ;
  the custom element itself (day grid, range preview, dispatch,
  ``bz-set`` / ``bz-prev-month`` / ``bz-next-month`` listeners,
  ``$bz.state`` write-back) is untouched.
- The root's header coordination state is ``bz-data="{year, month}"``.
  ``bz-attr:month`` propagates a header dropdown / prev-next click onto
  the observed ``month`` attribute, firing ``attributeChangedCallback`` ;
  ``bz-on:month-change`` syncs the element's internal nav back into
  ``year`` / ``month``.
- The inline month / year dropdowns use their own ``bz-data="{open:
  false}"`` + ``bz-init`` clickOutside/escapeKey dismiss.
- A server-callable ``on_change`` is relocated to the hidden input
  (which fires a bubbling synthetic ``change``) ; a string ``on_change``
  rides ``bz-on:change`` on the root (the synthetic ``change`` bubbles).

Imperative API (cf. ``imperative-api.md``) :

- ``.set(value)`` — write-through binding if any, else dispatches
  ``bz-set`` CustomEvent on the element (the custom element listens
  for it and updates its state).
- ``.clear()`` — write ``None`` / empty pair.
- ``.focus()`` / ``.blur()`` — focus the first focusable day cell.
- ``.next_month()`` / ``.prev_month()`` — dispatch ``bz-next-month`` /
  ``bz-prev-month`` CustomEvent on the element.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    ComponentUsageError,
    reactive_prop,
    stamp_display_none,
)
from bretzel.components.base.commands import ValueCommands
from bretzel.components.base.field_wiring import relocate_handlers
from bretzel.components.base.overlay_wiring import anchored_dismiss_init
from bretzel.components.base.scope_wiring import bool_attr, server_sync_marker
from bretzel.components.base.theme_values import theme_context
from bretzel.components.inputs._wiring import date_to_iso, month_to_ym
from bretzel.components.inputs.calendar.theme import CALENDAR_THEME
from bretzel.core.escape import escape_html, escape_js
from bretzel.core.tree import Element, HtmlNode, Node
from bretzel.render import template, text
from bretzel.render.shared_parts import PART_ATTR, share_part
from bretzel.state.scopes.client import ClientAction

# ───────────────────────────────────────────────────────────────────────────
# Public defaults — English month/weekday names (Sunday-canonical order)
# ───────────────────────────────────────────────────────────────────────────


DEFAULT_WEEKDAY_NAMES_SUN_FIRST: tuple[str, ...] = (
    "Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat",
)
"""Weekday names indexed by ``Date.getDay()`` (0 = Sunday, … 6 = Saturday).

``week_start=`` rotates this tuple at render time. Override per call site
via ``weekday_names=`` (still in Sunday-first order, the rotation is the
component's job)."""

DEFAULT_MONTH_NAMES: tuple[str, ...] = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
"""Month names indexed 0..11 — matches ``Date.getMonth()``."""


# ───────────────────────────────────────────────────────────────────────────
# Pure helpers — exposed for tests, SSR, and custom date pickers
# ───────────────────────────────────────────────────────────────────────────


def compute_month_grid(
    year: int,
    month: int,
    weekstart: int = 1,
    today: _dt.date | None = None,
) -> list[list[dict[str, Any]]]:
    """Return 6 rows × 7 cells covering the displayed month.

    Mirror of the JS computation inside ``<bz-calendar>`` — used for
    SSR-rendered initial DOM and for tests."""
    weekstart = weekstart % 7
    today = today or _dt.date.today()
    first = _dt.date(year, month, 1)
    first_dow_sun = (first.weekday() + 1) % 7
    offset = (first_dow_sun - weekstart) % 7
    grid: list[list[dict[str, Any]]] = []
    for week in range(6):
        row: list[dict[str, Any]] = []
        for col in range(7):
            cell_date = first + _dt.timedelta(days=week * 7 + col - offset)
            row.append({
                "date": cell_date,
                "in_current_month": cell_date.month == month,
                "is_today": cell_date == today,
            })
        grid.append(row)
    return grid


def format_month_label(
    year: int,
    month: int,
    month_names: tuple[str, ...] | list[str] | None = None,
) -> str:
    """``"<MonthName> <Year>"`` (e.g. ``"March 2026"``)."""
    names = month_names or DEFAULT_MONTH_NAMES
    return f"{names[month - 1]} {year}"


def rotate_weekday_names(
    weekday_names: tuple[str, ...] | list[str] | None = None,
    weekstart: int = 1,
) -> list[str]:
    """Return the 7 weekday names rotated so ``weekstart`` comes first."""
    names = list(weekday_names or DEFAULT_WEEKDAY_NAMES_SUN_FIRST)
    weekstart = weekstart % 7
    return names[weekstart:] + names[:weekstart]


def _date_to_iso(value: Any) -> str:
    """``Calendar``'s date coercion — the shared one, bound to this
    component's name for the error message."""
    return date_to_iso(value, owner="Calendar")


#: The format the grid compares: ``YYYY-MM-DD``, exactly.
_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def normalise_marks(marks: Any) -> dict[str, int]:
    """``marks=`` → ``{"2026-08-14": 3}``, in both of its call shapes.

    Two shapes because both needs exist, and the simpler one must not
    pay for the other:

    - an ITERABLE of dates — "those days have something";
    - a DICTIONARY date → integer — "that day has three".

    The integer covers the boolean, so a single prop is enough. It is
    not drawn (a dot stays a dot, at a 24 px cell one more digit would be
    illegible) but it is ANNOUNCED — the cell's accessible name carries
    it, and a hover shows it.

    A zero count removes the mark rather than setting an empty one: a
    dictionary built by a ``Counter`` contains some, and raising on them
    would force every caller to filter it.
    """
    if not marks:
        return {}
    pairs = (
        marks.items() if hasattr(marks, "items")
        else ((day, 1) for day in marks)
    )
    out: dict[str, int] = {}
    for day, count in pairs:
        iso = _date_to_iso(day)
        # ⚠️ ``date_to_iso`` returns a string AS IS — that is what lets
        # a client binding through, and it is intended over there. Here
        # the key ends up in a dictionary indexed by date: a free string
        # would match no cell there, in silence. So we check the SHAPE.
        if not _ISO_DAY.fullmatch(iso or ""):
            raise ComponentUsageError(
                f"marks: {day!r} is not a date. Expected a "
                f"``datetime.date`` or an ISO ``YYYY-MM-DD`` string."
            )
        if not isinstance(count, int) or isinstance(count, bool):
            # ``bool`` is an ``int`` in Python, and ``{day: True}`` is a
            # credible typo for ``[day]``. Letting it through would put
            # "1" on screen without anybody wanting it.
            raise ComponentUsageError(
                f"marks[{day!r}] must be an integer, got {count!r}. "
                f"For a plain \"something happens here\", pass a list of "
                f"dates rather than a dictionary."
            )
        if count < 0:
            raise ComponentUsageError(
                f"marks[{day!r}] = {count}: a negative count has no "
                f"possible render."
            )
        if count:
            out[iso] = count
    return dict(sorted(out.items()))


def _disabled_dates_to_iso(
    disabled_dates: list[_dt.date] | None,
) -> list[str]:
    return [_date_to_iso(d) for d in (disabled_dates or [])]


# ───────────────────────────────────────────────────────────────────────────
# Component
# ───────────────────────────────────────────────────────────────────────────


# ``week`` (August 2026) returns a SCALAR DATE like ``picker`` — the
# first day of the clicked week, according to ``weekstart``. It
# therefore borrows the same serialisation branch, and differs only in
# what the custom element does with the click (snapping to the start of
# the week) and in its highlighting (the whole row, rendered with the
# band vocabulary ALREADY written for ``range`` — a week IS a closed
# range of seven days).
#
# ``month`` (August 2026) is the only mode that does NOT render days: a
# 12-cell year grid, and a value in ``"YYYY-MM"``. The header's arrows
# move by a YEAR there, and the month selector is removed — it would
# duplicate the grid itself.
#: Ceiling of the year-jump menu. The default, with no ``min`` and no
#: ``max``, is today ± 10 years — that is 21 entries. 200 lets through
#: ALL real uses (a birth date goes back ~120 years, a historical
#: register a few centuries) and cuts the pathological case, which is
#: not a use: a 1,900-year span comes from a malformed ``min``, not from
#: somebody who wants those years.
#:
#: Guarded by ``tests/consistency/test_a_year_dropdown_stays_bounded.py``.
MAX_YEARS_IN_DROPDOWN = 200

_VALID_MODES = ("picker", "range", "week", "month")


class Calendar(ValueCommands, Component):
    """A calendar shown in the page, to pick a day, a range of days, a week or a month.

    Args:
        value: The picked date (a ``date`` or an ISO string such as
            ``"2026-12-24"``), a ``(start, end)`` pair in ``"range"`` mode or a
            ``"YYYY-MM"`` string in ``"month"`` mode; bind it to a state field
            to read it back.
        mode: What one picks: ``"picker"`` a day (the default), ``"range"`` a
            start and an end, ``"week"`` a whole week, given as its first day,
            or ``"month"`` a month from a grid of twelve.
        min: The earliest date one can pick, a ``date`` or an ISO string; the
            days before it are greyed out.
        max: The latest date one can pick, a ``date`` or an ISO string; the
            days after it are greyed out.
        disabled_dates: Days that cannot be picked, as a list of dates; they
            are greyed out.
        marks: Days marked with a small dot: a list of dates, or a dict of date
            to count, the count being read out by screen readers.
        month: The month shown, as a ``date`` or ISO string of any day in it;
            bound to a state field, it follows the arrows and menus. Without
            it, the month of ``value``, else the current month.
        week_start: The first day of the week: ``0`` for Sunday, ``1`` for
            Monday (the default), up to ``6`` for Saturday.
        weekday_names: Seven short day names, Sunday first, in place of the
            ones the browser writes in the page's language.
        month_names: Twelve month names, January first, in place of the ones
            the browser writes in the page's language.
        required: Marks the date as required in the form data; nothing checks
            it in the browser, so check it in your server code.
        name: The field name the date is sent under in a form. Without it, the
            name of the state field bound to ``value``.
        on_month_change: What runs when the shown month changes, by the arrows
            or the month and year menus: a Python function on the server, a
            client action in the browser, or a list of them.
    """

    THEME: ClassVar[dict[str, Any]] = CALENDAR_THEME
    THEME_KEY: ClassVar[str] = "calendar"
    #: Retired names, refused with the new one (``attrs.split_kwargs``).
    RENAMED_PROPS: ClassVar[dict[str, str]] = {"weekstart": "write ``week_start=``."}
    DEFAULT_TAG: ClassVar[str] = "bz-calendar"
    IS_CONTAINER: ClassVar[bool] = False
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = (
        "value", "month", "min", "max", "disabled",
    )
    EMPTY_VALUE: ClassVar[None] = None
    # ``next_month`` / ``prev_month`` are declared here because the
    # documentation's ``ui.*`` catalogue enumerates this ClassVar. Same
    # idiom as NumberInput's ``increment`` / ``decrement``.
    IMPERATIVE: ClassVar[tuple[str, ...]] = (
        "set", "clear", "focus", "blur", "next_month", "prev_month",
    )
    # What a carrier (a second server handler) listens to.
    DOM_EVENTS: ClassVar[dict[str, str]] = {"month_change": "month-change"}
    EVENTS: ClassVar[tuple[str, ...]] = (
        "change", "month_change", "focus", "blur",
    )

    name: str | None = reactive_prop(default=None, emit_attr=False)
    # BINDABLE props ride emit_attr=True so a ``value=binding`` /
    # ``month=binding`` / etc. registers as ``bz-attr:<attr>="$bz.state.…"``
    # — the directive mutates the HTML attribute when the bound state
    # changes, which fires the custom element's ``attributeChangedCallback``
    # and re-renders. Final attribute values for non-trivial shapes (range
    # JSON, ISO dates) are overridden manually below ``emit_attrs()``.
    value: Any = reactive_prop(default=None, writes=True, names_field=True)
    month: Any = reactive_prop(default=None, writes=True, scope_keys=("year", "month"))
    min: Any = reactive_prop(default=None)
    max: Any = reactive_prop(default=None)
    disabled: bool = reactive_prop(default=False)
    # Non-bindable / design-time props : ``emit_attr=False``
    # because they're either irrelevant to the custom element
    # (color/size — encoded in the data-bz-theme blob) or carried
    # via dedicated attributes set explicitly in ``render()``
    # (mode/weekstart/required which never bind).
    mode: str = reactive_prop(default="picker", emit_attr=False, steps=_VALID_MODES)
    week_start: int = reactive_prop(default=1, emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    required: bool = reactive_prop(default=False, emit_attr=False)

    #: Set by a picker on the calendar of its panel: the expression that
    #: says the panel is open. Such a calendar shares its header with the
    #: page (``render/shared_parts.py``) and clones it when that turns true.
    #: Not a prop: an inline ``ui.calendar`` is always visible.
    _shared_chrome_when: str | None = None

    def __init__(
        self,
        *,
        value: Any = None,
        mode: str | None = None,
        min: Any = None,
        max: Any = None,
        disabled_dates: list[_dt.date] | None = None,
        marks: Any = None,
        month: Any = None,
        week_start: int | None = None,
        weekday_names: list[str] | None = None,
        month_names: list[str] | None = None,
        color: str | None = None,
        size: str | None = None,
        disabled: bool | None = None,
        required: bool | None = None,
        name: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_month_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_focus: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_blur: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # ``None`` when the caller said nothing — and most certainly
        # NOT the English table, which would render "August / MON TUE
        # WED" to every app whatever its language, and leave passing the
        # 19 strings AT EVERY MOUNT as the only handle. With no explicit
        # list, it is the browser that names, from ``<html lang>`` — cf.
        # ``locale.js``.
        self._weekday_names = list(weekday_names) if weekday_names else None
        self._month_names = list(month_names) if month_names else None
        if self._weekday_names is not None and len(self._weekday_names) != 7:
            raise ComponentUsageError(
                f"weekday_names must have 7 entries, got "
                f"{len(self._weekday_names)}"
            )
        if self._month_names is not None and len(self._month_names) != 12:
            raise ComponentUsageError(
                f"month_names must have 12 entries, got "
                f"{len(self._month_names)}"
            )
        self._disabled_dates = list(disabled_dates or [])
        self._marks = normalise_marks(marks)

        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            name=name, value=value, month=month,
            mode=mode, min=min, max=max,
            week_start=week_start,
            color=color, size=size,
            disabled=disabled, required=required,
            on_change=on_change,
            on_month_change=on_month_change,
            on_focus=on_focus,
            on_blur=on_blur,
            **kwargs,
        )

    # ── Imperative write-only API ─────────────────────────────────────

    def set(self, value: Any) -> str:
        if isinstance(value, _dt.date):
            is_month = self._reactive_values.get("mode") == "month"
            value = month_to_ym(value, owner="Calendar") if is_month else value.isoformat()
        elif isinstance(value, (list, tuple)):
            value = [
                v.isoformat() if isinstance(v, _dt.date) else v
                for v in value
            ]
        return self._value_command(value)

    def focus(self) -> ClientAction:
        return ClientAction(f"document.getElementById('{escape_js(self.id)}').focus()")

    def blur(self) -> ClientAction:
        return ClientAction(f"document.getElementById('{escape_js(self.id)}').blur()")

    def next_month(self) -> ClientAction:
        binding = self._binding_metadata.get("month")
        if binding is not None:
            return ClientAction(
                # ``$bz.dates.addMonths`` and not ``new Date(iso)``: an ISO
                # string is read as UTC midnight, which is the PREVIOUS day
                # west of Greenwich — the month could land one off.
                f"{binding.binding_path()} = $bz.dates.addMonths("
                f"{binding.binding_path()}, 1)"
            )
        return self._dispatch_command("bz-next-month")

    def prev_month(self) -> ClientAction:
        binding = self._binding_metadata.get("month")
        if binding is not None:
            return ClientAction(
                # ``$bz.dates.addMonths`` and not ``new Date(iso)``: an ISO
                # string is read as UTC midnight, which is the PREVIOUS day
                # west of Greenwich — the month could land one off.
                f"{binding.binding_path()} = $bz.dates.addMonths("
                f"{binding.binding_path()}, -1)"
            )
        return self._dispatch_command("bz-prev-month")

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        _theme, slots, _sizes, size_key, color = theme_context(self)
        # The row's settings (``chevron``) and the two steps reused on
        # purpose elsewhere (``nav_button`` on the prev/next buttons,
        # ``month_label`` on the month-mode trigger). Its slot classes
        # reach the slots through ``compose_class``.
        size_map = self._size_row() or {}
        mode = self._reactive_values.get("mode") or "picker"
        is_range = mode == "range"
        is_month_mode = mode == "month"
        ws_raw = self._reactive_values.get("week_start")
        weekstart = (
            int(ws_raw) if ws_raw not in (None, "") else 1
        ) % 7
        disabled = bool(self._reactive_values.get("disabled"))
        required = bool(self._reactive_values.get("required"))
        # When ``disabled`` rides a ClientBinding, the header controls
        # (nav arrows + month/year dropdowns) are rendered ONCE at SSR —
        # a frozen literal ``disabled=False`` would leave them live while
        # the binding flips True (the exact Client-playground bug). Pass
        # the binding through so IconButton / the dropdown triggers emit
        # ``bz-attr:disabled`` and toggle reactively ; fall back to the
        # resolved bool for the literal / design-time case.
        disabled_binding = self._binding_metadata.get("disabled")
        disabled_prop: Any = (
            disabled_binding if disabled_binding is not None else disabled
        )
        # The dropdown triggers are raw ``<button>`` (not a Component) so
        # they can't take ``disabled_prop`` directly — spread this instead :
        # a reactive ``bz-attr:disabled`` when bound, a static ``disabled``
        # for the literal case. ``disabled:`` (Tailwind) applies natively
        # on a ``<button>`` so the cursor/opacity feedback follows.
        if disabled_binding is not None:
            _header_disable_attrs: dict[str, Any] = {
                "bz-attr:disabled": self.path_of(disabled_binding)
            }
        elif disabled:
            _header_disable_attrs = {"disabled": True}
        else:
            _header_disable_attrs = {}

        # ── Compose theme classes once ────────────────────────────
        cell_class = self.compose_class("day_cell")
        mark_class = self.compose_class("day_mark")
        nav_class = self.compose_class("nav_button")
        label_class = self.compose_class("month_label")
        weekday_class = self.compose_class("weekday")
        chevron_class = (
            "inline-flex shrink-0 justify-center items-center "
            f"align-middle text-current {size_map.get('chevron', 'text-sm')}"
        )

        # Hand the full slot map to the custom element so its JS
        # re-render uses the SAME classes Python composed here. Single
        # source of truth — Python computes, JS executes.
        theme_blob = {
            "header": slots.get("header", ""),
            "month_label": label_class,
            "nav_button": nav_class,
            "weekday_row": slots.get("weekday_row", ""),
            "weekday": weekday_class,
            "week_row": slots.get("week_row", ""),
            "day_cell": cell_class,
            "day_mark": mark_class,
            "chevron_class": chevron_class,
            # ``month`` mode's year grid. Composed here like the
            # others — Python composes, JS executes — so that the same
            # source of truth serves both kinds of grid.
            "month_grid": slots.get("month_grid", ""),
            "month_cell": self.compose_class("month_cell"),
        }

        # ── Determine initial displayed month ─────────────────────
        # Priority : explicit ``month=`` → the SELECTED value's month →
        # today. Opening on the value's month (not today's) is what every
        # date picker does — otherwise a calendar built with a value in
        # another month paints today's grid and the selection is invisible
        # (the "value in June, grid shows July" bug that false-FAILed the
        # clear / focus function tests). A bound value (client/server) is
        # not a literal here, so it correctly falls through to today.
        month_raw = self._reactive_values.get("month")
        if isinstance(month_raw, _dt.date):
            initial_displayed = month_raw.replace(day=1)
        elif isinstance(month_raw, str) and month_raw:
            initial_displayed = _dt.date.fromisoformat(month_raw).replace(day=1)
        else:
            seed = self._reactive_values.get("value")
            if isinstance(seed, (list, tuple)):        # range → open on start
                seed = seed[0] if seed else None
            if isinstance(seed, str) and seed:
                try:
                    # ``month`` mode's value is ``"YYYY-MM"``.
                    seed = _dt.date.fromisoformat(
                        f"{seed}-01" if len(seed) == 7 else seed)
                except ValueError:
                    seed = None
            seed = seed if isinstance(seed, _dt.date) else None
            initial_displayed = (seed or _dt.date.today()).replace(day=1)

        # ── Initial value (ISO string for picker, JSON pair for range) ─
        raw_value = self._reactive_values.get("value")
        if is_range:
            if isinstance(raw_value, (list, tuple)) and len(raw_value) == 2:
                initial_range_start = _date_to_iso(raw_value[0])
                initial_range_end = _date_to_iso(raw_value[1])
                initial_value_attr = json.dumps(
                    [initial_range_start, initial_range_end]
                )
            else:
                initial_range_start = ""
                initial_range_end = ""
                initial_value_attr = ""
            initial_picker = ""
        elif mode == "month":
            initial_picker = month_to_ym(raw_value, owner="Calendar")
            initial_value_attr = initial_picker
            initial_range_start = ""
            initial_range_end = ""
        else:
            initial_picker = _date_to_iso(raw_value) if raw_value else ""
            initial_value_attr = initial_picker
            initial_range_start = ""
            initial_range_end = ""

        value_binding = self._binding_metadata.get("value")
        month_binding = self._binding_metadata.get("month")

        # ── Event handling ─────────────────────────────────────────
        # A **server-callable** ``on_change`` lands its native HTMX
        # action bundle (``hx-post`` + ``hx-trigger`` + …) on the root
        # via ``emit_attrs`` ; relocate the whole bundle to the hidden
        # input — the dispatcher reads ``name`` + ``value`` from the
        # source element to build form data, and those live on the
        # hidden input. The custom element fires a bubbling synthetic
        # ``change`` on the hidden input whenever the value mutates, so
        # ``hx-trigger="change"`` fires there. (Mirror of Select's
        # change relocation.)
        #
        # A **string** ``on_change`` rides ``bz-on:change`` ; it stays
        # on the ``<bz-calendar>`` root because the synthetic ``change``
        # bubbles up to the root where the listener catches it (no
        # name/value read needed for a client string handler).
        #
        # ``month_change`` is dispatched as a CustomEvent on the root.
        # ``emit_attrs`` already produced ``bz-on:month_change`` (string)
        # or the HTMX bundle keyed on ``month_change`` ; rename to the
        # kebab event name ``month-change`` the custom element actually
        # dispatches.
        root_attrs = self.emit_attrs()
        # Autoname (base ``emit_attrs``) injects ``name`` onto the root,
        # but the form-data carrier is the hidden ``<input>`` below
        # (``name`` is derived independently a few lines down). Release it
        # from the ``<bz-calendar>`` root so the name lives in one place.
        self.release_root_attr("name", root_attrs)
        relocated_to_hidden: dict[str, Any] = {}
        # ``client_stays``: a string handler needs no hidden input, which
        # only exists for a name or a server handler.
        relocate_handlers(
            root_attrs,
            {"change": relocated_to_hidden, "month_change": (root_attrs, "month-change")},
            client_stays=("change",),
        )

        # ── Form-data name (autoname) ─────────────────────────────
        fallback = "value" if relocated_to_hidden else None
        name = self._reactive_values.get("name") or self._derive_field_name() or fallback

        # ── Hidden input (form-data carrier) ──────────────────────
        hidden_nodes: list[Node] = []
        if name or relocated_to_hidden:
            hidden_attrs: dict[str, Any] = {
                "type": "hidden",
                "value": initial_value_attr,
            }
            if name:
                hidden_attrs["name"] = str(name)
            if required:
                hidden_attrs["required"] = True
            hidden_attrs.update(relocated_to_hidden)
            hidden_nodes.append(
                Element(tag="input", attrs=hidden_attrs, children=())
            )

        # ── SSR initial DOM : header + weekday row + EMPTY grid ─────
        # Day cells are NOT pre-rendered in HTML — the custom element
        # fills them on ``connectedCallback`` via the same code path
        # as subsequent ``attributeChangedCallback`` re-renders.
        # Single render path (JS) means : no drift between SSR layout
        # and runtime layout, smaller HTML payload, and the Tailwind
        # safelist already covers the day-cell classes from the
        # Reference card's color/size demos. Visual : the calendar
        # outline paints immediately, the grid cells appear when the
        # runtime script runs.
        #
        # ⚠️ With no explicit ``weekday_names=``, the WEEKDAY row leaves
        # as seven EMPTY ``<div>``
        # carrying a ``bz-text`` — their names come from ``Intl``, which
        # only the browser has. It therefore appears with the grid, not
        # before. That is the price of a calendar that speaks the app's
        # language, and it is only paid on the default path: an explicit
        # list is always rendered server-side.
        min_raw = self._reactive_values.get("min")
        max_raw = self._reactive_values.get("max")
        min_iso = _date_to_iso(min_raw)
        max_iso = _date_to_iso(max_raw)
        disabled_iso_set = set(
            _disabled_dates_to_iso(self._disabled_dates)
        )

        # ── Python-rendered header : prev IconButton, month dropdown,
        #    year dropdown, next IconButton. We build the dropdowns
        #    inline as Elements (not via ui.dropdown) because :
        #    1. ui.dropdown re-renders the trigger Component internally,
        #       wiping any ``bz-text`` patch we apply to the trigger
        #       Element — labels would never become reactive ;
        #    2. we want a guaranteed ``max-h-64 overflow-y-auto`` on
        #       the panel so 21 year items + tall calendars scroll
        #       cleanly instead of running off the page.
        #    The state still lives in the ``<bz-calendar>`` root's
        #    ``bz-data="{year, month}"`` (see below) ; each inline
        #    dropdown adds its own ``open`` flag.
        from bretzel.components.actions.icon_button import (
            IconButton as _IconButton,
        )
        from bretzel.core.tree import TextNode as _TextNode

        today_year_for_range = _dt.date.today().year
        if isinstance(min_raw, _dt.date):
            year_min_hd = min_raw.year
        elif min_iso:
            year_min_hd = int(min_iso.split("-")[0])
        else:
            year_min_hd = today_year_for_range - 10
        if isinstance(max_raw, _dt.date):
            year_max_hd = max_raw.year
        elif max_iso:
            year_max_hd = int(max_iso.split("-")[0])
        else:
            year_max_hd = today_year_for_range + 10
        year_min_hd = min(year_min_hd, initial_displayed.year)
        year_max_hd = max(year_max_hd, initial_displayed.year)

        # ── The year grid is BOUNDED ────────────────────────────────
        #
        # The menu below renders one ``<button>`` per year, hard in the
        # DOM. With no ceiling, the span comes as is from ``min`` /
        # ``max`` — and ``int("137".split("-")[0])`` is the year 137. The
        # server render stays instant; it is the BROWSER that chokes on
        # the result.
        #
        # ⚠️ Bounding changes NOTHING about the constraint: ``min`` /
        # ``max`` still decide which dates are selectable. This menu is a
        # JUMP affordance, and a jump is not chosen from a list that long
        # — beyond that, you type the date.
        #
        # The window is CENTRED on the displayed year, not truncated at
        # one end: truncating the end would make the menu useless for
        # somebody who has just opened the calendar on 1912.
        span = year_max_hd - year_min_hd + 1
        if span > MAX_YEARS_IN_DROPDOWN:
            half = MAX_YEARS_IN_DROPDOWN // 2
            anchor = initial_displayed.year
            lo = max(year_min_hd, anchor - half)
            hi = min(year_max_hd, lo + MAX_YEARS_IN_DROPDOWN - 1)
            # If the anchor is near the top of the span, ``hi`` has
            # been clipped by ``year_max_hd``: we take the room back at
            # the bottom.
            lo = max(year_min_hd, hi - MAX_YEARS_IN_DROPDOWN + 1)
            year_min_hd, year_max_hd = lo, hi

        # In ``month`` mode the grid shows a whole YEAR, so the arrows
        # move by a year — otherwise they would change nothing visible,
        # the grid not depending on the displayed month.
        # Every gesture that changes the displayed month says so, as the
        # element's own navigation does (``_dispatchMonthChange``):
        # otherwise the header's arrows and pickers would move the month
        # in the signals and emit nothing, and ``on_month_change`` would
        # never fire.
        said = "; $dispatch('month-change', {year: year, month: month + 1})"
        # A ``ClientAction``: the framework writes it, so the button's
        # refusal of a script attribute lets it by.
        prev_step = ClientAction(("year -= 1" if is_month_mode else (
            "month === 0 ? (year -= 1, month = 11) : (month -= 1)"
        )) + said)
        next_step = ClientAction(("year += 1" if is_month_mode else (
            "month === 11 ? (year += 1, month = 0) : (month += 1)"
        )) + said)
        # ``shrink-0``: without it the arrow SHRINKS when the
        # month's label is long. Its right edge is fixed, so its LEFT
        # edge moves: you click, the target slips away. It is the
        # label that must give, never the command.
        # The size comes from the CALENDAR's theme, not from
        # IconButton's: its ``md`` step is 40 px where this theme
        # declares 32 (``nav_button: w-8``), and the difference would
        # make the header overflow. Passed in ``classes=``, it wins
        # over IconButton's own size by the class merge
        # (``theme/class_merge.py``), with no ``!``.
        # ``min-w-fit min-h-fit``: the box is in density steps, the
        # chevron in text steps — at 2.4 px a step the ``xl`` glyph
        # (32 px) would stick out of its 28.8 px box. The steps stay
        # the size; the glyph is the floor.
        nav_classes = "shrink-0 min-w-fit min-h-fit " + size_map.get("nav_button", "")
        prev_btn = _IconButton(
            "chevron-left",
            variant="ghost",
            size=size_key,
            color=color,
            disabled=disabled_prop,
            classes=nav_classes,
            **{
                "bz-on:click": prev_step,
                "aria-label": text(
                    "calendar.previous_year" if is_month_mode
                    else "calendar.previous_month"
                ),
            },
        )
        Component._detach_from_parent(prev_btn)
        next_btn = _IconButton(
            "chevron-right",
            variant="ghost",
            size=size_key,
            color=color,
            disabled=disabled_prop,
            classes=nav_classes,
            **{
                "bz-on:click": next_step,
                "aria-label": text(
                    "calendar.next_year" if is_month_mode
                    else "calendar.next_month"
                ),
            },
        )
        Component._detach_from_parent(next_btn)

        # Trigger button classes : ghost button look, small label,
        # gap before the chevron, focus ring. The ring reads the colour
        # bridge (``--bz-focus``), like the other slots, matching the
        # prev/next IconButtons and the wrapping date_picker's frame.
        # The label's size comes from the size table (``month_label``),
        # like every other step of this component — it was a fixed
        # ``text-sm`` whatever ``size=`` said. ``tabular-nums``: every
        # year is then the same width.
        trigger_cls = (
            "inline-flex items-center gap-1 px-2 py-1 whitespace-nowrap "
            "rounded-selector font-medium text-text tabular-nums "
            f"{size_map.get('month_label', 'text-sm')} "
            "not-disabled:hover:bg-hover transition-colors "
            "disabled:opacity-40 disabled:cursor-not-allowed "
            "focus-visible:outline-none focus-visible:ring-2 "
            "focus-visible:ring-(--bz-focus)"
        )
        # Panel : absolute under the trigger, scrollable.
        #
        # FIELD cadence (75 ms): these two menus open INSIDE an already
        # open panel, so at the menu cadence (150) they would look
        # heavier than the surface carrying them. The fade in, the close
        # at once: ``overlay/dropdown/theme.py``. No ``py-1``: a hovered
        # row fills the panel to its edge, as the dropdown's.
        panel_cls = (
            "absolute top-full left-0 mt-1 z-10 min-w-[120px] "
            "max-h-64 overflow-y-auto "
            "rounded-box border border-line bg-surface shadow-lg "
            "transition-opacity duration-75 starting:opacity-0"
        )
        item_cls = (
            "flex items-center w-full px-3 py-1.5 text-sm cursor-pointer "
            "text-text not-disabled:hover:bg-interface "  # no fade: a row
            "outline-none focus-visible:bg-interface"
        )
        chevron_dropdown_cls = (
            "inline-flex shrink-0 text-current text-xs"
        )

        def _build_dropdown(
            label_expr: str,
            items: list[tuple[str, str]],
            aria_label: str,
            item_labels_are_expressions: bool = False,
            reserve_widest: bool = False,
        ) -> Element:
            """Build a self-contained dropdown :
            <div bz-data={open}><trigger><panel/items></div>.

            ``label_expr`` is a client expression for the trigger's
            ``bz-text`` (e.g. ``"(['Jan',...,'Dec'])[month]"`` or
            ``"year"``). ``items`` is a list of
            ``(label, on_click_expression)`` pairs.

            The panel starts hidden with a FOUC pre-stamp ; ``.stop`` is
            inlined as ``$event.stopPropagation()`` (no modifier grammar) ;
            dismiss (click-outside + Escape) rides the shared
            ``anchored_dismiss_init`` on ``$el``.

            ``reserve_widest``: the label is stacked on top of EVERY
            item's label, invisible (one grid cell, ``visibility:
            hidden``), so the trigger is as wide as the widest one
            whatever is displayed. That is what lets the root size itself
            on its content (``min-w-max``) without the month deciding the
            width, which would make the arrows jump.
            """
            label: Node = Element(
                tag="span",
                attrs={"bz-text": label_expr},
                children=(),
            )
            if reserve_widest:
                stacked = "col-start-1 row-start-1"
                ghosts: list[Node] = []
                for lbl, _ in items:
                    ghost_attrs: dict[str, Any] = {
                        "class": f"{stacked} invisible",
                        "aria-hidden": "true",
                    }
                    if item_labels_are_expressions:
                        ghost_attrs["bz-text"] = lbl
                        ghost_children: tuple[Node, ...] = ()
                    else:
                        ghost_children = (_TextNode(lbl),)
                    ghosts.append(Element(
                        tag="span", attrs=ghost_attrs, children=ghost_children,
                    ))
                # ``justify-items-end``: the name sits against its
                # chevron, the reserved slack on the arrow's side.
                label = Element(
                    tag="span",
                    attrs={"class": "grid justify-items-end"},
                    children=(
                        Element(
                            tag="span",
                            attrs={"class": stacked, "bz-text": label_expr},
                            children=(),
                        ),
                        *ghosts,
                    ),
                )
            trigger = Element(
                tag="button",
                attrs={
                    "type": "button",
                    # No ``min-w-0`` here nor on the wrapper: the root takes
                    # its content's width, so a trigger never has to shrink,
                    # and a label that could not truncate would overflow
                    # onto the year ("septembre2026").
                    "class": trigger_cls,
                    "aria-label": aria_label,
                    "bz-on:click": "$event.stopPropagation(); open = !open",
                    **_header_disable_attrs,
                },
                children=(
                    label,
                    Element(
                        tag="iconify-icon",
                        attrs={
                            "icon": "lucide:chevron-down",
                            "class": chevron_dropdown_cls,
                        },
                        children=(),
                    ),
                ),
            )
            item_nodes: list[Node] = []
            for lbl, on_click in items:
                item_attrs: dict[str, Any] = {
                    "type": "button",
                    "class": item_cls,
                    "bz-on:click": f"{on_click}; open = false",
                }
                # A FLAG rather than a label type: discriminating on
                # ``isinstance`` here looked, to the letter, like the
                # sorting of children by class that
                # ``test_a_parent_that_sorts_children_unwraps_them``
                # forbids — and it was right to say so, the pattern is
                # the same to within a hair.
                if item_labels_are_expressions:
                    item_attrs["bz-text"] = lbl
                    item_children: tuple[Node, ...] = ()
                else:
                    item_children = (_TextNode(lbl),)
                item_nodes.append(Element(
                    tag="button", attrs=item_attrs, children=item_children,
                ))
            panel_attrs: dict[str, Any] = {
                "class": panel_cls,
                "bz-show": "open",
                "role": "menu",
                # ``anchored_dismiss_init``'s contract: every overlay
                # that calls it MUST name its panel ``bzpanel``,
                # otherwise ``$refs.bzpanel`` walks up the scope's
                # prototype chain and resolves an ANCESTOR's panel.
                #
                # These dropdowns live in a ``<bz-calendar>`` which itself
                # lives in a ``date_picker``'s panel. Without this ref,
                # the month dropdown's ``clickOutside`` would consider THE
                # PICKER's panel as "inside", and a click on the calendar's
                # header would not close it.
                "bz-ref": "bzpanel",
            }
            # FOUC pre-stamp : the dropdown starts closed at SSR.
            stamp_display_none(panel_attrs)
            panel = Element(
                tag="div",
                attrs=panel_attrs,
                children=tuple(item_nodes),
            )
            return Element(
                tag="div",
                attrs={
                    "class": "relative inline-block",
                    "bz-data": "{open: false}",
                    "bz-init": anchored_dismiss_init("open"),
                },
                children=(trigger, panel),
            )

        # With no explicit list, the twelve names are COMPUTED by the
        # client: the server cannot produce them (Python's ``locale``
        # module is process-global state, and Babel would be a
        # dependency). The panel stays invisible until ``.bz-ready``, so
        # no flicker — it is the same guarantee that already covers the
        # grid, filled in JS.
        client_months = self._month_names is None
        if client_months:
            month_expr = "$bz.locale.monthName(month)"
            month_labels = [f"$bz.locale.monthName({mi})" for mi in range(12)]
        else:
            month_expr = f"({json.dumps(self._month_names)})[month]"
            month_labels = list(self._month_names)
        month_drop_el = _build_dropdown(
            label_expr=month_expr,
            items=[
                (label, f"month = {mi}{said}")
                for mi, label in enumerate(month_labels)
            ],
            aria_label=text("calendar.month"),
            item_labels_are_expressions=client_months,
            reserve_widest=True,
        )
        year_drop_el = _build_dropdown(
            label_expr="year",
            items=[
                (str(y), f"year = {y}{said}")
                for y in range(year_min_hd, year_max_hd + 1)
            ],
            aria_label=text("calendar.year"),
        )

        header_el = Element(
            tag="div",
            attrs={
                "data-bz-cal-header": "",
                "class": slots.get("header", ""),
            },
            # In ``month`` mode, the MONTH selector disappears: the
            # grid IS the month selector. Keeping it would make two
            # paths for the same gesture, one of which would have no
            # visible effect on the displayed grid.
            children=tuple(
                el for el in (
                    prev_btn.render(),
                    None if is_month_mode else month_drop_el,
                    year_drop_el,
                    next_btn.render(),
                ) if el is not None
            ),
        )

        # Same split as the months: named by the client for want of an
        # explicit list. The index is ``Date.getDay()``'s (Sunday = 0),
        # rotated here for ``weekstart`` — it is the component that
        # rotates, never the list (trap [14]).
        if self._weekday_names is None:
            # The INDICES rotate, exactly as the names rotate on the
            # other branch — same helper, so a single implementation of
            # the Sunday-first contract (trap [14]).
            weekday_html_parts = [
                f'<div class="{weekday_class}" '
                f'bz-text="$bz.locale.weekdayNames()[{i}]">'
                f'</div>'
                for i in rotate_weekday_names(list(range(7)), weekstart)
            ]
        else:
            weekday_html_parts = [
                # ``escape_html``: the names are the app's words (a
                # translation, a setting) — pasted raw they were markup.
                f'<div class="{weekday_class}">{escape_html(str(n))}</div>'
                for n in rotate_weekday_names(self._weekday_names, weekstart)
            ]
        weekdays_html = (
            f'<div data-bz-cal-weekdays class="{slots.get("weekday_row", "")}">'
            f'{"".join(weekday_html_parts)}'
            f'</div>'
        )
        # Empty grid container — JS fills via insertAdjacentHTML at
        # connectedCallback. A morph RE-EMPTIES it (the children go back
        # to the server version) without waking any callback of the
        # custom element: it is the ``bz-init`` set further down on the
        # root that catches up, by calling ``rehydrate()`` after each
        # rescan.
        grid_html = (
            f'<div data-bz-cal-grid class="{slots.get("week_row", "")}"></div>'
        )

        # ``month`` mode: neither a weekday row nor a day grid.
        # Emitting the weekday row anyway would make it FLICKER — it
        # would be painted at the first render then removed by the
        # custom element's first ``_replaceBody``.
        ssr_html = HtmlNode(
            f'<div data-bz-cal-months class="{slots.get("month_grid", "")}">'
            f"</div>"
            if is_month_mode
            else weekdays_html + grid_html
        )

        # ── Root attributes on <bz-calendar> ──────────────────────
        # The WIDTH comes from the sizes table, not from the slot: it
        # depends on the step (7 cells + the two edges), and putting it
        # in the slot would stack it with the table on the same element
        # — the collision ``traps.md`` § "L'ordre dans `class=` ne tranche
        # pas un conflit Tailwind" describes, whose outcome Tailwind
        # decides by its sheet's order.
        root_attrs["class"] = self.compose_class("root")
        # The focusable elements are the day cells, redrawn by the custom
        # element: the root is what a label can name, once it is a group.
        if "aria-labelledby" in root_attrs:
            root_attrs.setdefault("role", "group")
            root_attrs.pop("aria-required", None)
        # The root's whole-grid fade + cursor ride ``aria-disabled`` (the
        # ``disabled`` attr does nothing on a custom element — ``:disabled``
        # only matches real form controls). ``emit_attrs`` already put a
        # reactive ``bz-attr:disabled`` on the root for the JS to observe ;
        # mirror it onto ``aria-disabled`` so the CSS feedback toggles too.
        if disabled_binding is not None:
            # A ternary, not the bare path : ``bz-attr`` on a boolean sets
            # ``aria-disabled=""`` (empty), but Tailwind's ``aria-disabled:``
            # variant matches ``[aria-disabled="true"]`` (the string). Same
            # idiom as the header's ``bz-attr:aria-expanded`` ternary.
            root_attrs["bz-attr:aria-disabled"] = (
                bool_attr(self.path_of(disabled_binding))
            )
        elif disabled:
            root_attrs["aria-disabled"] = "true"
        # The framework's "after EVERY rescan" hook, and it is
        # ``bz-effect``, NOT ``bz-init``: that one is one-shot per NODE
        # (``el._bzInitDone``, which survives a rebind), yet idiomorph
        # morphs in place — the node survives, so a ``bz-init`` would
        # never run again. A ``bz-effect`` is disposed then redone at
        # every ``bindEl``, so its body runs again on every swap. Same
        # choice and same reason as SignaturePad's ``_observe()``.
        #
        # What it catches up: a refresh of the zone containing the
        # calendar puts its children back to the server version — that
        # is to say the EMPTY grid, for good.
        # ``rehydrate()`` only repaints if the body was really wiped, so
        # an unrelated swap costs only a ``querySelector``.
        root_attrs["bz-effect"] = "$el.rehydrate && $el.rehydrate()"
        if self._shared_chrome_when:
            root_attrs["bz-effect"] += (
                f"; if ({self._shared_chrome_when}) $el.ensureChrome()"
            )
        root_attrs["mode"] = mode
        root_attrs["weekstart"] = str(weekstart)
        root_attrs["month"] = initial_displayed.isoformat()
        if initial_value_attr:
            root_attrs["value"] = initial_value_attr
        if min_iso:
            root_attrs["min"] = min_iso
        if max_iso:
            root_attrs["max"] = max_iso
        if disabled:
            root_attrs["disabled"] = True
        if disabled_iso_set:
            root_attrs["disabled-dates"] = json.dumps(
                sorted(disabled_iso_set)
            )
        if self._marks:
            root_attrs["marks"] = json.dumps(self._marks)
            # The accessible name's template leaves from here,
            # RESOLVED server-side: the grid is built in JavaScript, and
            # the framework's word table exists only in Python. Without
            # this hand-off, a marked cell would announce itself in
            # English whatever the app's language.
            root_attrs["data-bz-mark-label"] = template("calendar.marked")
        if self._weekday_names is not None:
            root_attrs["weekday-names"] = json.dumps(self._weekday_names)
        if self._month_names is not None:
            root_attrs["month-names"] = json.dumps(self._month_names)
        theme_json = json.dumps(theme_blob)
        # A picker's calendar SHARES its header with every other one of
        # the page: repeating the arrows and the month / year menus in
        # each picker would weigh the page down for menus nobody opens.
        # The page carries ONE ``<template>`` per distinct header (with
        # its theme), the calendar names it, and clones it the first time
        # its picker opens (``render/shared_parts.py``,
        # ``ensureChrome`` in ``calendar.js``). The weekday row stays:
        # the zone diff walks the children by position, and the cloned
        # header is marked as the runtime's. An inline ``ui.calendar`` is
        # visible from the start: it keeps its own.
        key = (
            share_part((header_el,), template_attrs={"data-bz-theme": theme_json})
            if self._shared_chrome_when else None
        )
        if key is not None:
            root_attrs[PART_ATTR] = key
        else:
            root_attrs["data-bz-theme"] = theme_json
        # bz-data for the Python-rendered header. ``year`` and
        # ``month`` (0-indexed) drive the dropdown trigger labels and
        # the prev/next handlers. ``bz-attr:month`` (reactive attribute
        # binding below) propagates user changes to the bz-calendar's
        # observed ``month`` attribute, which fires the custom
        # element's ``attributeChangedCallback`` and re-renders the
        # grid. ``bz-on:month-change`` syncs back from the custom
        # element to the scope for nav driven from the imperative API
        # (``.prev_month()`` / ``.next_month()``) or internal grid nav.
        #
        # No getters here — ``year`` / ``month`` are flat signals, so the
        # ``scope.absorb`` getter-freeze trap doesn't apply. absorb also
        # preserves those signals across a morph — so a SERVER change to a
        # bound ``month=state.field`` is ignored on refresh unless the keys
        # opt into ``_serverSync``. Gate on server-backed (a ClientBinding
        # lives in the store; a literal keeps its client nav through an
        # unrelated refresh).
        month_sync = server_sync_marker(
            "year", "month", enabled=self._value_server_backed("month"))
        root_attrs["bz-data"] = (
            f"{{year: {initial_displayed.year}, "
            f"month: {initial_displayed.month - 1}"
            + (f",{month_sync}" if month_sync else "") + "}"
        )
        root_attrs["bz-attr:month"] = (
            "year + '-' + String(month + 1).padStart(2, '0') + '-01'"
        )
        # Inline sync handler stays present alongside any user-supplied
        # ``bz-on:month-change`` (string) so the wrapper state never
        # drifts. A server-callable ``on_change``/``on_month_change``
        # rides ``hx-*`` (not ``bz-on:``), so it never collides here.
        existing_mc = root_attrs.get("bz-on:month-change", "")
        sync_expr = (
            "year = $event.detail.year; "
            "month = $event.detail.month - 1"
        )
        root_attrs["bz-on:month-change"] = (
            f"{sync_expr}; {existing_mc}" if existing_mc else sync_expr
        )
        # Year range for the header year-select. Auto-derived from
        # ``min`` / ``max`` if set, otherwise default ±10 years from
        # ``today``. The custom element widens the range live if the
        # displayed year sits outside (e.g. ``month=date(1850, …)``
        # without bounds) so the select always shows the live year.
        today_year = _dt.date.today().year
        if isinstance(min_raw, _dt.date):
            year_min = min_raw.year
        elif min_iso:
            year_min = int(min_iso.split("-")[0])
        else:
            year_min = today_year - 10
        if isinstance(max_raw, _dt.date):
            year_max = max_raw.year
        elif max_iso:
            year_max = int(max_iso.split("-")[0])
        else:
            year_max = today_year + 10
        root_attrs["data-bz-year-min"] = str(year_min)
        root_attrs["data-bz-year-max"] = str(year_max)
        # Hand the bound state path(s) to the custom element so it can
        # write back on internal mutations (user pick, prev/next nav).
        # Without these the Client playground / Client events stay
        # silent — the framework's ``bz-attr:<attr>`` only flows state →
        # attribute, this closes the round-trip.
        # ⚠️ Both paths are ASSIGNABLE: ``calendar.js::_writeBinding``
        # splits them on ``.`` then walks to the leaf to write there. A
        # ClientExpression is structurally invalid there (it is not a
        # dotted path) — hence ``value``/``month`` in ``TWO_WAY_PROPS``,
        # which rejects it at construction. ``path_of`` stays correct for
        # the plain binding.
        if value_binding is not None:
            root_attrs["data-bz-value-path"] = self.path_of(value_binding)
        if month_binding is not None:
            root_attrs["data-bz-month-path"] = self.path_of(month_binding)

        own_header = () if PART_ATTR in root_attrs else (header_el,)
        return Element(
            tag=self._tag,
            attrs=root_attrs,
            children=(*hidden_nodes, *own_header, ssr_html),
        )
