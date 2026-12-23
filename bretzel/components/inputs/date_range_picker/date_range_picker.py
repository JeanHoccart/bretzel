"""``DateRangePicker`` — start + end date input with shared calendar popover.

Same UX shape as :class:`DatePicker` — both inputs sit inside one
focus-within frame with the shared calendar icon button. Each input
is editable ; free-form typed dates normalise to ISO on blur (cf.
:func:`normalise_to_iso_js`).

The two endpoints are always local scope vars ``vstart`` / ``vend``
(a range value is a 2-element list, so — unlike :class:`DatePicker` —
there is no single store scalar the two inputs can both address) ::

    bz-data="{open: false, vstart: 'YYYY-MM-DD', vend: 'YYYY-MM-DD'}"

- Both editable ``<input>``s carry ``bz-model="vstart"`` /
  ``bz-model="vend"`` (two-way) + a ``bz-on:blur`` free-form → ISO
  normaliser.
- The hidden form-data input carries
  ``bz-attr:value="JSON.stringify([vstart, vend])"``.
- The inner ``<bz-calendar mode="range">`` mirrors the pair onto its
  observed ``value`` ATTRIBUTE through a wrapper ``bz-effect`` +
  ``setAttribute`` (``bz-attr:value`` on a custom element writes the
  property, not the attribute — cf. traps.md) and writes the pair back
  on ``change`` (``[start, end]`` once the user closes the range — the
  popover auto-closes when ``close_on_pick=True``).
- **Bound** (``value=client_state.range_v``) : ``vstart`` / ``vend``
  seed from the store list at SSR ; a wrapper ``bz-effect`` pushes
  ``[vstart, vend]`` back into ``$bz.state.X.y`` on every endpoint
  change.

Form integration : ``AUTONAME_FROM = "value"`` derives the HTML
``name`` from the bound field.
"""

from __future__ import annotations

import dataclasses as _dc
import datetime as _dt
import json
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.base.arguments import reject_attribute_component
from bretzel.components.base.commands import ValueCommands
from bretzel.components.base.field_wiring import keep_own_name
from bretzel.components.base.focus import FocusCommands
from bretzel.components.base.overlay_wiring import (
    anchored_dismiss_init,
    anchored_panel,
    imperative_listeners,
    install_open_close_toggle,
)
from bretzel.components.base.scope_wiring import server_sync_marker
from bretzel.components.base.theme_values import theme_context
from bretzel.components.inputs._picker_field import (
    calendar_value_mirror,
    clear_button,
    detach_wrapper_carriers,
    hidden_carrier,
    panel_calendar,
    relocate_field_events,
    trigger_button,
    typed_field_attrs,
    typed_hint,
)
from bretzel.components.inputs._wiring import date_to_iso
from bretzel.components.inputs.date_picker.date_picker import (
    normalise_to_iso_js,
    shown_date_js,
)
from bretzel.components.inputs.date_range_picker.theme import (
    DATE_RANGE_PICKER_THEME,
)
from bretzel.core.tree import Element
from bretzel.render import text
from bretzel.state.scopes.client import ClientAction


def _date_to_iso(value: Any) -> str:
    """``DateRangePicker``'s date coercion — the shared one, bound to
    this component's name for the error message."""
    return date_to_iso(value, owner="DateRangePicker")

