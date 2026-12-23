"""``BarChart`` — categorical bars, single or multi-series.

Supports ``vertical`` / ``horizontal`` orientation and ``grouped`` /
``stacked`` / ``stacked_100`` variants. Multi-series grouped draws
side-by-side bars per category.

Data shape :

- ``list[(label, value)]``      — single series shortcut.
- ``list[Series]``              — N series. **All series MUST share the
  same labels in the same order** ; mismatched labels raise
  ``ValueError`` at coerce time (no per-category gap padding).

Interactivity :

- Bars carry ``data-bz-display`` for the tooltip text and dispatch
  ``mouseenter`` / ``mouseleave`` to the chart's tooltip scope
  (``$bz.charts.tooltipScope()`` — runtime slab ``charts.js``).
- ``on_item_click=callable(label, value)``, plus ``series`` with several
  series, registers a per-bar handler via ``functools.partial`` so each
  rect carries its own signed token. Declared on ``EVENTS``; the handler
  lands on each bar, not on the root.

``BINDABLE_PROPS = ()`` — data flows through ``@refreshable``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    item_action_attrs,
    reactive_prop,
)
from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.container import HIDDEN_BELOW
from bretzel.components.base.theme_values import theme_context
from bretzel.components.charts._layers import (
    PLOT_MARGIN_RIGHT,
    apply_fixed_width,
    data_table,
    keyboard_attrs,
    plot_svg,
    reject_empty_text_component,
    render_axis_layer,
    render_empty_state,
    render_static_legend,
    render_toggle_legend,
    titled,
)
from bretzel.components.charts._svg import (
    PLOT_SPAN,
    _fmt,
    _pct,
    axis_margin,
    compute_ticks,
    format_value,
    linear_scale,
    text_width,
    tick_labels,
    whole,
    widen,
)
from bretzel.components.charts.bar_chart.theme import BAR_CHART_THEME
from bretzel.components.charts.reference import (
    coerce_references,
    reference_text,
    render_reference_labels,
    render_reference_lines,
    render_x_reference_lines,
    vertical_rule,
)
from bretzel.components.charts.series import (
    Series,
    bad_point,
    coloured_slot,
    finite,
    number_given,
    with_series,
)
from bretzel.core.tree import Element
from bretzel.core.tree import TextNode as TextNode
from bretzel.render import text
from bretzel.render.context import current_context

# Layout constants. The plot rectangle is what's left after carving out
# the margins; horizontally it is the ``<svg>`` itself, and every x in
# it is a percentage (``_svg.PLOT_SPAN``). The two left margins are
# FLOORS: ``axis_margin`` widens them to the widest label. The right one
# is ``_layers.PLOT_MARGIN_RIGHT``.
_MARGIN_LEFT_AXIS = 48     # room for Y-tick text (vertical orientation)
_MARGIN_LEFT_HORIZONTAL = 92  # room for category labels (horizontal orientation)
_MARGIN_LEFT_NO_AXIS = 8
_MARGIN_TOP = 16
_MARGIN_BOTTOM = 32        # room for X-axis labels

#: The width assumed where a PIXEL decision must be taken server-side
#: and the chart fills a container the server cannot measure — only
#: whether a ``stacked_100`` horizontal segment is wide enough for its
#: label. It is the chart's former intrinsic width.
_NOMINAL_WIDTH = 600


class BarChart(Component):
    """A bar chart comparing values across categories, for one series or several,
    side by side or stacked.

    Args:
        data: The bars: a list of ``(label, value)`` pairs, or a list of
            ``Series`` that share the same labels in the same order.
        color: The bars' color when there is one series, a theme color
            such as ``primary`` or ``success``. Each ``Series`` takes its
            own ``color=``, or the next color of the theme's palette.
        size: The chart's height and text size, from ``xs`` (140 px) to
            ``xl`` (440 px); ``md`` (280 px) by default.
        width: The width in px, never wider than the container. Without
            it, the chart fills its container.
        variant: How several series are drawn: ``grouped`` side by side
            (the default), ``stacked`` on top of each other, or
            ``stacked_100`` stacked to 100 %. One series ignores it.
        orientation: ``vertical`` (the default) draws columns;
            ``horizontal`` draws rows, easier to read with long or many
            category labels.
        show_values: Writes the value at the end of each non-zero bar;
            a stack shows its total, a ``stacked_100`` segment its
            percentage when it has room.
        show_axis: Draws the value axis, its line and tick labels; the
            category labels show either way.
        show_gridlines: Draws faint lines across the plot at each tick of
            the value axis.
        show_legend: Shows a legend of the series under the chart when
            there are several; with grouped bars, clicking an entry hides
            or shows its series.
        show_data: Adds a "Show the data" toggle under the chart that
            opens a table of its values. Without it, the table is there
            for screen readers only.
        y_format: How values are written on the axis, the bars and the
            tooltip: ``"abbreviated"`` (1.2k), ``"percent"`` (0.42 → 42%),
            ``"currency"``, or a function from the number to its text.
        y_unit: A unit written after each value, such as ``"ms"``;
            ignored with ``"percent"`` or a formatting function.
        y_min: The lowest value of the value axis, 0 or below, since bars
            grow from 0; a smaller value still extends the axis.
        y_max: The highest value the value axis reaches at least; a
            larger value still extends it.
        x_label: The title of the category axis; it also heads the first
            column of the data table.
        y_label: The title of the value axis; it also heads the value
            column of the data table when the series has no name.
        y_reference_lines: Dashed lines across the bars at given values,
            such as a target: a list of numbers, ``(value, label)``,
            ``(value, label, color)`` or ``Reference`` items.
        on_item_click: What runs when a bar is clicked: a Python function
            that receives its ``label`` and ``value`` (and ``series`` when
            there are several), a client action, or a list of them.
        empty_text: The title shown when there is no data. Without it,
            "No data" in the page's language.
        empty_icon: The icon shown when there is no data, an icon name or
            a component; ``None`` shows no icon.
        empty_description: A line under the empty title, saying why there
            is no data or what to do.
        empty: A function returning what to show instead of the empty
            message, such as an import button.
    """

    THEME: ClassVar[dict[str, Any]] = BAR_CHART_THEME
    THEME_KEY: ClassVar[str] = "bar_chart"
    #: The event is DECLARED, and it is not metadata.
    #:
    #: Undeclared, `on_item_click=` would accept only a callable: the
    #: "client expression string" shape, which every framework `on_*`
    #: accepts, would raise a `TypeError` surfaced bare from
    #: `functools.partial`, naming neither the component nor the prop.
    #:
    #: The routing stays MANUAL — the base layer sets a declared event's
    #: `hx-post` on the ROOT, yet here it is each BAR that carries its
    #: own, with its data. Hence `item_action_attrs`, the shared router
    #: of the four components in that case.
    EVENTS: ClassVar[tuple[str, ...]] = ("item_click",)
    IS_CONTAINER: ClassVar[bool] = False
    #: The chart's name for a screen reader (``aria-label``, empty state):
    #: a ``ui.histogram`` is bars, and says it is a histogram.
    KIND: ClassVar[str] = "chart.bar"
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    # Tooltip shows on every bar — the wrapper holds the tooltip scope
    # (``bz-data="$bz.charts.tooltipScope()"``). No EVENTS at the
    # component level ; per-bar clicks register through render().
    color: str = reactive_prop(default="primary", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    # ``None`` = fill the container; ``N`` = N pixels, capped at the
    # container. Cf. ``_layers.plot_svg``.
    width: int | None = reactive_prop(default=None, emit_attr=False)
    # ``grouped`` (default) = sub-bars side-by-side per category ;
    # ``stacked`` = segments along the value axis (column total reads as
    # a whole) ; ``stacked_100`` = each stack normalised to 100 % for
    # composition comparison. Single-series payloads ignore the variant.
    # ``steps=``: the value names a PLOTTING MODE, not a theme step —
    # there is therefore no table to read, and without it
    # ``variant="zzz"`` would render identically to ``"grouped"``, in
    # silence. The three members are
    # tested below (``variant in ("stacked", …)``); the set itself is
    # declared here, once.
    variant: str = reactive_prop(
        default="grouped", emit_attr=False,
        steps=("grouped", "stacked", "stacked_100"),
    )
    # ``vertical`` (default) = categories on X, values up ; ``horizontal``
    # = categories on Y (rows), values right — reads cleaner for long or
    # many (>10) category labels than rotated x-axis text.
    orientation: str = reactive_prop(
        default="vertical", emit_attr=False, steps=("vertical", "horizontal"),
    )
    # A label over each bar but the empty ones: a zero is not written.
    show_values: bool = reactive_prop(default=False, emit_attr=False)
    show_axis: bool = reactive_prop(default=True, emit_attr=False)
    show_gridlines: bool = reactive_prop(default=True, emit_attr=False)
    show_legend: bool = reactive_prop(default=True, emit_attr=False)
    # « Voir les données » under the chart: the table behind the
    # drawing, folded (``data_table``). Without it, the table is
    # still there for a screen reader, invisible.
    show_data: bool = reactive_prop(default=False, emit_attr=False)
    # ``None``: the table's « No data », in the page's language — a
    # literal default would freeze it in English.
    empty_text: str | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        data: Any = None,
        *,
        color: str | None = None,
        size: str | None = None,
        width: int | None = None,
        variant: str | None = None,
        orientation: str | None = None,
        show_values: bool | None = None,
        show_axis: bool | None = None,
        show_gridlines: bool | None = None,
        show_legend: bool | None = None,
        show_data: bool | None = None,
        y_format: Any = None,
        y_unit: str | None = None,
        y_min: float | None = None,
        y_max: float | None = None,
        x_label: str | None = None,
        y_label: str | None = None,
        y_reference_lines: Any = None,
        on_item_click: Any = None,
        empty_text: str | None = None,
        empty_icon: str | Component | None = "bar-chart-3",
        empty_description: str | Component | None = None,
        empty: Callable[[], Any] | None = None,
        **kwargs: Any,
    ) -> None:
        reject_empty_text_component(empty_text, owner="BarChart")
        self._empty_icon = empty_icon
        self._empty_description = empty_description
        self._empty = empty
        self._data = data or []
        self._y_format = y_format
        self._y_unit = y_unit
        # A bar grows from 0: an axis starting above it would cut every
        # bar at its foot.
        if y_min is not None and y_min > 0:
            raise ComponentUsageError(
                f"BarChart: y_min={y_min!r} — a bar grows from 0, the value "
                "axis cannot start above it. Leave y_min out, or give 0 or "
                "less.")
        self._y_min = number_given(type(self).__name__, "y_min", y_min)
        self._y_max = number_given(type(self).__name__, "y_max", y_max)
        self._x_label, self._y_label = x_label, y_label
        self._reference_lines = coerce_references(
            type(self).__name__, y_reference_lines)
        self._on_item_click = on_item_click
        # Two hooks for ``ui.histogram``, which is bars: what a bar's click
        # says (its bounds, not its label and count — ``item_action_attrs``'s
        # payload, for the server and the client alike), and a vertical
        # mark over the bars (the mean) — ``(position in categories, text)``.
        self._item_payload: Callable[[str, float], dict[str, Any]] | None = None
        self._mark: tuple[float, str] | None = None
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            color=color, size=size, width=width,
            variant=variant, orientation=orientation,
            show_values=show_values, show_axis=show_axis,
            show_gridlines=show_gridlines,
            show_legend=show_legend, show_data=show_data, empty_text=empty_text,
            **kwargs,
        )

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        theme, _slots, sizes, size_name, color = theme_context(self)
        palette = theme.get("palette", ("primary",))

        width = self._reactive_values.get("width")
        variant = self._reactive_values.get("variant") or "grouped"
        orientation = self._reactive_values.get("orientation") or "vertical"
        show_values = bool(self._reactive_values.get("show_values"))
        show_axis = bool(self._reactive_values.get("show_axis"))
        show_gridlines = bool(self._reactive_values.get("show_gridlines"))
        show_legend = bool(self._reactive_values.get("show_legend"))
        show_data = bool(self._reactive_values.get("show_data"))
        empty_text = self._reactive_values.get("empty_text") or text("chart.empty")

        size_spec = sizes.get(size_name) or sizes.get("md") or {
            "h": 280, "axis_font": 12, "pad": 0.20, "value": 11,
        }
        height = int(size_spec["h"])
        axis_font = int(size_spec["axis_font"])
        bar_pad = float(size_spec["pad"])
        value_font = int(size_spec["value"])

        series = _coerce_series(self._data, palette, default_color=color)
        labels = _extract_labels(series)

        # Single closure threads compose_class through every helper so
        # they stay pure functions of (slot, geometry) — no Component
        # coupling, no per-bar palette substitution duplication. The
        # optional override carries per-Series colours into the bar /
        # legend-dot slots without leaking the chart's default.
        def slot(name: str, override: str | None = None) -> str:
            # ``coloured_slot`` adds the colour's BRIDGE: the step's
            # class is the same for every series, it is the bridge that
            # says which is which.
            return coloured_slot(self, name, override, color)

        wrapper_attrs = self.emit_attrs()
        wrapper_attrs["class"] = slot("wrapper")
        apply_fixed_width(wrapper_attrs, width)
        wrapper_attrs.setdefault("bz-data", "$bz.charts.tooltipScope()")

        if not labels:
            return Element(
                tag=self._tag, attrs=wrapper_attrs,
                children=(render_empty_state(
                    height=height,
                    kind=text(self.KIND),
                    message=empty_text, icon=self._empty_icon,
                    description=self._empty_description,
                    escape=self._empty, size_key=size_name,
                ),),
            )

        # Single-series payloads ignore the variant — stacking one
        # series on itself is identical to a regular bar chart.
        multi = len(series) > 1
        stacked = variant in ("stacked", "stacked_100") and multi
        stacked_100 = variant == "stacked_100" and multi
        horizontal = orientation == "horizontal"
        # A clickable legend hides a series of GROUPED bars: its slot stays
        # empty in each group, the others keep place and height. Not a
        # stack — the segments above a hidden one would float, and the
        # stack's height would lie, like a pie missing a slice.
        hideable = show_legend and multi and not stacked
        if hideable:
            wrapper_attrs["bz-data"] = f"$bz.charts.barScope({{n_series: {len(series)}}})"

        # ``stacked_100`` normalises each category's stack so the
        # value scale is always 0-100, regardless of the underlying
        # numbers. Otherwise reuse the existing domain helpers.
        if stacked_100:
            if self._y_min is not None or self._y_max is not None:
                raise ComponentUsageError(
                    "BarChart: y_min / y_max on variant=\"stacked_100\" — its "
                    "axis is always 0–100 %. Leave them out, or stack the "
                    "values themselves (variant=\"stacked\").")
            raw_min, raw_max = 0.0, 100.0
        elif stacked:
            raw_min, raw_max = _stacked_value_domain(series)
            raw_min, raw_max = widen((raw_min, raw_max), _stack_sums(series),
                                     self._y_min, self._y_max)
        else:
            raw_min, raw_max = _value_domain(series)
            raw_min, raw_max = widen((raw_min, raw_max),
                                     (float(v) for s in series for _, v in s.data),
                                     self._y_min, self._y_max)
        if raw_min == raw_max:
            raw_max = raw_min + 1  # avoid zero-span flat axis
        # Snap to the nice tick bracket so the axis line covers the
        # data fully and lands on round numbers.
        # Counts (every value whole) get whole ticks: no « 0.5 » pupil.
        counts = not stacked_100 and whole(v for s in series for _, v in s.data)
        ticks = compute_ticks(raw_min, raw_max, target_count=5, whole=counts)
        vmin = ticks[0] if ticks else raw_min
        vmax = ticks[-1] if ticks else raw_max

        # The labels left of the plot are the category names in
        # horizontal mode, the value ticks otherwise; the margin holds
        # the widest of them, so a long ``y_unit`` is not cut off.
        if not show_axis:
            margin_left = _MARGIN_LEFT_NO_AXIS
        elif horizontal:
            margin_left = axis_margin(
                labels, axis_font, floor=_MARGIN_LEFT_HORIZONTAL,
            )
        else:
            margin_left = axis_margin(
                tick_labels(ticks, self._y_format, self._y_unit),
                axis_font, floor=_MARGIN_LEFT_AXIS,
            )
        # Percent space horizontally — cf. ``_svg.PLOT_SPAN``.
        plot_left = 0.0
        plot_right = PLOT_SPAN
        plot_top = _MARGIN_TOP
        plot_bottom = height - _MARGIN_BOTTOM
        # Only for the pixel decisions (``_fits_label``): the plot's
        # width as far as the server can know it.
        plot_px = (width or _NOMINAL_WIDTH) - margin_left - PLOT_MARGIN_RIGHT

        # The ``value_scale`` always maps the numeric domain (vmin →
        # vmax) to the value axis ; the axis itself is X in horizontal
        # mode and Y in vertical mode. ``baseline`` is where 0 lands
        # on that scale — bars grow away from it.
        if horizontal:
            value_scale = linear_scale(vmin, vmax, plot_left, plot_right)
        else:
            value_scale = linear_scale(vmin, vmax, plot_bottom, plot_top)
        baseline = value_scale(0)

        children: list[Element] = []

        if show_gridlines or show_axis:
            if horizontal:
                children.append(_render_axis_layer_horizontal(
                    slot, ticks, value_scale, plot_top, plot_bottom,
                    axis_font, show_axis, show_gridlines,
                    self._y_format, self._y_unit,
                ))
            else:
                children.append(_render_axis_layer(
                    slot, ticks, value_scale,
                    axis_font, show_axis, show_gridlines,
                    self._y_format, self._y_unit,
                ))

        # Reference LINES paint BEFORE the bars so the bars cover them;
        # their LABELS after (below). The line orientation mirrors the
        # chart's: horizontal ``<line>`` in vertical mode, vertical
        # ``<line>`` in horizontal mode.
        if self._reference_lines:
            if horizontal:
                children.append(render_x_reference_lines(
                    slot, self._reference_lines, value_scale,
                    plot_top, plot_bottom, group_class="bz-bar-refs"))
            else:
                children.append(render_reference_lines(
                    slot, self._reference_lines, value_scale,
                ))

        # Pick the bars renderer based on orientation × variant matrix.
        if horizontal:
            if stacked_100:
                children.append(_render_stacked_100_bars_horizontal(
                    slot, series, plot_px, plot_top, plot_bottom,
                    value_scale, bar_pad, value_font, show_values,
                    self._y_format, self._y_unit,
                    on_item_click=self._on_item_click, component_id=self.id,
                    modifier=self._trigger_modifier,
                ))
            elif stacked:
                children.append(_render_stacked_bars_horizontal(
                    slot, series, plot_left, plot_top, plot_bottom,
                    value_scale, bar_pad, value_font, show_values,
                    self._y_format, self._y_unit,
                    on_item_click=self._on_item_click, component_id=self.id,
                    modifier=self._trigger_modifier,
                ))
            else:
                children.append(_render_bars_horizontal(
                    slot, series, plot_left, plot_right,
                    plot_top, plot_bottom,
                    baseline, value_scale,
                    bar_pad, value_font, show_values,
                    self._y_format, self._y_unit,
                    on_item_click=self._on_item_click, component_id=self.id,
                    modifier=self._trigger_modifier, hideable=hideable,
                    item_payload=self._item_payload,
                ))
        else:
            if stacked_100:
                children.append(_render_stacked_100_bars_vertical(
                    slot, series, plot_left, plot_right, value_scale,
                    bar_pad, value_font, show_values,
                    self._y_format, self._y_unit,
                    on_item_click=self._on_item_click, component_id=self.id,
                    modifier=self._trigger_modifier,
                ))
            elif stacked:
                children.append(_render_stacked_bars_layer(
                    slot, series, plot_left, plot_right, baseline,
                    value_scale, bar_pad, value_font, show_values,
                    self._y_format, self._y_unit,
                    on_item_click=self._on_item_click, component_id=self.id,
                    modifier=self._trigger_modifier,
                ))
            else:
                children.append(_render_bars_layer(
                    slot, series, plot_left, plot_right,
                    plot_top, plot_bottom, baseline,
                    value_scale, bar_pad, value_font, show_values,
                    self._y_format, self._y_unit,
                    on_item_click=self._on_item_click, component_id=self.id,
                    modifier=self._trigger_modifier, hideable=hideable,
                    item_payload=self._item_payload,
                ))

        if self._mark and not horizontal:
            children.append(_render_mark(
                slot, *self._mark, len(labels), plot_left, plot_right,
                plot_top, plot_bottom, axis_font,
            ))

        # The reference LABELS, over the bars: painted under them, a
        # label behind a taller bar could not be read.
        if self._reference_lines:
            if horizontal:
                children.append(_render_reference_labels_horizontal(
                    slot, self._reference_lines, value_scale,
                    plot_top, axis_font, self._y_format, self._y_unit,
                ))
            else:
                children.append(render_reference_labels(
                    slot, self._reference_lines, value_scale, axis_font,
                    self._y_format, self._y_unit,
                ))

        # Category labels — at the bottom (X axis) in vertical mode,
        # on the left (Y axis) in horizontal mode.
        if horizontal:
            children.append(_render_y_category_labels(
                slot, labels, plot_top, plot_bottom, axis_font,
            ))
        else:
            children.append(_render_x_axis_labels(
                slot, labels, plot_left, plot_right, plot_bottom, axis_font,
                margin_left,
            ))
            # The container the label thinning queries (``thinned``).
            wrapper_attrs["class"] = f"{wrapper_attrs['class']} @container"

        svg = plot_svg(
            slot, children, height=height, margin_left=margin_left,
            aria_label=_aria_summary(series, labels, self.KIND),
        )

        # « y » is the value axis: below the plot when the bars lie down.
        wrapper_children = titled(
            slot, svg,
            top=self._x_label if horizontal else self._y_label,
            bottom=self._y_label if horizontal else self._x_label,
        )
        if show_legend and len(series) > 1:
            wrapper_children.append(
                render_toggle_legend(slot, series) if hideable
                else _render_legend(slot, series))

        wrapper_children.append(data_table(
            slot,
            [self._x_label or text("chart.category"),
             *(s.name or self._y_label or text("chart.value") for s in series)],
            [[label, *(format_value(float(s.data[i][1]), self._y_format, self._y_unit)
                       for s in series)] for i, label in enumerate(labels)],
            shown=show_data,
        ))
        keyboard_attrs(wrapper_attrs)
        return Element(
            tag=self._tag, attrs=wrapper_attrs,
            children=tuple(wrapper_children),
        )


# ───────────────────────────────────────────────────────────────────────
# Module-level helpers — pure ; each takes a ``slot`` callable that
# closes over the chart's ``compose_class`` so palette substitution
# stays palette-correct without leaking ``self`` into helper signatures.
# ───────────────────────────────────────────────────────────────────────


def _coerce_series(
    data: Any, palette: tuple, *, default_color: str,
) -> list[Series]:
    if not data:
        return []
    first = data[0]
    if isinstance(first, Series):
        out: list[Series] = []
        for i, s in enumerate(data):
            colour = s.color or palette[i % len(palette)]
            out.append(Series(name=s.name, data=[_bar(item) for item in s.data],
                              color=colour))
        # Multi-series must share labels in the same order (no per-category
        # padding). Mismatch raises rather than silently mapping bars under
        # another series' labels.
        if len(out) > 1:
            ref = [item[0] for item in out[0].data]
            for s in out[1:]:
                if [item[0] for item in s.data] != ref:
                    raise ComponentUsageError(
                        "BarChart multi-series payloads must share the "
                        "same labels in the same order — got "
                        f"{[item[0] for item in s.data]!r} vs {ref!r}."
                    )
        return out
    return [Series(name="", data=[_bar(item) for item in data], color=default_color)]


def _bar(item: Any) -> tuple[str, float]:
    """A ``(label, value)`` pair — or the error that says so."""
    try:
        if isinstance(item, (tuple, list)) and len(item) == 2:
            return (str(item[0]), finite(item[1]))
    except (TypeError, ValueError):
        pass
    raise bad_point("BarChart", item, "a (label, value) pair, value a number")


def _extract_labels(series: list[Series]) -> list[str]:
    if not series:
        return []
    return [str(label) for label, _ in series[0].data]


def _stacked_value_domain(series: list[Series]) -> tuple[float, float]:
    """Y-domain for the ``"stacked"`` variant — anchored at 0, spans the
    per-category SUM (not the per-bar max). Positive-only : negative
    segments clamp to 0 contribution so a mixed-sign stack doesn't fold in.
    """
    sums = _stack_sums(series)
    if not sums:
        return (0.0, 1.0)
    hi = max(sums) if sums else 1.0
    return (0.0, hi + hi * 0.05)


def _stack_sums(series: list[Series]) -> list[float]:
    """Each category's stack: the sum of its positive values."""
    sums = [0.0] * len(series[0].data) if series else []
    for s in series:
        for i, (_, v) in enumerate(s.data):
            if float(v) > 0:
                sums[i] += float(v)
    return sums


