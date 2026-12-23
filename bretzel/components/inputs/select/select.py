"""``Select`` — custom popover-based combobox.

Replaces the native ``<select>`` with a fully-styled trigger +
dropdown panel — same visual identity as the rest of the design
system, full control over option rendering, easier path to future
search / multi-select / custom item layout.

API surface stays identical to a native select :

- ``options`` — list of strings, ``(value, label)`` tuples, or
  dicts ``{"value": ..., "label": ..., "disabled": ...}``
- ``value`` — literal, server-resolved, or ClientBinding (universal
  reactive contract). The displayed label tracks the value via a
  baked value→label map evaluated client-side ; the binding's
  ``set(...)`` is used internally to write back when an option is
  picked.
- ``placeholder`` — shown muted when no value is set
- ``name`` — when present, a hidden ``<input type="hidden">`` rides
  the binding so the value reaches the server on form submit
- ``disabled`` / ``required`` / ``size`` / ``color`` — conventional

Keyboard a11y :
- Tab focuses the trigger
- Space / Enter / ArrowDown opens the panel
- ArrowUp / ArrowDown move the highlight
- Enter on a highlighted option selects + closes
- Escape closes without changing the value
- Click-outside closes

Runtime notes :

- ``scope.absorb`` **invokes** ``decl[key]`` at registration, so any
  ``get foo() {…}`` freezes to a constant — every scope getter is a
  flat method (``_isPicked()``, ``_value()``) called from the
  markup.
- ``bz-on`` carries no modifier grammar, so per-key handlers collapse
  into one ``bz-on:keydown`` with ``$event.key`` guards and inlined
  ``preventDefault()`` / ``stopPropagation()``.
- The anchored panel rides the shared overlay wiring
  (``anchored_panel_effect`` + ``dispatch_root_effect`` +
  ``anchored_dismiss_init``), with the open/close/toggle receivers of
  ``imperative_listeners``. The value-bearing surface (``bz-set``) is
  wired directly.
- Scope methods can't reach ``$refs`` / ``$el``, so pick/set just
  ``_write`` the value ; the SINGLE change dispatcher is a
  ``_change_emit_effect`` on the hidden input (a hidden input fires no
  native ``change``), which dispatches from ``$el`` whenever the value
  mutates. An unbound select does NOT emit ``_serverSync`` so a server
  re-render never re-adopts its value and fires a phantom ``change``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    reactive_prop,
    stamp_display_none,
)
from bretzel.components.base.field_wiring import change_emit_effect as _change_emit_effect
from bretzel.components.base.field_wiring import relocate_aria, relocate_handlers
from bretzel.components.base.focus import FocusCommands
from bretzel.components.base.overlay_wiring import (
    anchored_dismiss_init,
    anchored_panel,
    dispatch_root_effect,
    imperative_listeners,
    install_open_close_toggle,
)
from bretzel.components.base.scope_wiring import bool_attr, lock_attrs, scope_literal
from bretzel.components.base.theme_values import theme_context
from bretzel.components.feedback.badge.theme import BADGE_THEME
from bretzel.components.inputs._picker import (
    build_footer_bar,
    build_header_bar,
    has_picks,
    normalise_option,
    option_body,
    option_check,
    option_classes,
    render_x_icon,
)
from bretzel.components.inputs._wiring import ChoiceCommands, ghost_frame
from bretzel.components.inputs.select.theme import SELECT_THEME
from bretzel.components.primitives.icon import Icon
from bretzel.core.tree import Element, Node
from bretzel.core.tree import TextNode as TextNode
from bretzel.render import text
from bretzel.state.scopes.client import ClientAction
from bretzel.state.types import wire_text, wire_texts


class Select(ChoiceCommands, FocusCommands, Component):
    """A drop-down list to pick one option, or several.

    Args:
        options: The choices: strings, ``(value, label)`` pairs, or dicts
            with ``value``, ``label`` and ``disabled``. With none, the
            field is greyed out.
        render: Draws each option yourself: a function taking
            ``(value, label)`` that returns a component, shown in the list
            and in the closed field.
        value: The picked value, or a list of them with ``multiple=True``.
            Given a state field, each pick writes into it, with no handler
            needed.
        name: The field name the pick is sent under; without it, the name
            of the state field given to ``value=``.
        placeholder: The grey text shown in the field while nothing is
            picked.
        multiple: Lets the user pick several options; ``value`` is then a
            list, and the list stays open between picks.
        bulk_actions: With ``multiple=True``, adds a bar under the options
            with a count and *Select all* / *Clear* buttons.
        required: Announces the field as required to screen readers only;
            the form is still sent with nothing picked.
    """

    THEME: ClassVar[dict[str, Any]] = SELECT_THEME
    THEME_KEY: ClassVar[str] = "select"
    #: It is the COMPONENT that owns the loop: it iterates ``options=``
    #: and renders one ``<button role="option">`` per entry, on the
    #: SERVER side. The author does not write that loop, so they have
    #: nowhere to put their markup — hence ``render=``, their only entry
    #: point.
    #:
    #: ⚠️ Not ``"client"``: a JS filter, as on the combobox, is a
    #: ``bz-show``, it HIDES already rendered buttons and creates none.
    #: The distinction reads in one word of vocabulary — ``bz-for`` clones
    #: (that is ``file_upload``), ``bz-show`` hides.
    #: Cf. ``Component.COLLECTION_OWNER``.
    COLLECTION_OWNER: ClassVar[str | None] = "component"
    IS_CONTAINER: ClassVar[bool] = False
    # Curated reactive surface — selected value + lock flag.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value", "disabled")
    #: ``open`` / ``close`` / ``toggle``: Select is an anchored panel
    #: carrying a value — like the six pickers and like Combobox — and
    #: the shape is UNIFORM: same nature, same surface.
    IMPERATIVE: ClassVar[tuple[str, ...]] = (
        "open", "close", "toggle",
        "set", "clear", "focus", "blur",
        "select_all", "deselect_all",
    )
    # Where ``autofocus=`` / ``.focus()`` land: the trigger, single (``<button>``) or multiple (``<div tabindex=0>``).
    FOCUS_TARGET: ClassVar[tuple[str, ...] | None] = ("[role=combobox]",)
    # ``disabled`` is forwarded in ``render()`` onto the trigger, whose shape
    # picks the attribute: the real ``disabled`` on the single ``<button>``,
    # ``aria-disabled`` on the multi ``<div>`` (a ``<div>`` ignores ``disabled``).
    EVENTS: ClassVar[tuple[str, ...]] = (
        "change", "focus", "blur",
    )

    name: str | None = reactive_prop(default=None, emit_attr=False)
    value: Any = reactive_prop(default=None, emit_attr=False, writes=True, names_field=True)
    placeholder: str | None = reactive_prop(default=None, emit_attr=False)
    multiple: bool = reactive_prop(default=False, emit_attr=False)
    bulk_actions: bool = reactive_prop(default=False, emit_attr=False)
    disabled: bool = reactive_prop(default=False, emit_attr=False)
    required: bool = reactive_prop(default=False, emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    #: The look of the field, the words of ``ui.button``: ``surface`` (the
    #: default) is the framed field; ``ghost`` has neither background nor
    #: frame — the container around it structures the screen (the lines
    #: of a mail) — and its focus ring only for a keyboard user
    #: (``data-bz-keyboard`` on ``<html>``, set by ``helpers.js``).
    variant: str = reactive_prop(default="surface", emit_attr=False,
                                 steps=("surface", "ghost"))

    def __init__(
        self,
        options: Iterable[Any] = (),
        *,
        render: Callable[[Any, Any], Any] | None = None,
        value: Any = None,
        name: str | None = None,
        placeholder: str | None = None,
        multiple: bool | None = None,
        bulk_actions: bool | None = None,
        disabled: bool | None = None,
        required: bool | None = None,
        color: str | None = None,
        size: str | None = None,
        variant: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_focus: Callable[..., Any] | ClientAction | list[Any] | None = None,
        on_blur: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            name=name, value=value, placeholder=placeholder,
            multiple=multiple, bulk_actions=bulk_actions,
            disabled=disabled, required=required,
            color=color, size=size, variant=variant,
            on_change=on_change,
            on_focus=on_focus,
            on_blur=on_blur,
            **kwargs,
        )
        self._options = list(options)
        self._render = render
        # AFTER `super().__init__`: the installer reads `_binding_metadata`.
        install_open_close_toggle(self)

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        _theme, slots, _sizes, _size_key, _color = theme_context(self)
        placeholder = self._reactive_values.get("placeholder")
        disabled = bool(self._reactive_values.get("disabled"))
        required = bool(self._reactive_values.get("required"))
        is_multi = bool(self._reactive_values.get("multiple"))
        bulk_actions = bool(self._reactive_values.get("bulk_actions"))
        # The row's settings (glyph tokens); its classes reach the slots
        # through ``compose_class``.
        size_map = self._size_row() or {}

        # ── Resolve value : literal vs binding ───────────────────────
        # The binding lives in ``_binding_metadata`` ; ``_reactive_values``
        # holds the raw initial value for SSR fallback.
        value_binding = self._binding_metadata.get("value")

        # Form-data name : explicit ``name=`` wins ; otherwise derive
        # from the bound field via autoname. Two sources, in priority
        # order :
        # 1. ClientBinding's ``field_name`` (live client-state mirror).
        # 2. Server-state scalar stamp on the raw value (the value is
        #    a ``_BoundStr`` / ``_BoundInt`` carrying ``field_name``).
        # Skipped when both are absent — the select then doesn't ride
        # the form.
        derived_name = self._derive_field_name()  # reused by value_server_backed below
        name = self._reactive_values.get("name") or derived_name
        # The path the trigger reads and the option click writes: the
        # full ``$bz.state.<path>`` when bound, the local scope field
        # otherwise.
        value_expr = (
            value_binding.binding_path() if value_binding is not None else "value"
        )

        initial_value = self._reactive_values.get("value")
        # ``_serverSync`` re-adopts ``value`` from the server on a
        # @refreshable swap — desirable ONLY when the value is backed by
        # SERVER state (``value=server_state.field``, a stamp carrying a
        # ``field_name``) : there the server is authoritative, a
        # re-render should win (cf. traps.md § "Une config serveur se
        # re-sème aussi quand la valeur est liée"). For
        # an UNBOUND select (no ``value=``, or a plain literal) the value
        # is purely client-side ; re-adopting the static SSR initial on
        # every swap would WIPE the user's pick whenever an unrelated
        # handler refreshes the surrounding section. Gate on the stamp so
        # the client keeps its pick. (Binding mode never lists the value
        # in ``_serverSync`` — it lives in ``$bz._store``, patched by the
        # envelope.)
        # ⚠️ NOT ``derived_name``: the autoname answers "where does my
        # HTML name= come from", not "where does my value come from".
        # Borrowing it lost the ``[state.field]`` case (a multi fed by a
        # scalar server pick) and coupled the server-sync to form
        # naming.
        value_server_backed = self._value_server_backed("value")

        # ── Normalise options + build the value→label map ────────────
        normalised: list[tuple[Any, Any, bool]] = [
            normalise_option(opt) for opt in self._options
        ]
        # No options → nothing to pick : auto-disable so the trigger
        # reads as inert (dimmed + not-allowed cursor, can't open an
        # empty panel) instead of a normal-looking control.
        if not normalised:
            disabled = True
        # Map keys must be strings for the JS lookup ; the binding
        # value will get coerced to string for the lookup as well.
        value_label_map = {wire_text(v): str(label) for v, label, _ in normalised}

        # ── Trigger button ───────────────────────────────────────────
        trigger_class = ghost_frame(self, self.compose_class("trigger"))

        # The label inside the trigger : reactive lookup through
        # ``_labelOf``, the scope method that reads the baked ``_labels``
        # map. ``bz-text`` so the label updates whenever the bound value
        # changes (or the placeholder shows when nothing is picked).
        #
        # ⚠️ The two expressions below call that method and do not inline
        # the map, which would repeat the same table in a single component.
        labels_js = json.dumps(value_label_map, ensure_ascii=False)
        ph_js = json.dumps(placeholder or "", ensure_ascii=False)
        label_bz_text = f"_labelOf({value_expr}) || {ph_js}"
        # Placeholder modifier flips on whenever the lookup misses.
        placeholder_class = slots.get("placeholder", "")
        label_class = slots.get("label", "")
        label_bind_class = (
            f"!_labelOf({value_expr}) ? '{placeholder_class}' : ''"
        )

        def picked_bodies(shown_js: str, initial: Any, wrapper: str) -> list[Element]:
            """The trigger's display of a pick when ``render=`` draws it.

            The panel shows the rendered option (a colour's dot, a
            person's avatar), and the closed field must too, or the
            very thing ``render=`` is asked to draw goes missing once
            picked. The value is only
            known client-side, so every option's body is rendered once
            here and ``bz-show`` keeps the picked one. ``shown_js`` maps an
            option's value (a JS literal) to "is this the one displayed".
            No ``bz-for``: a server node after a template can be recycled
            into a row (traps.md § "Un morph peut recycler une ligne de
            `bz-for`").
            """
            bodies: list[Element] = []
            for opt_value, opt_label, _ in normalised:
                body_attrs: dict[str, Any] = {
                    "class": wrapper,
                    "bz-show": shown_js.format(json.dumps(wire_text(opt_value))),
                }
                if initial is None or wire_text(initial) != wire_text(opt_value):
                    stamp_display_none(body_attrs)
                bodies.append(Element(
                    tag="span", attrs=body_attrs,
                    children=option_body(self._render, opt_value, opt_label),
                ))
            return bodies

        chevron = Icon(
            "chevron-down", size=size_map.get("chevron_size", "sm"),
        )
        # ``with_slot_class``: clone a rendered child to PREPEND the
        # slot's class to it, without overwriting the one it composed for
        # itself. The rotation is in the slot (``in-aria-expanded:``), not
        # in a ``bz-class``.
        chevron_render = Component.with_slot_class(
            Component.render_detached(chevron),
            slots.get("chevron", ""),
            addition=self._slot_addition("chevron"),
        )

        # ── Resolve event relocations BEFORE building trigger / hidden.
        #
        # The root is a wrapper ``<div>`` that has neither focus nor a
        # native ``change`` event ; without re-attaching listeners to
        # the right child element, focus/blur silently never fire and
        # change reads off an element with no value.
        #
        # Two destinations, two flavours each :
        # - Server callable  : the native HTMX action set (``hx-post`` +
        #   ``hx-trigger`` + …) emitted on the root by ``emit_attrs``.
        # - Client string    : ``bz-on:<event>="<expr>"``.
        # - Change           → hidden input (with ``name`` so the
        #   dispatcher serialises ``name=value`` into form data).
        # - Focus / Blur     → trigger (the only focusable element).
        root_attrs = self.emit_attrs()
        relocated_to_hidden: dict[str, Any] = {}
        relocated_to_trigger: dict[str, Any] = {}
        relocate_handlers(root_attrs, {
            "change": relocated_to_hidden,
            "focus": relocated_to_trigger,
            "blur": relocated_to_trigger,
        })
        # Name, description and validity name the FOCUSABLE element: on
        # the wrapper ``<div>`` a screen reader never reads them.
        relocate_aria(root_attrs, relocated_to_trigger)

        # Common keyboard handler — Enter picks/toggles depending on
        # mode ; ArrowDown/Up navigate, Space opens. Escape is the
        # ``escapeKey`` round's (``anchored_dismiss_init``), as for every overlay.
        # ``bz-on`` has no modifier grammar, so every per-key handler is
        # fused into ONE ``bz-on:keydown`` with explicit ``$event.key``
        # guards + inlined ``preventDefault()``. Reused for both single
        # (button) and multi (div) triggers — same keyboard contract.
        # ``_enterPick`` / ``_step`` live in ``$bz.select`` and skip the
        # disabled options (``_disabled``), like the mouse does.
        enter_action = (
            "if (open && _highlight >= 0) { _enterPick(); } "
            "else { open = true; _highlightFromValue(); }"
        )
        keydown_handler = (
            "const k = $event.key; "
            "if (k === ' ' || k === 'Spacebar') { "
            "$event.preventDefault(); "
            "open = true; _highlightFromValue(); } "
            "else if (k === 'Enter') { "
            f"$event.preventDefault(); {enter_action} }} "
            "else if (k === 'ArrowDown') { "
            "$event.preventDefault(); "
            "if (!open) { open = true; _highlightFromValue(); } "
            "else { _step(1); } } "
            "else if (k === 'ArrowUp') { "
            "$event.preventDefault(); "
            "if (open) { _step(-1); } }"
        )
        common_trigger_attrs: dict[str, Any] = {
            "class": trigger_class,
            "role": "combobox",
            "aria-haspopup": "listbox",
            "bz-attr:aria-expanded": bool_attr("open"),
            "bz-ref": "bztrigger",
            "bz-on:click": "open = !open",
            "bz-on:keydown": keydown_handler,
            **relocated_to_trigger,
        }
        if required:
            common_trigger_attrs["aria-required"] = "true"

        # Reactive disabled : land the binding on the actual trigger
        # element (button or div). The base ``emit_attrs`` lands the
        # directive on the root wrapper which is just a layout div
        # with no DOM effect.
        #
        # The multi-trigger is a ``<div>`` (``disabled`` is not a valid
        # attribute there) so we forward as ``aria-disabled`` instead ;
        # the single trigger is a ``<button>`` and takes the real
        # ``disabled``. Both forwardings go through the same primitive —
        # ``forward_binding`` handles ClientBinding transparently.
        if is_multi:
            # Multi trigger : <div> hosting pills + clear + chevron.
            # tabindex="0" makes the div focusable so the keyboard
            # handlers work. Nested <button>s (pill × + clear ×) are
            # valid because the trigger is a div, not a button.
            trigger_attrs: dict[str, Any] = {
                **common_trigger_attrs,
                "tabindex": "0",
            }
            if disabled:
                # No ``disabled`` attr on a div: out of the tab order, and
                # the runtime refuses the click under ``aria-disabled``.
                trigger_attrs["tabindex"] = "-1"
                trigger_attrs["aria-disabled"] = "true"
            bound = self._binding_metadata.get("disabled")
            if bound is not None:
                trigger_attrs.update(lock_attrs(self.path_of(bound), unlocked="'0'"))

            # One line, whatever the number of picks: "Alice Martin +3".
            # The first pick as plain text, then the count — the trigger
            # keeps its height in a toolbar. The removable pills are in
            # the panel's header bar; the trigger's own × clears all.
            n_picked = (len(initial_value)
                        if isinstance(initial_value, (list, tuple, set)) else 0)
            first_pick: list[Element] = [Element(
                tag="template",
                attrs={"bz-for": "v in _picked().slice(0, 1) :key=v"},
                children=(Element(
                    tag="span",
                    attrs={"class": slots.get("pills_first", ""),
                           "bz-text": "_labelOf(v) || v"},
                    children=(),
                ),),
            )]
            if self._render is not None:
                first_pick = picked_bodies(
                    "String(_picked()[0]) === {}",
                    next(iter(initial_value)) if n_picked else None,
                    slots.get("pills_first", ""),
                )
            more_attrs: dict[str, Any] = {
                "class": slots.get("pills_more", ""),
                "bz-show": "_picked().length > 1",
                "bz-text": "'+' + (_picked().length - 1)",
                "bz-attr:title": (
                    "_picked().slice(1).map(v => _labelOf(v) || v).join(', ')"
                ),
            }
            if n_picked <= 1:
                stamp_display_none(more_attrs)
            more_span = Element(
                tag="span",
                attrs=more_attrs,
                children=(TextNode(f"+{n_picked - 1}"),) if n_picked > 1 else (),
            )
            placeholder_span_attrs: dict[str, Any] = {
                "class": (
                    f"{label_class} {slots.get('placeholder', '')}"
                ).strip(),
                "bz-show": "!_hasPicked()",
            }
            # FOUC pre-stamp : hide unless there are no picks at SSR.
            if has_picks(initial_value, is_multi=True):
                stamp_display_none(placeholder_span_attrs)
            placeholder_span = Element(
                tag="span",
                attrs=placeholder_span_attrs,
                children=(TextNode(placeholder or ""),),
            )
            pills_row = Element(
                tag="div",
                attrs={"class": slots.get("pills_row", "")},
                children=(*first_pick, more_span, placeholder_span),
            )
            clear_attrs: dict[str, Any] = {
                "type": "button",
                "class": slots.get("clear", ""),
                "aria-label": text("select.clear"),
                "tabindex": "-1",
                "bz-on:click": "$event.stopPropagation(); _clearAll()",
                "bz-show": "_hasPicked()",
            }
            if not has_picks(initial_value, is_multi=True):
                stamp_display_none(clear_attrs)
            clear_btn = Element(
                tag="button",
                attrs=clear_attrs,
                children=(
                    render_x_icon(
                        size_map.get("clear_icon_size", "xs"),
                    ),
                ),
            )
            trigger_button = Element(
                tag="div",
                attrs=trigger_attrs,
                children=(pills_row, clear_btn, chevron_render),
            )
        else:
            # Single trigger : original <button> with label span. The
            # button keeps the ``bz-ref="bztrigger"`` floating anchor
            # (from ``common_trigger_attrs``) — an element has a single
            # ``bz-ref``, so the disabled binding can't ride a second
            # ``bzSingleTrigger`` ref. We forward it explicitly onto the
            # button instead (mirroring the multi branch's
            # ``aria-disabled`` forward), landing ``bz-attr:disabled``
            # where it actually disables the control. The static
            # ``disabled`` HTML attr below stamps the SSR snapshot so
            # the lock paints before the runtime boots.
            trigger_attrs = {
                "type": "button",
                **common_trigger_attrs,
            }
            if disabled:
                trigger_attrs["disabled"] = True
            self.forward_binding("disabled", trigger_attrs)
            label_attrs: dict[str, Any] = {
                "class": label_class,
                # MERGE the placeholder modifier onto the static label
                # class (bz-class, not bz-attr:class which would replace
                # it).
                "bz-class": label_bind_class,
                "bz-text": label_bz_text,
            }
            label_children: tuple[Node, ...] = ()
            if self._render is not None:
                # ``bz-text`` would overwrite the bodies: the placeholder
                # becomes a branch of its own.
                del label_attrs["bz-text"]
                placeholder_attrs: dict[str, Any] = {
                    "bz-show": f"!_labelOf({value_expr})",
                }
                # The lookup, as the runtime does it: an option may be
                # ``""`` (« Du calendrier »), a pick all the same.
                if initial_value is not None and wire_text(initial_value) in value_label_map:
                    stamp_display_none(placeholder_attrs)
                label_children = (
                    Element(tag="span", attrs=placeholder_attrs,
                            children=(TextNode(placeholder or ""),)),
                    *picked_bodies("_isPicked({})", initial_value, "contents"),
                )
            trigger_button = Element(
                tag="button",
                attrs=trigger_attrs,
                children=(
                    Element(tag="span", attrs=label_attrs, children=label_children),
                    chevron_render,
                ),
            )

        # ── Option panel ─────────────────────────────────────────────
        option_class_base = option_classes(
            self, is_multi=is_multi,
        )
        option_active_cls = self.compose_class("option_active")
        option_selected_cls = self.compose_class("option_selected")

        picks = wire_texts(initial_value) if is_multi else []
        option_nodes: list[Any] = []
        for index, (opt_value, opt_label, opt_disabled) in enumerate(
            normalised
        ):
            opt_v_js = json.dumps(wire_text(opt_value))
            # Per-option click :
            # - single mode → ``_pick(v)`` (sets value, closes panel)
            # - multi mode  → ``_togglePick(v)`` (flips array
            #   membership, panel stays open for further picks)
            # Both just ``_write`` the value ; the hidden input's
            # ``_change_emit_effect`` observes the mutation and fires the
            # ``change`` (+ relocated hx-post). No dispatch in the click
            # handler itself.
            click_action = (
                f"_togglePick({opt_v_js})"
                if is_multi
                else f"_pick({opt_v_js})"
            )
            # "Selected" state : single mode = scalar match ; multi
            # mode = array membership. Use ``_isPicked()`` which
            # branches internally based on mode (defined in bz-data).
            opt_attrs: dict[str, Any] = {
                "type": "button",
                "role": "option",
                # Out of the Tab order: the arrows move among the options,
                # Tab leaves the field (ARIA listbox).
                "tabindex": "-1",
                # The form-data value the option represents — distinct
                # from the user-facing label. Audit probes and any
                # external automation tooling (visual regression
                # harnesses, accessibility scanners) need the value
                # without parsing the click handler. Standard ARIA
                # listbox pattern.
                "data-bz-value": wire_text(opt_value),
                "class": option_class_base,
                # Two sources of "active" : keyboard highlight or
                # mouse hover. Selected = via _isPicked (mode-aware).
                # ``bz-class`` accepts the array natively AND merges it
                # onto the static ``option_class_base`` — ``bz-attr:class``
                # would stringify the array (→ "active,selected") and
                # wipe the base classes.
                "bz-class": (
                    f"[(_highlight === {index}) "
                    f"? '{option_active_cls}' : '', "
                    f"_isPicked({opt_v_js}) "
                    f"? '{option_selected_cls}' : '']"
                ),
                "bz-attr:aria-selected": (
                    bool_attr(f"_isPicked({opt_v_js})")
                ),
                "bz-on:click": click_action,
                "bz-on:mouseenter": f"_highlight = {index}",
            }
            if opt_disabled:
                opt_attrs["disabled"] = True
            # Multi: the tick on the right. Exact mirror of Combobox —
            # both themes promise to read as a family, and it is the
            # affordance that says "picked" when the accent alone can no
            # longer be told from the hover.
            opt_children: tuple[Any, ...] = option_body(self._render,
                opt_value, opt_label
            )
            if is_multi:
                opt_children += (option_check(
                    self,
                    picked_js=f"_isPicked({opt_v_js})",
                    initially_picked=wire_text(opt_value) in picks,
                ),)
            option_nodes.append(
                Element(
                    tag="button",
                    attrs=opt_attrs,
                    children=opt_children,
                )
            )

        # Panel children, multi mode : the header (the picks as pills,
        # sticky top, hidden while nothing is picked), the options, and
        # with ``bulk_actions`` the footer (counter + Select all / Clear,
        # sticky bottom). Single mode gets no extra chrome.
        panel_children: list[Node] = []
        if is_multi:
            panel_children.append(build_header_bar(
                self,
                badge_theme=self._resolved_theme("badge", BADGE_THEME),
                initial_value=initial_value, is_multi=True,
            ))
        panel_children.extend(option_nodes)
        if is_multi and bulk_actions:
            panel_children.append(self._build_footer_bar(
                normalised=normalised,
                initial_value=picks,
            ))

        # ── Anchored panel ───────────────────────────────────────────
        # ``bz-ref="bzpanel"`` + the shared ``anchored_panel_effect``
        # toggles display + attaches ``$bz.helpers.floating`` against
        # the ``bztrigger`` ref. FOUC pre-stamp keeps it hidden before
        # the runtime boots (the panel is open=false at SSR).
        # ``bottom-end``: the panel's RIGHT edge pins to the trigger's right
        # edge and it grows leftward when an option is wider than the
        # trigger. ``match_width`` keeps it at least as wide as the trigger.
        panel = anchored_panel(
            css=self.compose_class("panel"),
            children=tuple(panel_children),
            placement="bottom-end",
            role="listbox",
            match_width=True,
        )

        # ── Hidden input — form integration + change dispatch target.
        #
        # ``bz-attr:value`` binds to the local ``value`` (literal case)
        # or to the binding path (bound case) so the rendered DOM
        # ``value`` attribute tracks the picked option in real time. The
        # ``_change_emit_effect`` posted here is the change dispatcher.
        #
        # Three gates create the hidden input :
        # 1. Explicit / binding-derived ``name`` — needs form serialisation.
        # 2. Any change handler — needs a dispatch target.
        # 3. Neither — no hidden input emitted (Select renders as
        #    trigger + panel only).
        #
        # When a change handler is wired but no name is derivable
        # (e.g. ``ui.select(opts, on_change=fn)`` with no value-binding),
        # default the hidden input's ``name`` to ``"value"`` so the
        # dispatcher's ``collectFormData`` emits ``value=<picked>`` and
        # the handler signature ``def on_change(value: str)`` receives
        # the picked option without the caller having to wire a name.
        hidden_nodes: list[Any] = []
        has_carrier = bool(name or relocated_to_hidden)
        if has_carrier:
            # Multi mode : the value is a list ; serialise as JSON
            # so the form-data survives one round-trip. Single mode
            # rides the scalar string directly.
            if is_multi:
                initial_str = json.dumps(picks)
                value_directive = (
                    f"JSON.stringify({value_expr} || [])"
                )
            else:
                initial_str = wire_text(initial_value)
                value_directive = f"String({value_expr} ?? '')"
            hidden_attrs: dict[str, Any] = {
                "type": "hidden",
                "bz-ref": "bzhidden",
                "bz-attr:value": value_directive,
                "value": initial_str,
                # A hidden input fires no native ``change`` — this effect
                # dispatches one (from ``$el``, so the relocated htmx
                # listener sees it) whenever the value mutates. It's the
                # Select's SINGLE change dispatcher. It must NOT fire on a
                # SERVER re-adoption : an unbound select dodges that by not
                # listing its value in ``_serverSync`` (cf. ``scope_literal``).
                "bz-effect": _change_emit_effect(value_directive),
            }
            effective_name = name or (
                "value" if relocated_to_hidden else None
            )
            if effective_name:
                hidden_attrs["name"] = str(effective_name)
            # Move the change listener onto this element so the
            # dispatcher reads its name+value at fire time.
            hidden_attrs.update(relocated_to_hidden)
            hidden_nodes.append(
                Element(tag="input", attrs=hidden_attrs, children=())
            )
        # ``compose_class("root", apply_variant_size_modifiers=False)``
        # so the size class lands on the trigger, not on this wrapper.
        root_attrs["class"] = self.compose_class(
            "root", apply_variant_size_modifiers=False,
        )
        options_js = json.dumps(
            [wire_text(v) for v, _, _ in normalised], ensure_ascii=False
        )
        # The values the keyboard and « select all » must skip. The mouse
        # cannot pick them (a ``disabled`` button dispatches no click), but
        # the arrows would walk ``_options`` whole, Enter would pick
        # ``_options[_highlight]`` and ``_selectAll`` would copy the list.
        disabled_js = json.dumps(
            [wire_text(v) for v, _, off in normalised if off], ensure_ascii=False
        )
        # The methods live ONCE in ``$bz.select.single`` / ``.multi``
        # (``select.js``); this instance emits only its data. Single
        # holds a scalar, multi an array (read back through ``_value()``
        # / ``_picked()`` — the factory null-guards a bound ``null`` to
        # ``[]``).
        #
        # ``_options`` / ``_labels`` are server config: a select reloaded
        # from the database at every refresh must not keep its first
        # list, nor the label map that travels with it.
        initial_js = json.dumps(picks if is_multi else wire_text(initial_value))
        bz_data = scope_literal(
            "$bz.select.multi" if is_multi else "$bz.select.single",
            cell="value",
            initial=initial_js,
            binding_path=value_expr if value_binding is not None else None,
            server_synced=value_server_backed,
            fields={"open": "false", "_highlight": "-1"},
            config={"_options": options_js, "_labels": labels_js,
                    "_disabled": disabled_js},
        )
        root_attrs["bz-data"] = bz_data

        # ── Root wiring : open/close dispatch + dismiss + imperative ──
        #
        # - ``dispatch_root_effect`` fires ``open`` / ``close`` events
        #   on transition (no scroll lock — an anchored panel doesn't
        #   trap the page).
        # - ``anchored_dismiss_init`` registers Escape + click-outside
        #   dismiss.
        # The value-bearing imperative surface (``bz-set`` below ;
        # ``.clear()`` sends ``bz-set`` with ``""`` / ``[]``) is wired
        # directly. ``change`` is dispatched by the hidden input's
        # ``_change_emit_effect``, not by a scope method.
        # The open/close/toggle receivers — without them, `.open()` would
        # dispatch an event nobody listens to.
        for _ev, _handler in imperative_listeners("open").items():
            root_attrs.setdefault(_ev, _handler)
        root_attrs["bz-effect"] = dispatch_root_effect("open")
        root_attrs["bz-init"] = anchored_dismiss_init("open")

        # ── Imperative-API listeners ─────────────────────────────────
        #
        # External ``select.set('opt-a')`` / ``.clear()`` dispatch a
        # ``bz-set`` CustomEvent (with ``detail.value`` — ``.clear()``
        # sends ``""`` / ``[]``) on the wrapper ``<div>`` by id. The event bubbles, the
        # wrapper's listener runs inside the bz-data scope and reuses
        # ``_pick(v)`` — the canonical setter that (a) writes the value
        # and (b) closes the dropdown if open. The value write is
        # observed by the hidden input's ``_change_emit_effect``, which
        # fires the change — same contract as the click path.
        #
        # When the binding path is in play, the imperative method writes
        # through the binding directly and these listeners never fire —
        # kept uniform for the no-binding case.
        if is_multi:
            # ``bz-set`` payload : array of values (Combobox uses the
            # same shape). ``_setValue`` does the right thing per mode.
            root_attrs["bz-on:bz-set"] = "_setValue($event.detail.value)"
            root_attrs["bz-on:bz-select-all"] = "_selectAll()"
            root_attrs["bz-on:bz-deselect-all"] = "_clearAll()"
        else:
            root_attrs["bz-on:bz-set"] = (
                "_pick(String($event.detail.value))"
            )

        return Element(
            tag=self._tag,
            attrs=root_attrs,
            children=(*hidden_nodes, trigger_button, panel),
        )

    # ── Helpers ────────────────────────────────────────────────────────

    def _build_footer_bar(
        self,
        *,
        normalised: list[tuple[Any, Any, bool]],
        initial_value: list[str],
    ) -> Element:
        """The shared footer. Select compares against the TOTAL options:
        it has no query, so nothing is ever hidden."""
        return build_footer_bar(
            self,
            total_options=len(normalised),
            initial_value=initial_value,
            usable_values=[wire_text(v) for v, _label, off in normalised if not off],
            select_all=True,
            # « All » is done when every USABLE option is picked.
            select_all_done_js=(
                "_options.every(v => !_usable(v) || _isPicked(v))"
            ),
        )


__all__ = ["Select"]