def _pair_to_iso(value: Any) -> list[str]:
    """``.set()``'s argument: a ``(start, end)`` pair, each end as ``value=``."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        from bretzel.components.base.attrs import ComponentUsageError

        raise ComponentUsageError(
            f"DateRangePicker.set() takes a (start, end) pair, got {value!r}"
        )
    return [_date_to_iso(value[0]), _date_to_iso(value[1])]



class DateRangePicker(ValueCommands, FocusCommands, Component):
    """Two date fields, a start and an end, picked together from one calendar that opens below.

    Args:
        value: The picked range, a ``(start, end)`` pair of dates or ISO
            strings; bind it to a state field to read it back.
        placeholder_start: The hint shown in the empty start field. Without
            it, the pattern to type in the page's order, such as
            ``DD/MM/YYYY``.
        placeholder_end: The hint shown in the empty end field. Without it,
            the same pattern as the start field.
        separator: What stands between the two fields, a text or a component;
            ``"→"`` by default, ``""`` for nothing.
        min: The earliest date the calendar lets one pick, a ``date`` or an
            ISO string; the days before it are greyed out.
        max: The latest date the calendar lets one pick, a ``date`` or an ISO
            string; the days after it are greyed out.
        disabled_dates: Days the calendar does not let one pick, as a list of
            dates.
        week_start: The first day of the calendar's weeks: ``0`` for Sunday,
            ``1`` for Monday (the default), up to ``6`` for Saturday.
        marks: Days marked with a small dot in the calendar: a list of dates,
            or a dict of date to count, the count being read out by screen
            readers.
        weekday_names: Seven short day names for the calendar, Sunday first,
            in place of the ones the browser writes in the page's language.
        month_names: Twelve month names for the calendar, January first, in
            place of the ones the browser writes in the page's language.
        required: Marks the fields as ones that must be filled; screen readers
            announce it, and checking it is left to your server code.
        clearable: Shows a button that empties both dates while one is set; on
            by default.
        close_on_pick: Closes the calendar once the end of the range is
            picked; on by default.
        name: The field name the range is sent under in a form. Without it,
            the name of the state field bound to ``value``.
    """

    THEME: ClassVar[dict[str, Any]] = DATE_RANGE_PICKER_THEME
    THEME_KEY: ClassVar[str] = "date_range_picker"
    #: Retired names, refused with the new one (``attrs.split_kwargs``).
    RENAMED_PROPS: ClassVar[dict[str, str]] = {
        "close_on_close": "write ``close_on_pick=``, as on the other pickers "
                          "— picking a range is picking its end.",
        "weekstart": "write ``week_start=``.",
    }
    IS_CONTAINER: ClassVar[bool] = False
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = (
        "value", "min", "max", "disabled",
    )
    #: A picker is BOTH natures at once: an anchored panel (like
    #: `dialog`) and a field carrying a value (like `input`). Its surface
    #: is therefore the union of the two vocabularies already fixed by
    #: its neighbours — nothing invented here.
    EMPTY_VALUE: ClassVar[list[str]] = ["", ""]
    _command_value = staticmethod(_pair_to_iso)
    IMPERATIVE: ClassVar[tuple[str, ...]] = (
        "open", "close", "toggle", "set", "clear", "focus", "blur",
    )
    # Where ``autofocus=`` / ``.focus()`` land: the start field. NOT
    # ``"input"``: the first ``<input>`` is the HIDDEN carrier, where
    # ``.focus()`` does nothing.
    FOCUS_TARGET: ClassVar[tuple[str, ...] | None] = ("input:not([type=hidden])",)
    EVENTS: ClassVar[tuple[str, ...]] = ("change", "focus", "blur")

    name: str | None = reactive_prop(default=None, emit_attr=False)
    value: Any = reactive_prop(default=None, writes=True, scope_keys=("vstart", "vend"), names_field=True)
    min: Any = reactive_prop(default=None, emit_attr=False)
    max: Any = reactive_prop(default=None, emit_attr=False)
    # ``emit_attr=False``: the root is a wrapper ``<div>``, where
    # ``disabled`` does NOTHING. The binding is forwarded by hand in
    # ``render()`` onto the four real carriers (start field, end field,
    # ×, trigger) — cf. the ``test_binding_lands_on_carrier`` gate.
    disabled: bool = reactive_prop(default=False, emit_attr=False)
    required: bool = reactive_prop(default=False, emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)

    def __init__(
        self,
        *,
        value: Any = None,
        placeholder_start: str | None = None,
        placeholder_end: str | None = None,
        separator: str | Component = "→",
        min: Any = None,
        max: Any = None,
        disabled_dates: list[_dt.date] | None = None,
        week_start: int = 1,
        marks: Any = None,
        weekday_names: list[str] | None = None,
        month_names: list[str] | None = None,
        color: str | None = None,
        size: str | None = None,
        disabled: bool | None = None,
        required: bool | None = None,
        clearable: bool = True,
        close_on_pick: bool = True,
        name: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_focus: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_blur: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        reject_attribute_component(placeholder_start, owner="DateRangePicker",
                                   prop="placeholder_start", attribute="placeholder")
        reject_attribute_component(placeholder_end, owner="DateRangePicker",
                                   prop="placeholder_end", attribute="placeholder")
        self._placeholder_start = placeholder_start
        self._placeholder_end = placeholder_end
        self._separator = separator
        # ``None`` = "let the browser name them", from ``<html lang>``.
        # Freezing English here forced every app to pass the 19 strings
        # again at every mount. Cf. ``ui.calendar``.
        self._weekday_names = list(weekday_names) if weekday_names else None
        self._month_names = list(month_names) if month_names else None
        self._disabled_dates = list(disabled_dates or [])
        # Passed on as is: the day grid is the SAME as
        # ``ui.calendar``'s, so a mark has a cell to land in.
        # ``ui.month_picker`` does not have it: its grid is made of
        # MONTHS, not days.
        self._marks = marks
        self._weekstart = week_start
        self._clearable = clearable
        self._close_on_pick = close_on_pick

        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            name=name, value=value,
            min=min, max=max,
            color=color, size=size,
            disabled=disabled, required=required,
            on_change=on_change,
            on_focus=on_focus,
            on_blur=on_blur,
            **kwargs,
        )
        # AFTER `super().__init__`: the installer reads
        # `_binding_metadata`, which is only populated at that point.
        install_open_close_toggle(self)

    def render(self) -> Element:
        _theme, slots, _sizes, size_key, color = theme_context(self)

        disabled = bool(self._reactive_values.get("disabled"))
        required = bool(self._reactive_values.get("required"))

        # ── Initial start / end ISO ───────────────────────────────
        raw_value = self._reactive_values.get("value")
        initial_start = ""
        initial_end = ""
        if isinstance(raw_value, (list, tuple)) and len(raw_value) == 2:
            initial_start = _date_to_iso(raw_value[0])
            initial_end = _date_to_iso(raw_value[1])

        value_binding = self._binding_metadata.get("value")
        min_binding = self._binding_metadata.get("min")
        max_binding = self._binding_metadata.get("max")
        disabled_binding = self._binding_metadata.get("disabled")

        # A range field round-trips as a 2-element LIST (store/wire shape),
        # and ``list`` is stamped ``_BoundList`` — so ``_derive_field_name``
        # autonames a server-bound range like every other input.
        name = self._reactive_values.get("name") or self._derive_field_name() or "value"

        # ── Wrapper + scope (bz-data) ─────────────────────────────
        root_attrs = self.emit_attrs()
        # ``focus``/``blur`` are declared EVENTS but root is a
        # non-focusable wrapper ``<div>`` — native focus/blur don't
        # bubble, so a handler left on root_attrs can structurally
        # never fire (unlike ``change``, which DOES bubble natively
        # from the field inputs below). Relocate both handler flavours
        # onto BOTH the start and end fields (unlike Slider's handles,
        # start/end are semantically distinct fields a user can
        # independently focus — dropping either would silently miss
        # events), combined below with each field's own internal
        # blur-normalise wiring instead of colliding with it. Same bug
        # class as number_input/slider/combobox/date_picker.
        hidden_extra: dict[str, Any] = {}
        relocated_to_fields: dict[str, Any] = {}
        relocate_field_events(
            root_attrs,
            value_carrier=hidden_extra,
            focusable=relocated_to_fields,
        )
        name = detach_wrapper_carriers(self, root_attrs)
        root_attrs["class"] = slots.get("root", "")

        # bz-data : ``open`` flag + the two endpoint vars. In bound mode
        # the vars SEED from the store list ; in literal mode from the
        # SSR ISO pair. (A range value is a 2-element list, so unlike
        # DatePicker the two inputs can't both address one store scalar
        # — the local vars are the working copy in both modes.)
        if value_binding is not None:
            store = self.path_of(value_binding)
            init_vstart = f"({store} || [])[0] || ''"
            init_vend = f"({store} || [])[1] || ''"
        else:
            store = None
            init_vstart = json.dumps(initial_start)
            init_vend = json.dumps(initial_end)
        # ``vstart``/``vend`` are scope signals absorb preserves across a
        # morph — opt them into ``_serverSync`` so a server-backed ``value``
        # re-adopts on refresh (gate leaves ClientBinding/literal untouched).
        # ⚠️ Here the divergence was LIVE, not latent: a range's value is
        # a LIST of 2 elements, so the documented pattern
        # ``value=[state.start, state.end]`` (two stamped dates in a
        # literal list) has no ``field_name`` on the list itself. The
        # inline version answered False → no ``_serverSync`` at all, and
        # a server change of the range was lost at the morph.
        # ``_value_server_backed`` handles that case (the "case 3"
        # branch).
        sync = server_sync_marker(
            "vstart", "vend", enabled=self._value_server_backed("value"))
        root_attrs["bz-data"] = (
            f"{{open: false, vstart: {init_vstart}, vend: {init_vend}"
            + (f",{sync}" if sync else "") + "}"
        )
        # ── The receivers of the imperative API ──────────────────
        #
        # In BOUND mode, `.open()` / `.set()` write straight into the
        # store and these listeners never fire; we set them anyway so the
        # contract is the same in both modes — the choice already made by
        # Sidebar, Dialog and Select.
        for _ev, _handler in imperative_listeners("open").items():
            root_attrs.setdefault(_ev, _handler)
        # The value is a pair, so `bz-set` writes both ends. ``[].concat``
        # reads a lone date as a start with no end, where indexing the
        # string would keep its first two characters.
        root_attrs.setdefault(
            "bz-on:bz-set",
            "vstart = [].concat($event.detail.value || [])[0] || ''; "
            "vend = [].concat($event.detail.value || [])[1] || ''",
        )
        # Single ``bz-effect`` (one per element) doing two jobs :
        # 1. (bound only) push ``[vstart, vend]`` back into the store on
        #    every endpoint change — a reactive effect re-reads the vars
        #    each tick and writes through an equality guard.
        # 2. Mirror the (vstart, vend) pair onto the inner
        #    ``<bz-calendar>``'s observed ``value`` ATTRIBUTE, shared
        #    with DatePicker via ``calendar_value_mirror``.
        #
        # ⚠️ BOTH ways, and which way is decided by what MOVED. An effect
        # that only pushed would write the fields into the store whenever
        # they differ, so a value written from OUTSIDE (another control on
        # the same ClientState) would be put back at once and the range
        # would never show it. The node keeps the last pair
        # both sides agreed on (``$el._bzSynced``, a node property and not
        # a signal: the effect writes it, a signal would re-run it): the
        # store differs from it → the store moved, pull; otherwise the
        # fields moved, push.
        push_store = ""
        if store is not None:
            push_store = (
                f"const _cur = {store} || ['', '']; "
                f"const _s = JSON.stringify([_cur[0] || '', _cur[1] || '']); "
                f"if (_s !== JSON.stringify([vstart, vend])) {{ "
                f"if (_s !== $el._bzSynced) {{ vstart = _cur[0] || ''; vend = _cur[1] || ''; }} "
                f"else {{ {store} = [vstart, vend]; }} }} "
                f"$el._bzSynced = JSON.stringify([vstart, vend]); "
            )
        root_attrs["bz-effect"] = (
            "(() => { "
            + push_store
            + calendar_value_mirror("[vstart, vend]", is_range=True)
            + "})()"
        )
        # Escape + click-outside dismiss (the shared helper registers
        # both on ``$el`` — ``bz-on`` has no modifiers).
        root_attrs["bz-init"] = anchored_dismiss_init("open")

        # ── Hidden form-data input — JSON pair ─────────────────────
        hidden_input = hidden_carrier(
            value_expr="JSON.stringify([vstart, vend])",
            initial=json.dumps([initial_start, initial_end])
            if (initial_start or initial_end) else "",
            name=name,
            required=required,
            extra=hidden_extra,
        )

        # ── Visible editable start / end inputs ───────────────────
        def _make_field(
            varname: str,
            placeholder: str | None,
            label: str,
            extra_class: str = "",
        ) -> Element:
            cls = self.compose_class("input_field")
            if extra_class:
                cls = f"{cls} {extra_class}"
            initial = initial_start if varname == "vstart" else initial_end
            attrs: dict[str, Any] = {
                "type": "text",
                **typed_hint(placeholder),
                "class": cls,
                "value": initial,
                # Shows the end in the page's language, writes it once
                # normalised into ISO.
                **typed_field_attrs(varname, normalise_to_iso_js, shown_date_js),
                "autocomplete": "off",
                "inputmode": "numeric",
                "spellcheck": "false",
                "aria-label": label,
            }
            if disabled:
                attrs["disabled"] = True
            # Copy, not mutate — ``relocated_to_fields["bz-on:blur"]``
            # combines against THIS field's own normalise expression
            # (varname-specific), so the merge can't be shared across
            # the start/end calls.
            merged = dict(relocated_to_fields)
            if "bz-on:blur" in merged:
                merged["bz-on:blur"] = (
                    f"{attrs['bz-on:blur']}; {merged['bz-on:blur']}"
                )
            attrs.update(merged)
            if required:
                attrs["aria-required"] = "true"
            # One label over two fields: each keeps saying which end it is.
            keep_own_name(attrs, f"{self.id}_{varname}")
            # Reactive ``disabled`` → both editable fields, not the
            # wrapper. The frame greys out by itself with them
            # (``has-[input:disabled]`` in the theme).
            self.forward_binding("disabled", attrs)
            return Element(tag="input", attrs=attrs, children=())

        start_input_el = _make_field(
            "vstart",
            self._placeholder_start,
            text("date_range_picker.start"),
            slots.get("input_field_start", ""),
        )
        end_input_el = _make_field("vend", self._placeholder_end,
                                   text("date_range_picker.end"))

        # ``emit_text_slot`` returns ``None`` for an empty slot (``separator=""``)
        # and its contract requires the caller to skip it — dropping ``None`` into
        # ``children`` would crash serialize. Filter before building the span.
        sep_text = self.emit_text_slot(self._separator)
        separator_node = Element(
            tag="span",
            attrs={"class": self.compose_class("separator")},
            children=tuple(c for c in (sep_text,) if c is not None),
        )

        children_in_frame: list[Any] = [
            start_input_el,
            separator_node,
            end_input_el,
        ]

        # ── Clear button ──────────────────────────────────────────
        if self._clearable:
            clear_btn = clear_button(
                css=self.compose_class("clear_button"),
                icon_css=self.compose_class("button_icon"),
                aria_label=text("date_range_picker.clear"),
                clear_js="vstart = ''; vend = ''",
                show_when="vstart || vend",
                has_value_at_ssr=bool(initial_start or initial_end),
                disabled=disabled,
            )
            self.forward_binding("disabled", clear_btn.attrs)
            children_in_frame.append(clear_btn)

        # ── Calendar trigger button ───────────────────────────────
        trigger_btn = trigger_button(
            icon="calendar",
            css=self.compose_class("trigger_button"),
            icon_css=self.compose_class("button_icon"),
            aria_label=text("date_range_picker.open"),
            disabled=disabled,
        )
        self.forward_binding("disabled", trigger_btn.attrs)
        children_in_frame.append(trigger_btn)

        # ``bz-ref="bztrigger"`` : the floating anchor the panel pins against
        # (same idiom as date_picker / Select / Combobox).
        input_frame = Element(
            tag="div",
            attrs={
                # The step's height lives on the FRAME, which carries
                # the border — otherwise the control renders 2 px more
                # than ``ui.input`` at the same ``size=`` (cf. the
                # theme's note).
                "class": self.compose_class("input_frame"),
                "bz-ref": "bztrigger",
            },
            children=tuple(children_in_frame),
        )

        # ── Popover panel with Calendar(mode=range) ───────────────
        cal_kwargs: dict[str, Any] = {
            "mode": "range",
            "color": color,
            "size": size_key,
            "week_start": self._weekstart,
            "marks": self._marks,
            "weekday_names": list(self._weekday_names)
            if self._weekday_names else None,
            "month_names": list(self._month_names)
            if self._month_names else None,
        }
        if min_binding is not None:
            cal_kwargs["min"] = min_binding
        elif self._reactive_values.get("min"):
            cal_kwargs["min"] = self._reactive_values.get("min")
        if max_binding is not None:
            cal_kwargs["max"] = max_binding
        elif self._reactive_values.get("max"):
            cal_kwargs["max"] = self._reactive_values.get("max")
        if disabled_binding is not None:
            cal_kwargs["disabled"] = disabled_binding
        elif disabled:
            cal_kwargs["disabled"] = True
        if self._disabled_dates:
            cal_kwargs["disabled_dates"] = self._disabled_dates

        # On change : Calendar emits the (start, end) pair as
        # ``$event.detail.value`` (array). Write both endpoints back
        # into the scope vars, close the popover if requested.
        on_change_parts = [
            "vstart = ($event.detail.value || [])[0] || ''",
            "vend = ($event.detail.value || [])[1] || ''",
        ]
        if self._close_on_pick:
            on_change_parts.append("open = false")
        cal_kwargs["on_change"] = ClientAction("; ".join(on_change_parts))

        # Drop the calendar's static ``value`` attr — sync lives on the
        # wrapper's ``bz-effect`` (cf. ``root_attrs[bz-effect]`` above)
        # where vstart/vend are directly in scope.
        cal_el = panel_calendar(self, cal_kwargs)
        cal_attrs = {**cal_el.attrs}
        cal_attrs.pop("value", None)
        cal_el = _dc.replace(cal_el, attrs=cal_attrs)

        # ``bz-ref="bzpanel"`` + shared ``anchored_panel_effect`` : floating
        # best-fit (``bottom-start``, flip / clamp to the viewport) instead of
        # a static ``absolute top-full left-0`` that would clip at the edge.
        panel_node = anchored_panel(
            css=slots.get("panel", ""),
            children=(cal_el,),
        )

        return Element(
            tag=self._tag,
            attrs=root_attrs,
            children=(hidden_input, input_frame, panel_node),
        )