def _value_domain(series: list[Series]) -> tuple[float, float]:
    """Anchored at 0 — bars read from a baseline, not a floating min."""
    lo = 0.0
    hi = 0.0
    for s in series:
        for _, v in s.data:
            v = float(v)
            if v < lo:
                lo = v
            elif v > hi:
                hi = v
    span = hi - lo
    if hi > 0:
        hi += span * 0.05
    if lo < 0:
        lo -= span * 0.05
    return (lo, hi)


def _aria_summary(series: list[Series], labels: list[str], kind: str) -> str:
    what = text("chart.categories", n=len(labels))
    if len(series) <= 1:
        return text("chart.summary", kind=text(kind), what=what)
    names = ", ".join(s.name for s in series if s.name) or text(
        "chart.series_count", n=len(series))
    return text(
        "chart.summary_across", kind=text(kind), what=what, names=names)

def _render_axis_layer(
    slot, ticks: list[float], y_scale, axis_font: int,
    show_axis: bool, show_gridlines: bool, y_format,
    y_unit: str | None = None,
) -> Element:
    """BarChart's vertical axis — the shared layer, with this chart's
    structural group class. (The HORIZONTAL variant below is a genuinely
    different renderer, not a copy : bottom axis, vertical gridlines.)"""
    return render_axis_layer(
        slot, ticks, y_scale, axis_font,
        show_axis, show_gridlines, y_format, y_unit,
        group_class="bz-bar-axes",
    )


