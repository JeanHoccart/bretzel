"""``NumberInput`` — numeric input with vertical ± stepper buttons.

Sits next to :class:`Input` in the form family. We ship a dedicated
component (rather than ``ui.input(type="number")``) because the
behavior surface is too different :

- stepper buttons (``+ step`` / ``- step``)
- clamp to ``min`` / ``max`` on blur (browser native ``type=number``
  silently lets out-of-range values stick — the user submits invalid
  data)
- float precision rounding (``0.1 + 0.1 + 0.1 === 0.30000000000000004``
  — same trick as Slider, ``toFixed(stepPrecision)``)
- keyboard nav (ArrowUp/Down ± step, PageUp/Down ± step*10)
- optional wheel-while-focused inc/dec (``wheel=True``; off by default)
- imperative ``.increment()`` / ``.decrement()`` (in addition to the
  standard ``.set / .clear / .focus / .blur``)

Form integration : ``AUTONAME_FROM = "value"``. The value travels in an
``<input type="hidden">`` — « 2.5 » whatever the language — while the
visible field SHOWS it with the language's decimal mark (« 2,5 » in
French) and reads it back. If the visible field carried the form data
itself, it could only hold « 2.5 », and the comma a French user types
would be refused before it lands.

Imperative API (cf. ``imperative-api.md`` § input-value family) :

- ``.set(value)`` — write-through binding if any, else DOM dispatch.
- ``.clear()`` — reset to ``min`` if bounded, else ``0``.
- ``.focus()`` / ``.blur()`` — direct DOM commands on the input.
- ``.increment()`` / ``.decrement()`` — dispatch a ``bz-step``
  CustomEvent with ``detail.delta = ±step`` ; the bz-data listener
  computes the new value (clamped, snapped to step) and writes it.

The ``bz-on`` directive has no modifier grammar (no ``.prevent`` / key
filters), so those are inlined into the handler bodies below. Scope
methods run bound to the proxy and can't reach ``$refs`` / ``$el`` — the
carrier ``<input>`` is captured into ``_carrier`` at ``bz-init`` so
``_emitChange`` can dispatch the synthetic ``change`` from there.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.base.commands import ValueCommands
from bretzel.components.base.field_wiring import (
    hidden_carrier_attrs,
    relocate_aria,
    relocate_handlers,
)
from bretzel.components.base.focus import FocusCommands
from bretzel.components.base.scope_wiring import scope_literal
from bretzel.components.base.theme_values import theme_context
from bretzel.components.inputs.number_input.theme import (
    NUMBER_INPUT_THEME,
)
from bretzel.components.primitives.icon import Icon
from bretzel.core.tree import Element, Node
from bretzel.render import text
from bretzel.state.scopes.client import ClientAction


class NumberInput(ValueCommands, FocusCommands, Component):
    """A number field with up and down buttons, kept between its bounds.

    Args:
        value: The number in the field, shown with the page's decimal mark
            (``2,5`` in French) and sent as ``2.5``; bind it to a state field
            to read it back.
        min: The lowest value; a smaller number is raised to it when one
            leaves the field, and the down button stops there.
        max: The highest value; a larger number is lowered to it when one
            leaves the field, and the up button stops there.
        step: What the buttons and the arrow keys add or take away, 1 by
            default (Page Up and Page Down move ten steps); a typed number is
            rounded to the nearest step, counted from ``min``.
        name: The field name the number is sent under in a form. Without it,
            the name of the state field bound to ``value``.
        placeholder: The hint shown while the field is empty.
        wheel: Lets the mouse wheel change the value while the field has
            focus; off by default, so scrolling the page never changes a
            number.
        required: Marks the field as one that must be filled; screen readers
            announce it, and checking it is left to your server code.
    """

    THEME: ClassVar[dict[str, Any]] = NUMBER_INPUT_THEME
    THEME_KEY: ClassVar[str] = "number_input"
    IS_CONTAINER: ClassVar[bool] = False
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value", "disabled")
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("set", "clear", "focus", "blur", "increment", "decrement")
    # Where ``autofocus=`` / ``.focus()`` land: the typed field, not the steppers.
    FOCUS_TARGET: ClassVar[tuple[str, ...] | None] = ("input[type=text]",)
    # What a carrier (a second server handler) listens to.
    DOM_EVENTS: ClassVar[dict[str, str]] = {"change": "bzchange"}
    EVENTS: ClassVar[tuple[str, ...]] = ("change", "focus", "blur")

    name: str | None = reactive_prop(default=None, emit_attr=False)
    value: Any = reactive_prop(default=None, emit_attr=False, writes=True, names_field=True)
    min: Any = reactive_prop(default=None, emit_attr=False)
    max: Any = reactive_prop(default=None, emit_attr=False)
    step: float = reactive_prop(default=1.0, emit_attr=False)
    placeholder: str | None = reactive_prop(default=None, emit_attr=False)
    #: Off by default: a field that has the focus would otherwise change its
    #: value, in silence, under the wheel that meant to scroll the page.
    wheel: bool = reactive_prop(default=False, emit_attr=False)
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
        name: str | None = None,
        placeholder: str | None = None,
        wheel: bool | None = None,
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
            placeholder=placeholder, wheel=wheel,
            disabled=disabled, required=required,
            color=color, size=size,
            on_change=on_change,
            on_focus=on_focus,
            on_blur=on_blur,
            **kwargs,
        )

    # ── Imperative write-only API ─────────────────────────────────────

    def clear(self) -> str:
        """Reset to ``min`` if bounded, else ``0``."""
        min_v = self._reactive_values.get("min")
        target = float(min_v) if min_v is not None else 0.0
        return self.set(target)

    def increment(self) -> str:
        """Bump the value by ``+step``. Goes through the bz-data's
        ``_nudge`` method so clamping + precision are respected."""
        return self._dispatch_command("bz-step", value=1)

    def decrement(self) -> str:
        """Bump the value by ``-step``."""
        return self._dispatch_command("bz-step", value=-1)

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        _theme, slots, _sizes, _size_key, _color = theme_context(self)
        disabled = bool(self._reactive_values.get("disabled"))
        required = bool(self._reactive_values.get("required"))
        placeholder = self._reactive_values.get("placeholder") or ""
        wheel_on = bool(self._reactive_values.get("wheel", False))

        min_raw = self._reactive_values.get("min")
        max_raw = self._reactive_values.get("max")
        step_raw = self._reactive_values.get("step") or 1.0
        min_js = "null" if min_raw is None else json.dumps(float(min_raw))
        max_js = "null" if max_raw is None else json.dumps(float(max_raw))
        step_js = json.dumps(float(step_raw))

        # ── Initial value ───────────────────────────────────────────
        raw_initial = self._reactive_values.get("value")
        if raw_initial is None or raw_initial == "":
            initial_value: float | None = None
        else:
            try:
                initial_value = float(raw_initial)
            except (TypeError, ValueError):
                initial_value = None

        # ── Value binding resolution ────────────────────────────────
        value_binding = self._binding_metadata.get("value")
        value_expr = (
            value_binding.binding_path() if value_binding is not None else "value"
        )

        # ── Event relocation ────────────────────────────────────────
        # The shell wrapper just holds layout. ``focus`` / ``blur`` live
        # on the visible input, the only one to receive them; a ``change``
        # on the hidden value carrier, the one the form data reads.
        root_attrs = self.emit_attrs()
        relocated_to_input: dict[str, Any] = {}
        carrier_attrs: dict[str, Any] = {}
        # ── on_change must see the COMMITTED value, not the raw DOM ──
        # The browser fires a NATIVE ``change`` on blur *before* our
        # ``bz-on:blur`` reformats the draft — so a user ``on_change``
        # listening on ``change`` would read the dirty raw text (and
        # fire twice, once more for our synthetic dispatch). We route
        # every observer onto a private ``bzchange`` event that ONLY
        # ``_emitChange`` dispatches — after ``_write`` + the reactive
        # flush settle, so ``$event.target.value`` is canonical. The
        # native ``change`` is left with no listeners. Covers both the
        # string handler (``bz-on:change``) and the callable handler
        # (``hx-trigger="change"`` ± a debounce/throttle modifier).
        relocate_handlers(root_attrs, {
            "change": (carrier_attrs, "bzchange"),
            "focus": relocated_to_input,
            "blur": relocated_to_input,
        })
        relocate_aria(root_attrs, relocated_to_input)

        # ── Form-data name (autoname) ───────────────────────────────
        name = self._reactive_values.get("name") or self._derive_field_name()

        # ── Input attrs ─────────────────────────────────────────────
        input_class = self.compose_class("input")
        # ``inputmode="decimal"`` triggers the numeric keyboard on
        # mobile without forcing ``type="number"`` (which has a lot
        # of cross-browser quirks : leading zeros stripped, ``e``
        # accepted as scientific notation, no consistent clamp, etc.).
        input_attrs: dict[str, Any] = {
            "type": "text",
            "inputmode": "decimal",
            "class": input_class,
            "bz-ref": "bzinput",
            # The visible display value : during typing the user
            # sees their raw text (so they can backspace freely) ;
            # when the input loses focus we re-render the number from
            # the bound value, with the language's decimal mark.
            "bz-attr:value": (
                "_focused ? _draft : _displayValue()"
            ),
            # Keystroke filter. The carrier is ``type="text"`` (so we can
            # read partial drafts — ``type="number"`` returns "" on any
            # transient-invalid value, killing the draft model ; cf. the
            # module docstring). The flip side is the browser blocks
            # nothing, so a user could type letters into a "number" field.
            # ``beforeinput`` is cancelable for ``insertText`` /
            # ``insertFromPaste`` : we reject any insertion carrying a
            # char outside ``[0-9.,-]`` *before* it lands, so no letter
            # ever shows and there's no caret-restore dance — the comma
            # is a French decimal mark (``_typed`` reads it). ``data`` is
            # null for deletions / IME composition — left untouched.
            "bz-on:beforeinput": (
                "if ($event.data != null && "
                "/[^0-9.,-]/.test($event.data)) $event.preventDefault();"
            ),
            "bz-on:input": "_draft = $event.target.value; _commitDraft(false)",
            # NOTE : we do NOT wire ``bz-on:change="_commitDraft(true)"``
            # on the input. ``_commitDraft(true)`` ends by calling
            # ``_emitChange`` which dispatches a synthetic ``change``
            # event — wiring our own listener back onto ``change`` would
            # make every commit re-trigger itself → infinite loop, page
            # froze. ``bz-on:blur`` already covers the "commit on lose
            # focus" path. Synthetic ``change`` events stay for
            # downstream observers (user's ``on_change=`` handler
            # relocated below) ; we don't listen to them ourselves.
            "bz-on:focus": (
                "_focused = true; "
                "_draft = _displayValue()"
            ),
            "bz-on:blur": "_focused = false; _commitDraft(true)",
            # Key filters inlined : the V3 ``bz-on`` directive carries no
            # ``.arrow-up`` / ``.prevent`` modifier grammar.
            "bz-on:keydown": (
                "if ($event.key === 'ArrowUp') { "
                "$event.preventDefault(); _nudge(_step); } "
                "else if ($event.key === 'ArrowDown') { "
                "$event.preventDefault(); _nudge(-_step); } "
                "else if ($event.key === 'PageUp') { "
                "$event.preventDefault(); _nudge(_step * 10); } "
                "else if ($event.key === 'PageDown') { "
                "$event.preventDefault(); _nudge(-_step * 10); }"
            ),
        }
        if wheel_on:
            # ``preventDefault`` so the page doesn't scroll while the
            # user is wheel-tweaking the value. Only when focused —
            # we don't want the page-scroll to bump unrelated number
            # inputs.
            input_attrs["bz-on:wheel"] = (
                "if (_focused) { $event.preventDefault(); "
                "_nudge($event.deltaY < 0 ? _step : -_step); }"
            )
        if placeholder:
            input_attrs["placeholder"] = placeholder
        if disabled:
            input_attrs["disabled"] = True
            carrier_attrs["disabled"] = True
        if required:
            input_attrs["required"] = True
        # Combine (don't overwrite) when a user-relocated client-string
        # handler targets the SAME event as the component's own internal
        # wiring. A blind ``dict.update`` here would silently destroy
        # ``_commitDraft(true)`` on ``on_blur=`` (clamp/snap/commit lost —
        # ``_emitChange`` never fires either, so ``on_change=`` goes dead
        # too) and the draft-reset on ``on_focus=``. Internal logic runs
        # FIRST so the committed state is consistent before the caller's
        # expression sees it. Server callables never collide here — they
        # route through ``hx-*``/``data-bz-sig`` (SERVER_ACTION_ATTRS),
        # never a ``bz-on:<event>`` key.
        for ev_attr in ("bz-on:focus", "bz-on:blur"):
            if ev_attr in relocated_to_input and ev_attr in input_attrs:
                relocated_to_input[ev_attr] = (
                    f"{input_attrs[ev_attr]}; {relocated_to_input[ev_attr]}"
                )
        input_attrs.update(relocated_to_input)

        # Reactive disabled : land the binding on the inner input.
        # The base ``emit_attrs`` already lands ``bz-attr:disabled``
        # on the wrapper, but the +/- buttons + native ``<input>`` are
        # what the disabled attribute actually acts on. Forward to the
        # carrier — ``forward_binding`` also handles ClientExpression
        # transparently (it's a ClientBinding subclass).
        self.forward_binding("disabled", input_attrs)
        self.forward_binding("disabled", carrier_attrs)

        input_el = Element(
            tag="input", attrs=input_attrs, children=(),
        )
        # The value carrier: « 2.5 » whatever the field shows. It also
        # captures itself as ``_carrier``, from which ``_emitChange``
        # dispatches ``bzchange`` — the scope methods run bound to the
        # proxy, with no ``$el`` in reach.
        # ``dispatch=None``: the ``change`` is the scope's — ``_emitChange``
        # sends ``bzchange`` once the value is committed, never a raw draft.
        carrier_attrs.update({
            **hidden_carrier_attrs(
                "_canonical()",
                initial="" if initial_value is None else _canonical(initial_value),
                ref="bzcarrier",
                dispatch=None,
            ),
            "bz-init": "_carrier = $el",
        })
        if name:
            carrier_attrs["name"] = name
        carrier_el = Element(tag="input", attrs=carrier_attrs, children=())

        # ── Stepper buttons ─────────────────────────────────────────
        stepper_class = slots.get("stepper", "")
        chevron_up = self._render_chevron("chevron-up")
        chevron_down = self._render_chevron("chevron-down")
        up_btn = Element(
            tag="button",
            attrs={
                "type": "button",
                "class": stepper_class,
                "tabindex": "-1",
                "aria-label": text("number_input.increment"),
                **self._stepper_disabled("_atMax()"),
                "bz-on:click": "_nudge(_step)",
            },
            children=(chevron_up,),
        )
        down_btn = Element(
            tag="button",
            attrs={
                "type": "button",
                "class": stepper_class,
                "tabindex": "-1",
                "aria-label": text("number_input.decrement"),
                **self._stepper_disabled("_atMin()"),
                "bz-on:click": "_nudge(-_step)",
            },
            children=(chevron_down,),
        )
        steppers = Element(
            tag="div",
            attrs={"class": slots.get("steppers", "")},
            children=(up_btn, down_btn),
        )

        # ── Shell (border + focus ring around input + steppers) ────
        shell_class = self.compose_class("shell")
        shell = Element(
            tag="div",
            attrs={"class": shell_class},
            children=(input_el, steppers),
        )

        # ── bz-data ─────────────────────────────────────────────────
        # The method bodies live ONCE in ``$bz.numberInput.scope``
        # (``number_input.js``). Besides the value, three client
        # buffers: ``_draft`` (the raw text while typing, so ``"-"`` or
        # ``"1."`` are not clamped mid-keystroke), ``_focused`` (shows the
        # draft while typing, the formatted value once blurred) and
        # ``_carrier`` (the ``<input>``, captured at ``bz-init`` so a
        # scope method can dispatch ``change``). ⚠️ Never re-seeded:
        # that would overwrite the typing in progress at every
        # neighbouring swap. The bounds, on the contrary, are server
        # config. A bound ``_read`` maps the empty store value to
        # ``null`` and coerces the rest to a number.
        bz_data = scope_literal(
            "$bz.numberInput.scope",
            cell="value",
            initial="null" if initial_value is None else json.dumps(float(initial_value)),
            binding_path=value_expr if value_binding is not None else None,
            server_synced=self._value_server_backed(),
            bound_read="v == null || v === '' ? null : Number(v)",
            fields={
                "_draft": "''" if initial_value is None else json.dumps(str(initial_value)),
                "_focused": "false",
                "_carrier": "null",
                "_precCache": "undefined",
            },
            config={"_min": min_js, "_max": max_js, "_step": step_js},
        )

        # ── Root ────────────────────────────────────────────────────
        root_attrs["class"] = slots.get("root", "")
        root_attrs["bz-data"] = bz_data
        # Imperative listeners. These live on a directive, so ``$refs``
        # / ``$nextTick`` ARE in reach — but the scope methods they call
        # do the change-firing through ``_emitChange`` / ``this._carrier``
        # uniformly, so we just delegate.
        root_attrs["bz-on:bz-set"] = (
            "_setValue($event.detail.value)"
        )
        root_attrs["bz-on:bz-step"] = (
            "_nudge(_step * Number($event.detail.value))"
        )

        children: list[Node] = [carrier_el, shell]
        return Element(
            tag=self._tag, attrs=root_attrs, children=tuple(children),
        )

    # ── Helpers ────────────────────────────────────────────────────────

    def _stepper_disabled(self, at_limit: str) -> dict[str, Any]:
        """The ``disabled`` of a stepper: off at its limit, and whenever
        the field is off. A literal ``disabled=True`` keeps ``bz-attr``
        away: it would write ``_atMax()`` over the attribute."""
        attrs: dict[str, Any] = {}
        disabled = bool(self._reactive_values.get("disabled"))
        if disabled:
            attrs["disabled"] = True
        binding = self._binding_metadata.get("disabled")
        if binding is not None:
            attrs["bz-attr:disabled"] = f"({self.path_of(binding)}) || {at_limit}"
        elif not disabled:
            attrs["bz-attr:disabled"] = at_limit
        return attrs

    def _render_chevron(self, name: str) -> Element:
        """A stepper button's glyph, dressed by the ``chevron`` slot.

        Applying it is the theme's contract: an override
        ``Theme(components={"number_input": {"slots": {"chevron": …}}})``
        lands here. The default ``shrink-0`` changes nothing visually, it
        ALREADY comes from Icon's root slot.
        """
        icon = Icon(name, size="xs")
        Component._detach_from_parent(icon)
        return Component.with_slot_class(
            icon.render(),
            self._resolved_theme().get("slots", {}).get("chevron", ""),
            addition=self._slot_addition("chevron"),
        )


def _canonical(value: float) -> str:
    """A number as the browser's ``String(n)`` writes it — « 2.5 », « 3 »:
    the hidden carrier's first value, before the runtime takes over."""
    text = repr(float(value))
    return text[:-2] if text.endswith(".0") else text


__all__ = ["NumberInput"]
