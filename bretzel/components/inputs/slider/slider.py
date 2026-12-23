"""``Slider`` — drag-to-pick numeric value, single or range.

Single mode (default) : one handle, one scalar value. Range mode
(``range=True``) : two handles, a ``[start, end]`` array value.
Both share the same render path ; the difference is the number of
handles and the value shape.

Interactions :

- **Drag** : pointer-down on a handle starts a drag. The track
  ``setPointerCapture`` so the pointer-move keeps tracking even
  when the cursor leaves the handle. Drag-induced updates skip the
  CSS transition (via ``data-dragging``) so the handle tracks the
  pointer 1:1 with no easing lag.
- **Click on track** : in single mode jumps the value to the
  clicked position. In range mode moves whichever handle is
  closer to the click.
- **Keyboard** : arrow keys ±step ; PageUp/Down ±step*10 ;
  Home/End to bounds. Each handle handles its own keyboard.
- **Tooltip** : the live value pops up above the handle on
  hover / focus / drag, hides otherwise.

A11y :

- Each handle wears ``role="slider"`` + ``aria-valuemin``,
  ``aria-valuemax``, reactive ``bz-attr:aria-valuenow``.
- The handle is the focusable element (``tabindex="0"``).
- Range handles get an explicit ``aria-label="start"`` /
  ``"end"`` so screen readers can distinguish them.

Form integration : when ``value`` is a binding, ``AUTONAME_FROM
= "value"`` derives the HTML ``name`` from the field. Range values
ride as ``JSON.stringify([start, end])`` on a hidden input — same
idiom Select / Combobox use for their multi mode.

Imperative API (cf. ``imperative-api.md`` § input-value family) :

- ``.set(value)`` — write-through binding if any, else DOM dispatch.
  ``value`` is a scalar in single mode, ``[start, end]`` in range.
- ``.clear()`` — single → reset to ``min`` ; range → reset to
  ``[min, max]`` (full span). Sugar over ``.set()``.
- ``.focus()`` / ``.blur()`` — direct DOM commands targeting the
  first handle.

Runtime notes :

- ``bz-on`` carries no modifier grammar, so every modifier is inlined :
  ``.stop`` → ``$event.stopPropagation();``, ``.self`` → a target guard,
  key filters → a ``$event.key`` guard.
- There is no ``.window`` modifier : the drag flow registers ONE window
  ``pointermove`` + ``pointerup`` pair on the root via
  ``$bz.helpers.onWindow`` in ``bz-init``. ``_dragging`` carries the
  active target, so a single listener routes correctly.
- Scope methods can't reach ``$refs`` / ``$el``, so the track and change
  carrier are captured into ``_track`` / ``_carrier`` at ``bz-init`` ;
  ``_emitChange`` defers via ``queueMicrotask``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.base.commands import ValueCommands
from bretzel.components.base.field_wiring import (
    hidden_carrier_attrs,
    keep_own_name,
    relocate_aria,
    relocate_handlers,
)
from bretzel.components.base.focus import FocusCommands
from bretzel.components.base.scope_wiring import bool_attr, scope_literal
from bretzel.components.base.theme_values import theme_context
from bretzel.components.inputs.slider.theme import SLIDER_THEME
from bretzel.core.tree import Element, Node
from bretzel.render import text
from bretzel.state.scopes.client import ClientAction


def _bound(slider: Component, prop: str, default: float) -> float:
    """A bound as a number; ``0`` is one."""
    value = slider._reactive_values.get(prop)
    return default if value is None else float(value)


class Slider(ValueCommands, FocusCommands, Component):
    """A handle dragged along a track to pick a number, or two handles for a range.

    Args:
        value: The number picked, or ``[start, end]`` with ``range=True``.
            Without it, ``min``, or the whole span for a range.
        min: The lowest value, at the left end of the track.
        max: The highest value, at the right end of the track.
        step: The gap between two values the handle stops at; the arrow
            keys move one step, Page Up and Page Down ten.
        range: Shows two handles, and ``value`` becomes ``[start, end]``.
        name: The field name the value is sent under; without it, the name
            of the state field given to ``value=``.
        required: Has no effect: a slider always holds a value.
        on_change: What runs when the user lets go of the handle or
            presses a key, not at each step of a drag: a server function
            or a client action.
    """

    THEME: ClassVar[dict[str, Any]] = SLIDER_THEME
    THEME_KEY: ClassVar[str] = "slider"
    IS_CONTAINER: ClassVar[bool] = False
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value", "disabled")
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("set", "clear", "focus", "blur")
    # Where ``autofocus=`` / ``.focus()`` land: the (first) thumb.
    FOCUS_TARGET: ClassVar[tuple[str, ...] | None] = ("[role=slider]",)
    EVENTS: ClassVar[tuple[str, ...]] = ("change", "focus", "blur")

    name: str | None = reactive_prop(default=None, emit_attr=False)
    value: Any = reactive_prop(default=None, emit_attr=False, writes=True, names_field=True)
    min: float = reactive_prop(default=0.0, emit_attr=False)
    max: float = reactive_prop(default=100.0, emit_attr=False)
    step: float = reactive_prop(default=1.0, emit_attr=False)
    range: bool = reactive_prop(default=False, emit_attr=False)
    disabled: bool = reactive_prop(default=False, emit_attr=False)
    required: bool = reactive_prop(default=False, emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)

    def __init__(
        self,
        *,
        value: Any = None,
        min: float | None = None,
        max: float | None = None,
        step: float | None = None,
        range: bool | None = None,
        name: str | None = None,
        disabled: bool | None = None,
        required: bool | None = None,
        color: str | None = None,
        size: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_focus: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_blur: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            name=name, value=value,
            min=min, max=max, step=step,
            range=range,
            disabled=disabled, required=required,
            color=color, size=size,
            on_change=on_change,
            on_focus=on_focus,
            on_blur=on_blur,
            **kwargs,
        )

    # ── Imperative write-only API ─────────────────────────────────────

    def clear(self) -> str:
        """Reset to a "neutral" value :
        - single mode → ``min``
        - range mode  → ``[min, max]`` (full span)
        Sugar over ``.set()`` so the clear path goes through the
        same code as any external set."""
        is_range = bool(self._reactive_values.get("range"))
        min_v = _bound(self, "min", 0.0)
        max_v = _bound(self, "max", 100.0)
        if is_range:
            return self.set([min_v, max_v])
        return self.set(min_v)

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        _theme, slots, _sizes, _size_key, _color = theme_context(self)
        is_range = bool(self._reactive_values.get("range"))
        disabled = bool(self._reactive_values.get("disabled"))
        required = bool(self._reactive_values.get("required"))
        # ``disabled`` is a BINDABLE_PROP : it can be a static bool OR a
        # ClientBinding. ``_disabledState()`` must reflect the LIVE value
        # so the pointer / keyboard guards actually bail (the factory's
        # default returns a constant ``false`` — a div-based control has
        # no native ``disabled`` to lean on, unlike NumberInput's input).
        # ``disabled_js`` is the JS the per-instance override returns ;
        # ``None`` → keep the factory default (never disabled).
        disabled_binding = self._binding_metadata.get("disabled")
        if disabled_binding is not None:
            disabled_js: str | None = f"!!({disabled_binding.binding_path()})"
        elif disabled:
            disabled_js = "true"
        else:
            disabled_js = None
        min_v = _bound(self, "min", 0.0)
        max_v = _bound(self, "max", 100.0)
        step_v = float(self._reactive_values.get("step") or 1.0)

        # ── Initial value normalisation ─────────────────────────────
        raw_initial = self._reactive_values.get("value")
        if is_range:
            if isinstance(raw_initial, (list, tuple)) and len(raw_initial) >= 2:
                initial_value = [float(raw_initial[0]), float(raw_initial[1])]
            else:
                initial_value = [min_v, max_v]
        else:
            if raw_initial is None:
                initial_value = min_v
            else:
                try:
                    initial_value = float(raw_initial)
                except (TypeError, ValueError):
                    initial_value = min_v

        # ── Value binding resolution ────────────────────────────────
        value_binding = self._binding_metadata.get("value")
        value_expr = (
            value_binding.binding_path() if value_binding is not None else "value"
        )

        # ── Event relocation ────────────────────────────────────────
        # change → hidden input (form-data dispatcher reads name+value)
        # focus / blur → first handle (the focusable element)
        # A callable handler rides as the native HTMX action set, a
        # string handler as ``bz-on:<event>`` ; relocate both flavours.
        root_attrs = self.emit_attrs()
        relocated_to_hidden: dict[str, Any] = {}
        relocated_to_handle: dict[str, Any] = {}
        relocate_handlers(root_attrs, {
            "change": relocated_to_hidden,
            "focus": relocated_to_handle,
            "blur": relocated_to_handle,
        })
        # Every handle is focusable, so each one is named and described,
        # where only the first relays focus / blur.
        aria_of_handles: dict[str, Any] = {}
        relocate_aria(root_attrs, aria_of_handles, takes_required=False)

        # ── Form-data name (autoname) ───────────────────────────────
        derived_name = self._derive_field_name()  # reused by value_server_backed below
        fallback = "value" if relocated_to_hidden else None
        name = self._reactive_values.get("name") or derived_name or fallback
        # ``_serverSync`` re-adopts ``value`` from the server on a
        # @refreshable swap — ONLY when server-backed (``value=
        # server_state.field``). An unbound / literal slider owns its
        # position client-side : re-adopting the SSR initial on every swap
        # would reset the user's drag when an unrelated handler refreshes
        # the section. Same gate as Select / Combobox (cf. traps.md).
        # ``derived_name`` (above) already carries the field_name stamp in
        # local mode — reuse it rather than re-reading the value.
        value_server_backed = self._value_server_backed("value")

        # ── Hidden input ────────────────────────────────────────────
        hidden_nodes: list[Node] = []
        if name or relocated_to_hidden:
            if is_range:
                initial_str = json.dumps(
                    [float(v) for v in initial_value]
                )
                value_directive = (
                    f"JSON.stringify({value_expr} || [])"
                )
            else:
                initial_str = str(initial_value)
                value_directive = f"String({value_expr})"
            # ``dispatch=None``: Slider is the only control to pull its
            # ``change`` from a SCOPE METHOD (``_emitChange``, which
            # defers through ``queueMicrotask`` after the gesture ends)
            # rather than from a ``bz-effect`` on the value — a drag
            # writes the value continuously, and one dispatch per tick
            # would POST at every pixel. The refusal is written HERE, at
            # the construction site, instead of being inferred from an
            # absent `bz-effect`.
            hidden_attrs: dict[str, Any] = dict(
                hidden_carrier_attrs(
                    value_directive, initial=initial_str, dispatch=None
                )
            )
            if name:
                hidden_attrs["name"] = str(name)
            if required:
                hidden_attrs["required"] = True
            hidden_attrs.update(relocated_to_hidden)
            hidden_nodes.append(
                Element(tag="input", attrs=hidden_attrs, children=())
            )

        # ── bz-data : range or scalar ───────────────────────────────
        # The ~15 drag / keyboard / pointer / clamp methods live ONCE in
        # ``$bz.slider.scope`` (``slider.js``); they branch on
        # ``_range``. The bounds are server config — a ``min=`` changed
        # server-side must not stay frozen at its first mount's value.
        # ⚠️ ``_dragging`` / ``_hovered`` / ``_focused`` / ``_track`` /
        # ``_carrier`` / ``_precCache`` are CLIENT interaction state:
        # re-seeding them would cut a drag in progress. ``disabled`` is
        # a METHOD override (``_disabledState``), re-read on every
        # gesture — a field would freeze a bound lock at mount.
        bz_data = scope_literal(
            "$bz.slider.scope",
            cell="value",
            initial=json.dumps(initial_value),
            binding_path=value_expr if value_binding is not None else None,
            server_synced=value_server_backed,
            methods=(
                [f"_disabledState() {{ return {disabled_js}; }}"]
                if disabled_js is not None
                else []
            ),
            fields={
                "_dragging": "null",
                "_hovered": "null",
                "_focused": "null",
                "_track": "null",
                "_carrier": "null",
                "_precCache": "undefined",
            },
            config={
                "_range": "true" if is_range else "false",
                "_min": json.dumps(min_v),
                "_max": json.dumps(max_v),
                "_step": json.dumps(step_v),
            },
        )

        # ── Track + fill + handles ──────────────────────────────────
        track_class = self.compose_class("track")
        fill_class = slots.get("fill", "")
        handle_class = self.compose_class("handle")
        tooltip_class = slots.get("tooltip", "")

        # Fill positioning :
        # - single : ``left: 0%``, ``width: pct(value)%``
        # - range  : ``left: pct(start)%``, ``width: pct(end)-pct(start)%``
        if is_range:
            fill_style = (
                "'left: ' + _pct(_picked()[0]) + '%; "
                "width: ' + (_pct(_picked()[1]) - _pct(_picked()[0])) + '%'"
            )
        else:
            fill_style = (
                "'left: 0%; width: ' + _pct(_picked()) + '%'"
            )
        fill_node = Element(
            tag="div",
            attrs={
                "class": fill_class,
                "bz-attr:style": fill_style,
                # Data-attrs reactive : stringify so the runtime keeps
                # the literal ``"false"`` (CSS ``data-[dragging=true]``
                # selectors need a present attribute). ``bz-attr`` drops
                # the attribute on a bare boolean ``false``.
                "bz-attr:data-dragging": (
                    bool_attr("_dragging !== null")
                ),
            },
            children=(),
        )

        # Handles. Single = 1, range = 2 (start + end).
        handle_nodes: list[Node] = []
        if is_range:
            handle_nodes.append(self._build_handle(
                handle_class=handle_class,
                tooltip_class=tooltip_class,
                target="start",
                pct_expr="_pct(_picked()[0])",
                value_text_expr="_picked()[0]",
                aria_label=text("slider.range_start"),
                relocated_attrs=relocated_to_handle,
                aria_attrs=aria_of_handles,
                disabled=disabled,
            ))
            handle_nodes.append(self._build_handle(
                handle_class=handle_class,
                tooltip_class=tooltip_class,
                target="end",
                pct_expr="_pct(_picked()[1])",
                value_text_expr="_picked()[1]",
                aria_label=text("slider.range_end"),
                # Only the first handle relays focus / blur events
                # (Combobox / Select do the same with their trigger).
                relocated_attrs={},
                aria_attrs=aria_of_handles,
                disabled=disabled,
            ))
        else:
            handle_nodes.append(self._build_handle(
                handle_class=handle_class,
                tooltip_class=tooltip_class,
                target="value",
                pct_expr="_pct(_picked())",
                value_text_expr="_picked()",
                aria_label=None,
                relocated_attrs=relocated_to_handle,
                aria_attrs=aria_of_handles,
                disabled=disabled,
            ))

        track_attrs: dict[str, Any] = {
            "class": track_class,
            "bz-ref": "bztrack",
            # Click anywhere on the track to jump the closest
            # handle there. ``_jumpToPointer`` reads the click
            # X relative to the track and writes the value via
            # the canonical setter. ``.self`` inlined : only react
            # when the track itself (not a handle) is the target.
            "bz-on:pointerdown": (
                "if ($event.target !== $el) return; "
                "_jumpToPointer($event)"
            ),
        }
        # Disabled : block ALL pointer interaction at the track (it
        # cascades to the handles — none re-enables pointer-events). The
        # ``cursor`` / ``opacity`` muted visual lives on the ROOT, NOT
        # here : ``pointer-events: none`` makes the track transparent to
        # the mouse, so its own ``cursor`` is ignored — the hover falls
        # THROUGH to the root (which keeps pointer-events auto), and the
        # root's ``cursor-not-allowed`` is what the user sees. Reactive so
        # a bound ``disabled`` toggles live ; the scope JS guards are
        # defence-in-depth (and cover the imperative ``.set()`` path).
        # Emitted only when disable-able, to avoid a dead effect on every
        # enabled slider.
        if disabled_js is not None:
            track_attrs["bz-class"] = (
                "{'pointer-events-none': _disabledState()}"
            )
        track_node = Element(
            tag="div",
            attrs=track_attrs,
            children=(fill_node, *handle_nodes),
        )

        # ── Root assembly ───────────────────────────────────────────
        root_attrs["class"] = " ".join(p for p in (
            slots.get("root", ""),
        ) if p)
        if disabled:
            root_attrs["aria-disabled"] = "true"
        self.forward_binding("disabled", root_attrs, as_attr="aria-disabled")
        # Muted visual + the not-allowed cursor : on the ROOT (keeps
        # pointer-events auto) so the cursor actually shows when hovering
        # the pointer-events-none track (cf. track bz-class above).
        if disabled_js is not None:
            root_attrs["bz-class"] = (
                "{'opacity-50 cursor-not-allowed': _disabledState()}"
            )
        root_attrs["bz-data"] = bz_data
        # Capture the track + change carrier (scope methods have no
        # ``$refs`` / ``$el`` in reach), and register the window-level
        # pointer flow ONCE here — V3 ``bz-on`` has no ``.window``
        # modifier, so drag-move / drag-end ride ``$bz.helpers.onWindow``
        # (one pair for both handles ; ``_dragging`` carries the target).
        root_attrs["bz-init"] = (
            "_track = $refs.bztrack; "
            "_carrier = $refs.bzhidden || $el; "
            "$bz.helpers.onWindow('pointermove', (e) => { "
            "if (_dragging !== null) _drag(e); }); "
            "$bz.helpers.onWindow('pointerup', (e) => { "
            "if (_dragging !== null) _endDrag(e); })"
        )
        # Imperative-API listener. The scope ``_setValue`` fires change
        # itself (uniform with drag / keyboard paths).
        root_attrs["bz-on:bz-set"] = "_setValue($event.detail.value)"

        return Element(
            tag=self._tag,
            attrs=root_attrs,
            children=(*hidden_nodes, track_node),
        )

    # ── Helpers ────────────────────────────────────────────────────────

    def _build_handle(
        self,
        *,
        handle_class: str,
        tooltip_class: str,
        target: str,
        pct_expr: str,
        value_text_expr: str,
        aria_label: str | None,
        relocated_attrs: dict[str, Any],
        aria_attrs: dict[str, Any],
        disabled: bool,
    ) -> Element:
        """One draggable handle + its hover/focus tooltip.

        ``target`` is the field name the drag writes to inside the
        bz-data scope : ``"value"`` for single mode ; ``"start"`` /
        ``"end"`` for range mode. The drag / keyboard handlers route
        to ``_setHandle(target, newValue)`` which knows how to write
        the value (binding path or local field, scalar or array).
        """
        target_js = json.dumps(target)
        # Combine (don't overwrite) when a user-relocated client-string
        # handler targets the SAME event as the handle's own internal
        # focus/blur tooltip-visibility tracking (``_focused``). A blind
        # ``**relocated_attrs`` spread here would silently destroy the
        # internal wiring by dict-key collision. Internal logic runs
        # FIRST so ``_focused`` stays consistent before the caller's
        # expression runs. Server callables never collide -- they route
        # through ``hx-*``/``data-bz-sig``, never ``bz-on:<event>``.
        _internal_focus_blur = {
            "bz-on:focus": f"_focused = {target_js}",
            "bz-on:blur": "_focused = null",
        }
        for ev_attr, internal_expr in _internal_focus_blur.items():
            if ev_attr in relocated_attrs:
                relocated_attrs = {
                    **relocated_attrs,
                    ev_attr: f"{internal_expr}; {relocated_attrs[ev_attr]}",
                }
        attrs: dict[str, Any] = {
            "class": handle_class,
            "role": "slider",
            "tabindex": "0" if not disabled else "-1",
            "bz-attr:style": f"'left: ' + {pct_expr} + '%'",
            "bz-attr:data-dragging": (
                bool_attr(f"_dragging === {target_js}")
            ),
            "bz-attr:aria-valuenow": value_text_expr,
            "bz-attr:aria-valuemin": "_min",
            "bz-attr:aria-valuemax": "_max",
            "bz-attr:aria-disabled": bool_attr("_disabledState()"),
            # Drag : capture the pointer on the TRACK so the move
            # keeps firing even when the cursor leaves the handle.
            # ``.stop`` inlined so the track's pointerdown ``.self``
            # guard doesn't ALSO fire (we don't want a click-jump on
            # top of the drag). The window pointermove / pointerup
            # flow is registered on the root's bz-init.
            "bz-on:pointerdown": (
                f"$event.stopPropagation(); "
                f"_startDrag({target_js}, $event)"
            ),
            # Keyboard nav : standard slider semantics. Key filters +
            # ``.prevent`` inlined (V3 bz-on has no modifier grammar).
            "bz-on:keydown": (
                f"const k = $event.key; "
                f"if (k === 'ArrowLeft' || k === 'ArrowDown') {{ "
                f"$event.preventDefault(); _nudge({target_js}, -_step); }} "
                f"else if (k === 'ArrowRight' || k === 'ArrowUp') {{ "
                f"$event.preventDefault(); _nudge({target_js}, _step); }} "
                f"else if (k === 'PageDown') {{ "
                f"$event.preventDefault(); _nudge({target_js}, -_step * 10); }} "
                f"else if (k === 'PageUp') {{ "
                f"$event.preventDefault(); _nudge({target_js}, _step * 10); }} "
                f"else if (k === 'Home') {{ "
                f"$event.preventDefault(); _setHandle({target_js}, _min); "
                f"_emitChange(); }} "
                f"else if (k === 'End') {{ "
                f"$event.preventDefault(); _setHandle({target_js}, _max); "
                f"_emitChange(); }}"
            ),
            # Tooltip toggle : hover / focus / drag → visible.
            "bz-on:mouseenter": f"_hovered = {target_js}",
            "bz-on:mouseleave": "_hovered = null",
            "bz-on:focus": f"_focused = {target_js}",
            "bz-on:blur": "_focused = null",
            **relocated_attrs,
        }
        attrs.update(aria_attrs)
        if aria_label:
            attrs["aria-label"] = aria_label
            keep_own_name(attrs, f"{self.id}_{target}")
        if disabled:
            attrs["aria-disabled"] = "true"
        if "disabled" in self._binding_metadata:
            attrs["bz-attr:tabindex"] = "_disabledState() ? '-1' : '0'"

        # Tooltip child : visible when this handle is hovered /
        # focused / being dragged. ``bz-show`` toggles display ; the
        # FOUC pre-stamp keeps it hidden before the runtime boots.
        tooltip_attrs: dict[str, Any] = {
            "class": tooltip_class,
            "bz-show": (
                f"_hovered === {target_js} || "
                f"_focused === {target_js} || "
                f"_dragging === {target_js}"
            ),
            "bz-text": value_text_expr,
            "style": "display:none",
        }
        tooltip = Element(
            tag="div",
            attrs=tooltip_attrs,
            children=(),
        )

        return Element(tag="div", attrs=attrs, children=(tooltip,))


__all__ = ["Slider"]