def _hit_rect(
    *, x: float, y: float, width: float, height: float, display: str,
    on_item_click, ctx, label: Any, value: float, component_id: str,
    modifier: str | None, item_payload=None, series_name: str | None = None,
) -> Element:
    """Transparent full-band overlay that widens the hover / click target
    to the bar's whole column (its *prolongement*) — a sliver-thin bar is
    still trivial to point at. Carries the tooltip payload + handlers ;
    the visible bar (sibling ``.bz-bar-fill``) is pointer-inert. The
    runtime reads ``.bz-bar-hit`` and anchors the tooltip on that sibling,
    so it still lands on the data point, not the top of the column.

    ``x`` and ``width`` are in percent of the plot (both orientations
    pass horizontal quantities there), ``y`` and ``height`` in pixels.
    """
    cls = "bz-bar-hit fill-transparent"
    if on_item_click:
        cls += " cursor-pointer"
    attrs: dict[str, Any] = {
        "class": cls,
        "x": _pct(x),
        "y": _fmt(y),
        "width": _pct(width),
        "height": _fmt(height),
        "data-bz-display": display,
        "bz-on:mouseenter": "show($event)",
        "bz-on:mouseleave": "hide()",
    }
    if on_item_click:
        # The three shapes of an `on_*`, through the shared router —
        # this site accepted only a callable.
        attrs.update(item_action_attrs(
            on_item_click,
            event="item_click",
            dom_event="click",
            modifier=modifier,
            payload=(item_payload(str(label), value) if item_payload
                     else {"label": str(label), "value": value,
                           **({"series": series_name} if series_name is not None else {})}),
            owner_id=component_id,
            ctx=ctx,
        ))
    return Element(tag="rect", attrs=attrs, children=())


def _column_attrs(s_idx: int, hideable: bool) -> dict[str, Any]:
    """A bar's column: the spotlight's group, and — the legend clickable —
    shown while its series is (``barScope``'s ``isVisible``)."""
    attrs: dict[str, Any] = {"class": "group/bar-col"}
    if hideable:
        attrs["bz-show"] = f"isVisible({s_idx})"
    return attrs


def _render_bars_layer(
    slot, series: list[Series],
    plot_left: float, plot_right: float,
    plot_top: float, plot_bottom: float, baseline_y: float, y_scale,
    bar_pad: float, value_font: int, show_values: bool, y_format,
    y_unit: str | None = None,
    *, on_item_click, component_id: str, modifier: str | None,
    hideable: bool = False, item_payload=None,
) -> Element:
    plot_w = plot_right - plot_left
    plot_h = plot_bottom - plot_top
    n_cats = len(series[0].data)
    band_w = plot_w / n_cats
    inner_w = band_w * (1.0 - bar_pad)
    bar_w = inner_w / len(series)
    ctx = current_context() if on_item_click else None
    value_label_cls = slot("value_label") if show_values else ""

    children: list[Element] = []
    # Hover polish — non-hovered bars dim to 80 %, hovered stays at
    # 100 %. The spotlight is driven by the per-column ``group/bar-col``
    # (not the bar's own ``:hover``) because the transparent hit overlay
    # on top intercepts the pointer — cf. ``_hit_rect``. The ``!``: the
    # two group variants weigh the same, and the class merge only settles
    # an app against the theme (same for the ``hover:!`` of the others).
    hover_states = (
        " group-hover/bars:opacity-80 group-hover/bar-col:!opacity-100"
    )

    for s_idx, s in enumerate(series):
        bar_cls = slot("bar", s.color or None) + " bz-bar-fill" + hover_states
        for cat_idx, (label, value) in enumerate(s.data):
            value = float(value)
            positive = value >= 0
            band_left = plot_left + cat_idx * band_w + (band_w - inner_w) / 2
            x = band_left + s_idx * bar_w
            top_y = y_scale(value) if positive else baseline_y
            bottom_y = baseline_y if positive else y_scale(value)
            h = max(0.0, bottom_y - top_y)
            display = format_value(value, y_format, y_unit)
            prefix = f"{s.name} — " if s.name else ""
            # Column = visible bar (pointer-inert) + optional value label
            # + full-height transparent hit overlay, grouped so the
            # spotlight + tooltip anchor stay column-local.
            col_children: list[Element] = [Element(tag="rect", attrs={
                "class": bar_cls,
                "x": _pct(x),
                "y": _fmt(top_y),
                "width": _pct(bar_w),
                "height": _fmt(h),
                "rx": "2",
            }, children=())]

            # No « 0 » over an empty bar: the missing bar says it, the
            # tooltip too — a spread with empty bars would read as a row
            # of zeros. The stacked layers skip them too.
            if show_values and value != 0:
                text_y = top_y - 4 if positive else bottom_y + value_font + 2
                col_children.append(Element(tag="text", attrs={
                    "class": value_label_cls,
                    "x": _pct(x + bar_w / 2),
                    "y": _fmt(text_y),
                    "font-size": str(value_font),
                    "text-anchor": "middle",
                }, children=(TextNode(display),)))

            col_children.append(_hit_rect(
                x=x, y=plot_top, width=bar_w, height=plot_h,
                display=f"{prefix}{label}: {display}",
                on_item_click=on_item_click, ctx=ctx, label=label, value=value,
                modifier=modifier,
                component_id=component_id, item_payload=item_payload,
                series_name=s.name if len(series) > 1 else None,
            ))
            children.append(Element(tag="g",
                                    attrs=_column_attrs(s_idx, hideable),
                                    children=tuple(col_children)))

    return Element(tag="g", attrs={"class": "bz-bars group/bars"},
                   children=tuple(children))


def _render_stacked_bars_layer(
    slot, series: list[Series],
    plot_left: float, plot_right: float, baseline_y: float, y_scale,
    bar_pad: float, value_font: int, show_values: bool, y_format,
    y_unit: str | None = None,
    *, on_item_click, component_id: str, modifier: str | None,
) -> Element:
    """Stacked variant : each category column is one full-width bar split
    into per-series segments, painted bottom-up in declaration order.
    Negative values are skipped per segment (positive-only). The optional
    ``show_values`` label sits atop the stack and shows the column total.
    """
    plot_w = plot_right - plot_left
    n_cats = len(series[0].data)
    band_w = plot_w / n_cats
    bar_w = band_w * (1.0 - bar_pad)
    ctx = current_context() if on_item_click else None
    hover_states = " group-hover/bars:opacity-80 hover:!opacity-100"
    value_label_cls = slot("value_label") if show_values else ""

    children: list[Element] = []
    # Reorganise the data category-major so each column renders its
    # segments in a single sweep — cleaner than nested s_idx / cat_idx
    # iteration and lets the column total fall out of the loop.
    for cat_idx in range(n_cats):
        band_left = plot_left + cat_idx * band_w + (band_w - bar_w) / 2
        accum = 0.0
        label = series[0].data[cat_idx][0]
        for _s_idx, s in enumerate(series):
            value = float(s.data[cat_idx][1])
            if value <= 0:
                continue
            seg_bottom_y = y_scale(accum)
            seg_top_y = y_scale(accum + value)
            seg_h = max(0.0, seg_bottom_y - seg_top_y)
            accum += value
            display = format_value(value, y_format, y_unit)
            prefix = f"{s.name} — " if s.name else ""
            bar_cls = slot("bar", s.color or None) + hover_states
            cls = (bar_cls + " cursor-pointer") if on_item_click else bar_cls
            attrs: dict[str, Any] = {
                "class": cls,
                "x": _pct(band_left),
                "y": _fmt(seg_top_y),
                "width": _pct(bar_w),
                "height": _fmt(seg_h),
                # No ``rx`` on stacked segments — rounded corners between
                # segments break the stack's visual continuity.
                "data-bz-display": f"{prefix}{label}: {display}",
                "bz-on:mouseenter": "show($event)",
                "bz-on:mouseleave": "hide()",
            }
            if on_item_click:
                attrs.update(item_action_attrs(
                    on_item_click,
                    event="item_click",
                    dom_event="click",
                    modifier=modifier,
                    payload=with_series({"label": str(label), "value": value}, s, series),
                    owner_id=component_id,
                    ctx=ctx,
                ))
            children.append(Element(tag="rect", attrs=attrs, children=()))

        # Column-total label atop the stack — per-segment values would
        # crowd (and are already in the hover tooltip).
        if show_values and accum > 0:
            children.append(Element(tag="text", attrs={
                "class": value_label_cls,
                "x": _pct(band_left + bar_w / 2),
                "y": _fmt(y_scale(accum) - 4),
                "font-size": str(value_font),
                "text-anchor": "middle",
            }, children=(TextNode(
                format_value(accum, y_format, y_unit),
            ),)))

    return Element(tag="g", attrs={"class": "bz-bars group/bars"},
                   children=tuple(children))


# ───────────────────────────────────────────────────────────────────────
# Horizontal-orientation renderers — the rotational mirror of the
# vertical helpers. Categories sit on the Y axis (rows), values flow
# rightward along the X axis. baseline_x = value_scale(0) is where
# zero lands on the value axis ; bars grow rightward for positive
# values, leftward for negatives.
# ───────────────────────────────────────────────────────────────────────


def _render_bars_horizontal(
    slot, series: list[Series],
    plot_left: float, plot_right: float,
    plot_top: float, plot_bottom: float,
    baseline_x: float, value_scale,
    bar_pad: float, value_font: int, show_values: bool, y_format,
    y_unit: str | None = None,
    *, on_item_click, component_id: str, modifier: str | None,
    hideable: bool = False, item_payload=None,
) -> Element:
    plot_h = plot_bottom - plot_top
    plot_w = plot_right - plot_left
    n_cats = len(series[0].data)
    band_h = plot_h / n_cats
    inner_h = band_h * (1.0 - bar_pad)
    bar_h = inner_h / len(series)
    ctx = current_context() if on_item_click else None
    value_label_cls = slot("value_label") if show_values else ""
    # Spotlight rides the per-row ``group/bar-col`` — the transparent
    # full-width hit overlay on top intercepts the pointer (cf.
    # ``_hit_rect``), so the bar's own ``:hover`` never fires.
    hover_states = (
        " group-hover/bars:opacity-80 group-hover/bar-col:!opacity-100"
    )

    children: list[Element] = []
    for s_idx, s in enumerate(series):
        bar_cls = slot("bar", s.color or None) + " bz-bar-fill" + hover_states
        for cat_idx, (label, value) in enumerate(s.data):
            value = float(value)
            positive = value >= 0
            band_top = plot_top + cat_idx * band_h + (band_h - inner_h) / 2
            y = band_top + s_idx * bar_h
            if positive:
                left_x = baseline_x
                right_x = value_scale(value)
            else:
                left_x = value_scale(value)
                right_x = baseline_x
            w = max(0.0, right_x - left_x)
            display = format_value(value, y_format, y_unit)
            prefix = f"{s.name} — " if s.name else ""
            col_children: list[Element] = [Element(tag="rect", attrs={
                "class": bar_cls,
                "x": _pct(left_x),
                "y": _fmt(y),
                "width": _pct(w),
                "height": _fmt(bar_h),
                "rx": "2",
            }, children=())]

            if show_values and value != 0:
                # Value label at the bar's tip — right of the bar for
                # positive values, left for negative. ``dominant-
                # baseline: middle`` keeps it on the row's center. The
                # 4-px gap is a ``dx``: the tip is a percentage.
                text_anchor = "start" if positive else "end"
                col_children.append(Element(tag="text", attrs={
                    "class": value_label_cls,
                    "x": _pct(right_x if positive else left_x),
                    "dx": "4" if positive else "-4",
                    "y": _fmt(y + bar_h / 2),
                    "font-size": str(value_font),
                    "text-anchor": text_anchor,
                    "dominant-baseline": "middle",
                }, children=(TextNode(display),)))

            # Full-width transparent overlay at the sub-bar's own row
            # slice (``bar_h`` tall) — hover / click the whole value-axis
            # extent, not just the drawn bar. Per-series slices don't
            # overlap, so grouped multi-series stays individually hittable.
            col_children.append(_hit_rect(
                x=plot_left, y=y, width=plot_w, height=bar_h,
                display=f"{prefix}{label}: {display}",
                on_item_click=on_item_click, ctx=ctx, label=label, value=value,
                modifier=modifier,
                component_id=component_id, item_payload=item_payload,
                series_name=s.name if len(series) > 1 else None,
            ))
            children.append(Element(tag="g",
                                    attrs=_column_attrs(s_idx, hideable),
                                    children=tuple(col_children)))

    return Element(tag="g", attrs={"class": "bz-bars group/bars"},
                   children=tuple(children))


def _render_stacked_bars_horizontal(
    slot, series: list[Series],
    plot_left: float, plot_top: float, plot_bottom: float,
    value_scale, bar_pad: float, value_font: int, show_values: bool,
    y_format, y_unit: str | None = None,
    *, on_item_click, component_id: str, modifier: str | None,
) -> Element:
    """Horizontal stacked : one row per category, segments grow rightward
    in declaration order. Positive-only (same contract as vertical)."""
    plot_h = plot_bottom - plot_top
    n_cats = len(series[0].data)
    band_h = plot_h / n_cats
    bar_h = band_h * (1.0 - bar_pad)
    ctx = current_context() if on_item_click else None
    hover_states = " group-hover/bars:opacity-80 hover:!opacity-100"
    value_label_cls = slot("value_label") if show_values else ""

    children: list[Element] = []
    for cat_idx in range(n_cats):
        band_top = plot_top + cat_idx * band_h + (band_h - bar_h) / 2
        accum = 0.0
        label = series[0].data[cat_idx][0]
        for _s_idx, s in enumerate(series):
            value = float(s.data[cat_idx][1])
            if value <= 0:
                continue
            seg_left_x = value_scale(accum)
            seg_right_x = value_scale(accum + value)
            seg_w = max(0.0, seg_right_x - seg_left_x)
            accum += value
            display = format_value(value, y_format, y_unit)
            prefix = f"{s.name} — " if s.name else ""
            bar_cls = slot("bar", s.color or None) + hover_states
            cls = (bar_cls + " cursor-pointer") if on_item_click else bar_cls
            attrs: dict[str, Any] = {
                "class": cls,
                "x": _pct(seg_left_x),
                "y": _fmt(band_top),
                "width": _pct(seg_w),
                "height": _fmt(bar_h),
                "data-bz-display": f"{prefix}{label}: {display}",
                "bz-on:mouseenter": "show($event)",
                "bz-on:mouseleave": "hide()",
            }
            if on_item_click:
                attrs.update(item_action_attrs(
                    on_item_click,
                    event="item_click",
                    dom_event="click",
                    modifier=modifier,
                    payload=with_series({"label": str(label), "value": value}, s, series),
                    owner_id=component_id,
                    ctx=ctx,
                ))
            children.append(Element(tag="rect", attrs=attrs, children=()))

        if show_values and accum > 0:
            children.append(Element(tag="text", attrs={
                "class": value_label_cls,
                "x": _pct(value_scale(accum)),
                "dx": "4",
                "y": _fmt(band_top + bar_h / 2),
                "font-size": str(value_font),
                "text-anchor": "start",
                "dominant-baseline": "middle",
            }, children=(TextNode(
                format_value(accum, y_format, y_unit),
            ),)))

    return Element(tag="g", attrs={"class": "bz-bars group/bars"},
                   children=tuple(children))


def _fits_label(extent: float, value_font: int) -> bool:
    """Does the segment have room for a ``NN%`` label?

    ``extent`` is the segment's dimension along the axis where the text
    fits least — its height when vertical, its width when horizontal.
    The threshold is the font size plus a margin: below it, the glyph
    overflows the fill and the neighbouring slices' labels collide. A
    small slice is therefore not labelled — its value stays in the hover
    tooltip.
    """
    return extent >= value_font + 4


def _render_stacked_100_bars_horizontal(
    slot, series: list[Series],
    plot_px: float, plot_top: float, plot_bottom: float,
    value_scale, bar_pad: float, value_font: int, show_values: bool,
    y_format, y_unit: str | None = None,
    *, on_item_click, component_id: str, modifier: str | None,
) -> Element:
    """100 %% normalised horizontal stack — each row sums to 100 %.

    The display strings include both the raw value and the percentage
    so the hover tooltip stays informative even though the segments
    are sized off the normalised ratio.

    ``show_values`` writes the **percentage** in the centre of each
    segment — not the raw value (it does not read in a normalised stack,
    and the tooltip already carries it), and not a total at the end of
    the bar (it is always 100). Segments that are too narrow are
    skipped.

    ``plot_px`` is the plot's width in pixels as far as the server knows
    it (``width=``, or the nominal width when the chart fills its
    container): a segment's width is a percentage, and whether its label
    fits is a question in pixels.
    """
    plot_h = plot_bottom - plot_top
    n_cats = len(series[0].data)
    band_h = plot_h / n_cats
    bar_h = band_h * (1.0 - bar_pad)
    ctx = current_context() if on_item_click else None
    hover_states = " group-hover/bars:opacity-80 hover:!opacity-100"

    cat_totals = [
        sum(float(s.data[i][1]) for s in series
            if float(s.data[i][1]) > 0)
        for i in range(n_cats)
    ]

    children: list[Element] = []
    for cat_idx in range(n_cats):
        band_top = plot_top + cat_idx * band_h + (band_h - bar_h) / 2
        total = cat_totals[cat_idx]
        if total <= 0:
            continue
        accum = 0.0
        label = series[0].data[cat_idx][0]
        for _s_idx, s in enumerate(series):
            value = float(s.data[cat_idx][1])
            if value <= 0:
                continue
            pct_value = (value / total) * 100.0
            seg_left_x = value_scale(accum)
            seg_right_x = value_scale(accum + pct_value)
            seg_w = max(0.0, seg_right_x - seg_left_x)
            accum += pct_value
            display = (
                f"{round(pct_value)}% "
                f"({format_value(value, y_format, y_unit)})"
            )
            prefix = f"{s.name} — " if s.name else ""
            bar_cls = slot("bar", s.color or None) + hover_states
            cls = (bar_cls + " cursor-pointer") if on_item_click else bar_cls
            attrs: dict[str, Any] = {
                "class": cls,
                "x": _pct(seg_left_x),
                "y": _fmt(band_top),
                "width": _pct(seg_w),
                "height": _fmt(bar_h),
                "data-bz-display": f"{prefix}{label}: {display}",
                "bz-on:mouseenter": "show($event)",
                "bz-on:mouseleave": "hide()",
            }
            if on_item_click:
                attrs.update(item_action_attrs(
                    on_item_click,
                    event="item_click",
                    dom_event="click",
                    modifier=modifier,
                    payload=with_series({"label": str(label), "value": value}, s, series),
                    owner_id=component_id,
                    ctx=ctx,
                ))
            children.append(Element(tag="rect", attrs=attrs, children=()))
            if show_values and _fits_label(
                seg_w / PLOT_SPAN * plot_px, value_font,
            ):
                children.append(Element(tag="text", attrs={
                    "class": slot("segment_label", s.color or None),
                    "x": _pct(seg_left_x + seg_w / 2),
                    "y": _fmt(band_top + bar_h / 2),
                    "font-size": str(value_font),
                    "text-anchor": "middle",
                    "dominant-baseline": "central",
                }, children=(TextNode(text("number.percent", value=round(pct_value))),)))

    return Element(tag="g", attrs={"class": "bz-bars group/bars"},
                   children=tuple(children))


def _render_stacked_100_bars_vertical(
    slot, series: list[Series],
    plot_left: float, plot_right: float, value_scale,
    bar_pad: float, value_font: int, show_values: bool,
    y_format, y_unit: str | None = None,
    *, on_item_click, component_id: str, modifier: str | None,
) -> Element:
    """100 %% normalised vertical stack — each column sums to 100 %.

    ``show_values``: like its horizontal counterpart — the percentage in
    the centre of each segment, slices that are too short skipped.
    """
    plot_w = plot_right - plot_left
    n_cats = len(series[0].data)
    band_w = plot_w / n_cats
    bar_w = band_w * (1.0 - bar_pad)
    ctx = current_context() if on_item_click else None
    hover_states = " group-hover/bars:opacity-80 hover:!opacity-100"

    cat_totals = [
        sum(float(s.data[i][1]) for s in series
            if float(s.data[i][1]) > 0)
        for i in range(n_cats)
    ]

    children: list[Element] = []
    for cat_idx in range(n_cats):
        band_left = plot_left + cat_idx * band_w + (band_w - bar_w) / 2
        total = cat_totals[cat_idx]
        if total <= 0:
            continue
        accum = 0.0
        label = series[0].data[cat_idx][0]
        for _s_idx, s in enumerate(series):
            value = float(s.data[cat_idx][1])
            if value <= 0:
                continue
            pct_value = (value / total) * 100.0
            seg_bottom_y = value_scale(accum)
            seg_top_y = value_scale(accum + pct_value)
            seg_h = max(0.0, seg_bottom_y - seg_top_y)
            accum += pct_value
            display = (
                f"{round(pct_value)}% "
                f"({format_value(value, y_format, y_unit)})"
            )
            prefix = f"{s.name} — " if s.name else ""
            bar_cls = slot("bar", s.color or None) + hover_states
            cls = (bar_cls + " cursor-pointer") if on_item_click else bar_cls
            attrs: dict[str, Any] = {
                "class": cls,
                "x": _pct(band_left),
                "y": _fmt(seg_top_y),
                "width": _pct(bar_w),
                "height": _fmt(seg_h),
                "data-bz-display": f"{prefix}{label}: {display}",
                "bz-on:mouseenter": "show($event)",
                "bz-on:mouseleave": "hide()",
            }
            if on_item_click:
                attrs.update(item_action_attrs(
                    on_item_click,
                    event="item_click",
                    dom_event="click",
                    modifier=modifier,
                    payload=with_series({"label": str(label), "value": value}, s, series),
                    owner_id=component_id,
                    ctx=ctx,
                ))
            children.append(Element(tag="rect", attrs=attrs, children=()))
            if show_values and _fits_label(seg_h, value_font):
                children.append(Element(tag="text", attrs={
                    "class": slot("segment_label", s.color or None),
                    "x": _pct(band_left + bar_w / 2),
                    "y": _fmt(seg_top_y + seg_h / 2),
                    "font-size": str(value_font),
                    "text-anchor": "middle",
                    "dominant-baseline": "central",
                }, children=(TextNode(text("number.percent", value=round(pct_value))),)))

    return Element(tag="g", attrs={"class": "bz-bars group/bars"},
                   children=tuple(children))


# ───────────────────────────────────────────────────────────────────────
# Horizontal axes + category labels
# ───────────────────────────────────────────────────────────────────────


def _render_axis_layer_horizontal(
    slot, ticks: list[float], value_scale, plot_top: float,
    plot_bottom: float, axis_font: int,
    show_axis: bool, show_gridlines: bool, y_format,
    y_unit: str | None = None,
) -> Element:
    """Horizontal-orientation axes — value axis at the bottom (X),
    gridlines run vertical."""
    gridline_cls = slot("gridline")
    axis_cls = slot("axis")
    label_cls = slot("axis_label")
    children: list[Element] = []
    if show_axis:
        # Bottom value-axis line spans from leftmost to rightmost tick.
        children.append(Element(tag="line", attrs={
            "class": axis_cls,
            "x1": _pct(value_scale(ticks[0])),
            "x2": _pct(value_scale(ticks[-1])),
            "y1": _fmt(plot_bottom),
            "y2": _fmt(plot_bottom),
        }, children=()))
    for tick, label in zip(ticks, tick_labels(ticks, y_format, y_unit), strict=True):
        tx = value_scale(tick)
        if show_gridlines:
            children.append(Element(tag="line", attrs={
                "class": gridline_cls,
                "x1": _pct(tx), "x2": _pct(tx),
                "y1": _fmt(plot_top), "y2": _fmt(plot_bottom),
            }, children=()))
        if show_axis:
            children.append(Element(tag="text", attrs={
                "class": label_cls,
                "x": _pct(tx),
                "y": _fmt(plot_bottom + axis_font + 8),
                "font-size": str(axis_font),
                "text-anchor": "middle",
            }, children=(TextNode(label),)))
    return Element(tag="g", attrs={"class": "bz-bar-axes"},
                   children=tuple(children))


def _render_y_category_labels(
    slot, labels: list[str], plot_top: float,
    plot_bottom: float, axis_font: int,
) -> Element:
    """Category labels stacked on the Y axis — one per row, right-
    aligned 6 px left of the plot's edge so they read into the rows they
    label (in the margin ``axis_margin`` sized for the widest).
    """
    plot_h = plot_bottom - plot_top
    band_h = plot_h / len(labels)
    label_cls = slot("axis_label")
    children: list[Element] = []
    for i, label in enumerate(labels):
        children.append(Element(tag="text", attrs={
            "class": label_cls,
            "x": "-6",
            "y": _fmt(plot_top + (i + 0.5) * band_h),
            "font-size": str(axis_font),
            "text-anchor": "end",
            "dominant-baseline": "middle",
        }, children=(TextNode(str(label)),)))
    return Element(tag="g", attrs={"class": "bz-bar-y-labels"},
                   children=tuple(children))


def _render_mark(
    slot, position: float, label: str, n_categories: int,
    plot_left: float, plot_right: float, plot_top: float, plot_bottom: float,
    axis_font: int,
) -> Element:
    """A vertical mark over the bars at ``position``, counted in
    categories (``2.5``: the middle of the third bar) — a histogram's
    mean. The reference lines' look, in the chart's colour."""
    x = _pct(plot_left + position * (plot_right - plot_left) / max(n_categories, 1))
    return Element(tag="g", attrs={"class": "bz-bar-mark"}, children=(
        vertical_rule(slot("reference_line", "primary"), x, plot_top, plot_bottom),
        Element(tag="text", attrs={
            "class": slot("reference_label", "primary"),
            "x": x, "dx": "4", "y": _fmt(plot_top + axis_font),
            "text-anchor": "start", "font-size": str(axis_font),
        }, children=(TextNode(label),)),
    ))


def _render_reference_labels_horizontal(
    slot, refs, value_scale, plot_top: float, axis_font: int,
    y_format, y_unit: str | None,
) -> Element:
    """The labels of the vertical reference lines: at the top of the
    plot, starting 4 px right of their line, over the bars."""
    children: list[Element] = []
    for r in refs:
        children.append(Element(tag="text", attrs={
            "class": slot("reference_label", r.color or "muted"),
            "x": _pct(value_scale(float(r.value))),
            "dx": "4",
            "y": _fmt(plot_top + axis_font),
            "text-anchor": "start",
            "font-size": str(axis_font),
        }, children=(TextNode(reference_text(r, y_format, y_unit)),)))
    return Element(
        tag="g", attrs={"class": "bz-bar-ref-labels"},
        children=tuple(children),
    )


#: The room between two category labels, in px.
_LABEL_GAP = 8


def thinned(labels: list[str], axis_font: int, margin_left: int) -> list[str]:
    """The class that hides each category label where it would overlap.

    The server does not know the chart's width — the plot is a percentage
    of its container. The labels thin out by halves as the container
    narrows: every other one, then one in four… The first stays, and
    each kept label has the room of ``stride`` bands. Label ``i`` is kept
    while the stride divides it, so it hides below the width at which the
    stride passes its largest power of two (``i & -i``) — rounded UP to a
    written threshold, a little early rather than overlapping.
    """
    band = max(text_width(label, axis_font) for label in labels) + _LABEL_GAP
    edges = margin_left + PLOT_MARGIN_RIGHT
    return ["", *(_hidden_below(len(labels) * band / (i & -i) + edges)
                  for i in range(1, len(labels)))]


def _hidden_below(needed: float) -> str:
    """The class hiding a label below the container width ``needed``."""
    if needed <= next(iter(HIDDEN_BELOW)):
        return ""
    return next((cls for width, cls in HIDDEN_BELOW.items() if width >= needed), "hidden")


def _render_x_axis_labels(
    slot, labels: list[str], plot_left: float, plot_right: float,
    plot_bottom: float, axis_font: int, margin_left: int,
) -> Element:
    plot_w = plot_right - plot_left
    band_w = plot_w / len(labels)
    label_cls = slot("axis_label")
    hiding = thinned(labels, axis_font, margin_left)
    children: list[Element] = []
    for i, label in enumerate(labels):
        children.append(Element(tag="text", attrs={
            "class": f"{label_cls} {hiding[i]}".strip(),
            "x": _pct(plot_left + (i + 0.5) * band_w),
            "y": _fmt(plot_bottom + axis_font + 8),
            "font-size": str(axis_font),
            "text-anchor": "middle",
        }, children=(TextNode(str(label)),)))
    return Element(tag="g", attrs={"class": "bz-bar-x-labels"},
                   children=tuple(children))


def _render_legend(slot, series: list[Series]) -> Element:
    return render_static_legend(
        slot, [(s.color or None, s.name or text("chart.series")) for s in series],
    )
