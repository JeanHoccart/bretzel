"""``Accordion`` / ``AccordionItem`` — collapsible content panels.

Usage ::

    with ui.accordion(value=state.expanded):       # single, collapsible
        with ui.accordion_item("general", label="General settings"):
            ui.text("…")
        with ui.accordion_item("security", label="Security",
                               icon="shield"):
            ui.text("…")
        with ui.accordion_item("billing", label="Billing",
                               disabled=True):
            ui.text("…")

    with ui.accordion(multiple=True, value=state.expanded_list):
        with ui.accordion_item("a", label="Item A"):
            ui.text("body A")
        with ui.accordion_item("b", label="Item B"):
            ui.text("body B")

Two modes, through ``multiple=``:

- **single** (default) : at most one item open at a time. ``value`` is
  a string (the open item's id, ``""`` when nothing is open).
  ``collapsible=True`` (default) lets the user fully collapse — click
  the open header to close it. ``collapsible=False`` forces always-one-
  open semantics (click-on-self becomes a no-op).
- **multiple** : any subset open. ``value`` is a list of ids.
  ``collapsible`` is ignored (multiple is always free-collapse).

The active state lives client-side in a ``bz-data`` field (literal
mode) or is mirrored to a :class:`ClientBinding` (binding mode).
Headers toggle via local methods that respect the ``multiple`` /
``collapsible`` rules ; each item's body animates open/closed via a
``bz-class`` grid-template-rows swap (``0fr`` ↔ ``1fr``).

Form integration : when ``value`` is a binding, ``AUTONAME_FROM
= "value"`` derives the HTML ``name`` from the field — a hidden
``<input>`` rides the active id (or JSON-serialised list) into form
data, with the server change handler relocated onto it (same idiom as
:class:`Pagination`). A callable ``on_change`` produces ``hx-post`` +
``hx-trigger="change"`` ; a string ``on_change`` produces
``bz-on:change``. Both are relocated off the root ``<div>`` (which has
no ``name`` / ``value``) onto the hidden ``<input>`` so the dispatched
FormData is non-empty (cf. ``traps.md`` § "Un event déclaré doit partir du
bon élément").

Imperative API : ``acc.expand(v)`` / ``collapse(v)`` / ``toggle(v)``
+ ``expand_all()`` / ``collapse_all()``. Write-only ; write-through
binding if one is provided, otherwise DOM dispatch caught by the root's
``bz-on:bz-*`` listeners. See ``imperative-api.md``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import Component, ComponentUsageError, reactive_prop
from bretzel.components.base.arguments import shown
from bretzel.components.base.composition import unwrap_transparent
from bretzel.components.base.field_wiring import (
    activate_keydown,
    hidden_carrier_attrs,
    relocate_handlers,
)
from bretzel.components.base.overlay_wiring import closed_inert
from bretzel.components.base.scope_wiring import bool_attr, scope_literal
from bretzel.components.base.theme_values import theme_context
from bretzel.components.base.universals import finish_render
from bretzel.components.data.accordion.theme import ACCORDION_THEME
from bretzel.components.primitives.icon import Icon
from bretzel.core.tree import Element, Node
from bretzel.core.tree import TextNode as TextNode
from bretzel.state.scopes.client import ClientAction
from bretzel.state.types import wire_text, wire_texts

# The change dispatcher (``change_emit_effect``) runs as a ``bz-effect``
# on the hidden input : it bootstraps quietly (no phantom change on the
# SSR→hydration handoff) then dispatches a bubbling ``change`` on a real
# mutation, so the relocated ``hx-post`` / ``bz-on:change`` listener
# fires with populated FormData.


# ───────────────────────────────────────────────────────────────────────────
# Accordion — root container
# ───────────────────────────────────────────────────────────────────────────


class Accordion(Component):
    """A stack of panels, each opened and closed by a click on its header.

    Args:
        value: The id of the open item, ``""`` when none is; with
            ``multiple=True``, the list of open ids. Bound to a state
            field, it follows the clicks.
        multiple: Lets several items be open at once; ``value`` is then a
            list.
        collapsible: Lets a click on the open item's header close it.
            ``False`` keeps it open; ignored with ``multiple=True``.
        name: The form field that sends the open id (a JSON list with
            ``multiple=True``) to the server. Without it, a ``value=``
            bound to a state field gives the name.
        on_change: What runs when an item opens or closes: a Python
            function on the server, a client action in the browser, or a
            list of them.
    """

    THEME: ClassVar[dict[str, Any]] = ACCORDION_THEME
    THEME_KEY: ClassVar[str] = "accordion"
    #: Draws its children itself: a zone among them is refused
    #: (``base/composition.unwrap_transparent``).
    _COMPOSES_CHILDREN: ClassVar[bool] = True
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value",)
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("expand", "collapse", "toggle", "expand_all", "collapse_all")
    EVENTS: ClassVar[tuple[str, ...]] = ("change",)

    value: Any = reactive_prop(default="", emit_attr=False, writes=True, names_field=True)
    # ``multiple=`` (not ``type="single"|"multiple"``) — unified with
    # Select / Combobox / FileUpload / ToggleGroup.
    multiple: bool = reactive_prop(default=False, emit_attr=False)
    collapsible: bool = reactive_prop(default=True, emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    # The form field's name — as on Tabs, Pagination, Carousel, Stepper:
    # derived from a bound ``value=state.x``, or given for a literal one
    # that a server handler must still read.
    name: str | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        *,
        value: Any = None,
        multiple: bool | None = None,
        collapsible: bool | None = None,
        size: str | None = None,
        color: str | None = None,
        name: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Guard: without it an old ``type="multiple"`` would slip into
        # **kwargs → a dead HTML attribute → a silently single accordion.
        if "type" in kwargs:
            raise ComponentUsageError(
                "Accordion(type='single'|'multiple') has been replaced "
                "by multiple=True|False — the same API as Select / "
                "Combobox / FileUpload / ToggleGroup."
            )
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            value=value,
            multiple=multiple,
            collapsible=collapsible,
            size=size,
            color=color,
            name=name,
            on_change=on_change,
            **kwargs,
        )
        # ── Imperative write-only API ───────────────────────────────
        # Same non-data descriptor trick as Dialog/Drawer/etc. — install
        # the methods as instance attrs so they don't shadow the
        # reactive_prop descriptors at class level. Cf. imperative-api.md.
        self.expand = self._imperative_expand
        self.collapse = self._imperative_collapse
        self.toggle = self._imperative_toggle
        self.expand_all = self._imperative_expand_all
        self.collapse_all = self._imperative_collapse_all

    # ── Imperative API impls ────────────────────────────────────────────

    def _imperative_expand(self, item_value: str) -> str:
        """Open ``item_value``. Write-through binding if any, else DOM
        dispatch — root listener flips the local ``bz-data`` field."""
        binding = self._binding_metadata.get("value")
        is_multiple = bool(self._reactive_values.get("multiple"))
        if binding is not None and not is_multiple:
            # Single + binding : write the new value directly.
            return binding.set(wire_text(item_value))
        # Multiple OR no-binding-single → always go through the DOM
        # dispatch so the bz-data's expand() method does the right
        # list-mutation / write-back-to-binding logic.
        return self._dispatch_command("bz-expand", value=wire_text(item_value))

    def _imperative_collapse(self, item_value: str) -> str:
        # Always the dispatcher, binding or not: knowing whether the
        # item to collapse IS the open one is not decided on the server,
        # only the runtime knows the live value.
        return self._dispatch_command("bz-collapse", value=wire_text(item_value))

    def _imperative_toggle(self, item_value: str) -> str:
        return self._dispatch_command(
            "bz-toggle", value=wire_text(item_value)
        )

    def _imperative_expand_all(self) -> str:
        return self._dispatch_command("bz-expand-all")

    def _imperative_collapse_all(self) -> str:
        return self._dispatch_command("bz-collapse-all")


    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        _theme, slots, _sizes, _size_key, _color = theme_context(self)

        is_multiple = bool(self._reactive_values.get("multiple"))
        collapsible = bool(self._reactive_values.get("collapsible", True))

        size_cfg = self._size_row() or {}

        # ── Resolve binding for ``value`` ────────────────────────────
        value_binding = self._binding_metadata.get("value")
        raw_initial = self._reactive_values.get("value")
        if is_multiple:
            initial_value: Any = wire_texts(raw_initial)
        else:
            initial_value = wire_text(raw_initial)

        # Server-backed values RE-ADOPT on a @refreshable swap via
        # ``_serverSync`` (else absorb keeps the stale client signal) ;
        # local literals don't. Same gate as ToggleGroup.
        value_server_backed = self._value_server_backed("value")

        binding_path = (
            self.path_of(value_binding)
            if value_binding is not None
            else None
        )
        # ``bz-attr:value`` on the hidden input — local field when no
        # binding, full state path otherwise.
        (scope_key,) = self._scope_keys("value")
        hidden_value_expr = binding_path or scope_key

        # ── Walk children, collect AccordionItem ids ─────────────────
        # The ``(item, rewrap)`` pairs: a WRAPPED item — a
        # ``@refreshable`` zone, a ``ui.fragment`` — is not an instance
        # of ``AccordionItem``, so sorting by type would miss it. It would
        # then fall into the "foreign child" branch, whose bare render is
        # a ``<div>`` with the BODY and nothing else: no header, no label,
        # no toggle.
        item_children: list[tuple[AccordionItem, Any]] = []
        passthrough: list[Element] = []
        for raw in self._children:
            child, rewrap = unwrap_transparent(raw, self)
            if isinstance(child, AccordionItem):
                item_children.append((child, rewrap))
            else:
                rendered = self._render_one(raw)
                if rendered is not None and isinstance(rendered, Element):
                    passthrough.append(rendered)

        all_ids = [
            wire_text(item._reactive_values.get("value"))
            for item, _ in item_children
        ]

        # The methods live once in ``$bz.accordion.single`` / ``.multi``
        # (``accordion.js``). Two slabs rather than one parameterised:
        # single carries a STRING, multi an ARRAY — merging them would
        # make every method re-test the type (same reason as Select).
        #
        # ``_allIds`` / ``_collapsible`` are server config: an accordion
        # that gains a panel must not keep its old list of ids
        # (``expand_all`` would forget one).
        config = {"_allIds": json.dumps(all_ids)}
        if not is_multiple:
            # ``collapsible`` only concerns single mode: in multi, every
            # panel always closes.
            config["_collapsible"] = "true" if collapsible else "false"
        bz_data = scope_literal(
            "$bz.accordion.multi" if is_multiple else "$bz.accordion.single",
            cell=scope_key,
            initial=json.dumps(initial_value),
            binding_path=binding_path,
            server_synced=value_server_backed,
            config=config,
        )

        # ── Build item nodes ─────────────────────────────────────────
        # Compose per-item class once — the internal divider (from the
        # ``item`` slot). Header and body take their size through the
        # base composer.
        item_class = slots.get("item", "")
        header_class = self.compose_class("header")
        label_class = slots.get("label", "")
        icon_size = size_cfg.get("icon_size", "sm")
        chevron_size = size_cfg.get("chevron_size", "sm")
        chevron_class = slots.get("chevron", "")
        body_class = slots.get("body", "")
        body_clip_class = slots.get("body_clip", "")
        body_inner_class = self.compose_class("body_inner")

        def _is_initially_open(item_value: str) -> bool:
            if is_multiple:
                return item_value in initial_value
            return item_value == initial_value

        item_nodes: list[Element] = []
        for item, rewrap in item_children:
            item_nodes.append(
                rewrap(item._render_in_accordion(
                    item_class=item_class,
                    header_class=header_class,
                    label_class=label_class,
                    icon_size=icon_size,
                    chevron_class=chevron_class,
                    chevron_size=chevron_size,
                    body_class=body_class,
                    body_clip_class=body_clip_class,
                    body_inner_class=body_inner_class,
                    initially_open=_is_initially_open(
                        wire_text(item._reactive_values.get("value"))
                    ),
                ))
            )

        # ── Hidden input — form integration ──────────────────────────
        # The change handler must ride an element exposing ``name`` +
        # ``value`` so the dispatched FormData is non-empty (the root
        # ``<div>`` has neither — cf. ``traps.md`` § "Un event déclaré doit
        # partir du bon élément"). Pop the handler keys ``emit_attrs``
        # stamped on the root
        # (callable → ``hx-post`` set ; string → ``bz-on:change``) and
        # carry them onto the hidden input below.
        root_attrs = self.emit_attrs()
        relocated_change: dict[str, Any] = {}
        relocate_handlers(root_attrs, {"change": relocated_change})

        name = self._reactive_values.get("name") or self._derive_field_name()

        hidden_node: Element | None = None
        if name or relocated_change:
            # Multi : serialise the array as JSON so it survives one
            # form-data round-trip (server does json.loads on the field).
            if is_multiple:
                hidden_value_initial = json.dumps(initial_value)
                value_directive = (
                    f"JSON.stringify({hidden_value_expr} || [])"
                )
            else:
                hidden_value_initial = initial_value
                value_directive = hidden_value_expr
            hidden_attrs: dict[str, Any] = {
                **hidden_carrier_attrs(value_directive, initial=hidden_value_initial),
                # Reactive change dispatcher — fires ``change`` on the input
                # (where the relocated handler lives) on a real value mutation.
            }
            if name:
                hidden_attrs["name"] = str(name)
            # Drop the relocated handler keys onto the input.
            hidden_attrs.update(relocated_change)
            hidden_node = Element(
                tag="input", attrs=hidden_attrs, children=()
            )

        # ── Assemble the root ────────────────────────────────────────
        root_class = slots.get("root", "")
        # ``overflow-hidden`` stays unconditional : anchored panels are
        # ``position: fixed`` at open time and escape the clip natively.
        # The body-clip animation lives one element deeper, untouched.
        root_attrs["class"] = root_class
        root_attrs["bz-data"] = bz_data
        # Imperative-API listeners — catch DOM commands from external
        # triggers (``acc.expand(v)`` etc.) and call the matching
        # local method. ``$event.detail.value`` carries the item id
        # for value-bearing commands ; ``expandAll`` / ``collapseAll``
        # are payload-less.
        root_attrs["bz-on:bz-expand"] = "expand($event.detail.value)"
        root_attrs["bz-on:bz-collapse"] = "collapse($event.detail.value)"
        root_attrs["bz-on:bz-toggle"] = "toggle($event.detail.value)"
        root_attrs["bz-on:bz-expand-all"] = "expandAll()"
        root_attrs["bz-on:bz-collapse-all"] = "collapseAll()"

        children: list[Node] = list(item_nodes)
        children.extend(passthrough)
        if hidden_node is not None:
            children.append(hidden_node)

        return Element(
            tag=self._tag, attrs=root_attrs, children=tuple(children)
        )


# ───────────────────────────────────────────────────────────────────────────
# AccordionItem — header + body, rendered by its parent Accordion
# ───────────────────────────────────────────────────────────────────────────


def _closed_body_attrs(value_js: str, initially_open: bool, disabled: bool) -> dict[str, Any]:
    """What takes a closed body out of the Tab order: a zero height does not.

    ``hidden="until-found"`` and not the ``inert`` of the overlays: the
    browser's find-in-page skips what is ``inert``, and a closed section
    must stay findable. The browser fires ``beforematch`` on the section it
    is about to reveal, and that opens it. The body stays painted while it
    folds: ``content-visibility``, which the attribute sets, is in the
    theme's transition (slot ``body_clip``).

    A disabled item is not opened by a gesture, and a search is one: it
    takes ``inert``.
    """
    is_open = f"isOpen({value_js})"
    if disabled:
        return closed_inert(is_open, initially_open)
    return {
        "bz-attr:hidden": f"{is_open} ? null : 'until-found'",
        "bz-on:beforematch": f"expand({value_js})",
        **({} if initially_open else {"hidden": "until-found"}),
    }


class AccordionItem(Component):
    """One panel of a ``ui.accordion``: a header, and under it the content
    of its ``with`` block, shown while the panel is open.

    Carries metadata (``value``, ``label``, ``icon``, ``disabled``) +
    a body composed via the ``with`` block. The parent ``Accordion``
    walks its children and calls ``_render_in_accordion`` on each item
    to build the full header + body tree with toggle wiring.

    Standalone ``render()`` falls back to a plain ``<div>`` with the
    body content — no header, no toggle — so a stray ``ui.accordion_item
    (...)`` at page scope doesn't blow up the renderer.

    Args:
        value: The item's id, the one the accordion's ``value`` names
            when the item is open.
        label: The header's text, or a component.
        icon: An icon shown before the label: an icon name or a
            component.
        disabled: Greys out the header, and a click or a key on it no
            longer opens or closes the item.
    """

    #: The element is not the caller's to choose (``tag=`` refused).
    REFUSED_PROPS: ClassVar[dict[str, str]] = {
        "tag": "the accordion draws each item, its header button and its body. Put your element inside the item's `with` block.",
    }

    THEME_KEY: ClassVar[str] = "accordion_item"
    # ``value`` drives expansion ; per-item bindings would mean N
    # bindings instead of one and don't add expressive power.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    NAMED_SLOTS: ClassVar[tuple[str, ...]] = ("icon",)
    ICON_SLOTS: ClassVar[tuple[str, ...]] = ("icon",)

    value: str = reactive_prop(default="", emit_attr=False)
    label: str | Component | None = reactive_prop(default="", emit_attr=False)
    disabled: bool = reactive_prop(default=False, emit_attr=False)

    def __init__(
        self,
        value: str,
        *,
        label: str | Component | None = None,
        icon: str | Component | None = None,
        disabled: bool | None = None,
        **kwargs: Any,
    ) -> None:
        # ``label`` is a ``reactive_prop`` — the base ``Component.__init__``
        # already auto-detaches any Component value landing in a
        # reactive_prop (cf. component.py's generic reactive-props loop),
        # so no manual adopt_slot/detach is needed here.
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            value=value,
            label=label,
            disabled=disabled,
            icon=icon,
            **kwargs,
        )

    # ── Internal render — invoked by Accordion ────────────────────────

    def _render_in_accordion(
        self,
        *,
        item_class: str,
        header_class: str,
        label_class: str,
        icon_size: str,
        chevron_class: str,
        chevron_size: str,
        body_class: str,
        body_clip_class: str,
        body_inner_class: str,
        initially_open: bool,
    ) -> Element:
        item_value = wire_text(self._reactive_values.get("value"))
        # ``shown``: the binding when ``label`` is bound (a displayed
        # content), else the resolved value.
        label_value = shown(self, "label")
        disabled = bool(self._reactive_values.get("disabled"))
        value_js = json.dumps(item_value)

        # Stable id pair for aria-controls / aria-labelledby — the
        # accordion needs them to link the header button to the body
        # region.
        header_id = (
            f"{self.id}_header"
            if self.id
            else f"acc_h_{abs(hash(item_value))}"
        )
        body_id = (
            f"{self.id}_body"
            if self.id
            else f"acc_b_{abs(hash(item_value))}"
        )

        # ── Header — label + chevron, a ``div role="button"`` ────────
        # Not a ``<button>``: a browser takes a press in a button for a
        # click, so its text cannot be selected (Firefox refuses even with
        # ``user-select: text``). A mail's header — « Sophie Marchand
        # <s.marchand@…> » — is text one copies. The role, the focus
        # (``tabindex``), Enter and Space (``activate_keydown``) and
        # ``aria-disabled`` give back what the native button gave.
        header_children: list[Node] = []

        # Optional leading icon. Detach from the auto-attach machinery
        # and render inline so it appears before the label inside the
        # button (vs. floating into the accordion's child list).
        icon = self._slot_components.get("icon")
        if isinstance(icon, Component):
            Component._detach_from_parent(icon)
            header_children.append(icon.render())

        # Label — string, Component (already adopted), or ClientBinding,
        # all through ``emit_text_slot``. The box always exists (an empty
        # label keeps an empty text node). A component gets a ``<div>``: it
        # may be a block, and the theme's slot reads the tag to cut a text
        # on one line and let a component wrap.
        label_text = self.emit_text_slot(label_value)
        header_children.append(Element(
            tag="div" if isinstance(label_value, Component) else "span",
            attrs={"class": label_class},
            children=(label_text if label_text is not None else TextNode(""),),
        ))

        # Chevron — lucide icon rotated by data-open CSS.
        chevron = Icon(
            "chevron-down",
            size=chevron_size,
            classes=chevron_class,
        )
        Component._detach_from_parent(chevron)
        header_children.append(chevron.render())

        header_attrs: dict[str, Any] = {
            "role": "button",
            "id": header_id,
            "class": header_class,
            "aria-controls": body_id,
            # ``.toString()`` keeps these data/aria attrs as the literal
            # strings ``"true"`` / ``"false"`` so ``data-[open=...]``
            # CSS selectors match and bz-attr never drops the attribute
            # on a falsy boolean (cf. ``traps.md`` data-attr stringify).
            "bz-attr:aria-expanded": bool_attr(f"isOpen({value_js})"),
            "bz-attr:data-open": bool_attr(f"isOpen({value_js})"),
        }
        if initially_open:
            # SSR-render the active state so CSS picks it up before
            # the runtime hydrates. Same idiom as Tabs' ``data-selected``.
            header_attrs["data-open"] = "true"
            header_attrs["aria-expanded"] = "true"
        else:
            header_attrs["aria-expanded"] = "false"
        if disabled:
            header_attrs["aria-disabled"] = "true"
        else:
            header_attrs["tabindex"] = "0"
            # A click folds; a drag, a double or a triple click selects
            # (``headerClick``, ``accordion.js``).
            header_attrs["bz-on:click"] = f"headerClick($event, $el, {value_js})"
            header_attrs["bz-on:keydown"] = activate_keydown(f"toggle({value_js});")

        header_button = Element(
            tag="div",
            attrs=header_attrs,
            children=tuple(header_children),
        )

        # ── Body — grid-template-rows trick for height animation ────
        # The wrapper is a 1-col grid whose single row track animates
        # between ``0fr`` (collapsed) and ``1fr`` (expanded) ; the inner
        # ``min-h-0 overflow-hidden`` div inherits that height, so the
        # transition adapts to the real content height, not an arbitrary cap.
        #
        # ⚠️ Both row classes must live EXCLUSIVELY in ``bz-class`` : the
        # handler only manages its own dynamic set and never touches the
        # static ``class=`` (directives.js), so a row class baked into
        # ``class`` would survive forever and clash with the active one.
        # No FOUC : the runtime keeps each ``bz-data`` subtree hidden until
        # its first scan applies the effects (index.js ``bz-ready``).
        # (A ``@refreshable`` morph strips this dynamic class back to the
        # SSR baseline, then the afterSwap rescan re-applies it — the
        # per-BIND managed set in the ``bz-class`` handler makes that
        # re-apply actually happen.)
        body_attrs: dict[str, Any] = {
            "id": body_id,
            "role": "region",
            "aria-labelledby": header_id,
            "class": body_class,
            "bz-class": (
                f"{{ 'grid-rows-[1fr]': isOpen({value_js}), "
                f"'grid-rows-[0fr]': !isOpen({value_js}) }}"
            ),
            "bz-attr:aria-hidden": bool_attr(f"!isOpen({value_js})"),
        }
        if not initially_open:
            body_attrs["aria-hidden"] = "true"

        body_inner = Element(
            tag="div",
            attrs={"class": body_inner_class} if body_inner_class else {},
            children=tuple(self._render_children()),
        )
        # The clipping element must keep ``min-h-0 overflow-hidden`` for
        # the grid-rows animation : without it the children render at full
        # height while the row track shrinks to ``0fr``, breaking the
        # collapse. Anchored overlays escape via ``bz-teleport`` to
        # ``<body>`` instead, so this clip doesn't trap them.
        clip_attrs: dict[str, Any] = {"class": body_clip_class} if body_clip_class else {}
        clip_attrs.update(_closed_body_attrs(value_js, initially_open, disabled))
        body_clip = Element(tag="div", attrs=clip_attrs, children=(body_inner,))
        body = Element(
            tag="div",
            attrs=body_attrs,
            children=(body_clip,),
        )

        # ── Item wrapper ────────────────────────────────────────────
        # The item's ``rounded-box overflow-hidden`` wrapper never clips an
        # anchored panel (those are ``position: fixed`` at open time) ; the
        # body's animation-clip lives one element deeper.
        wrapper_attrs: dict[str, Any] = {"class": item_class}
        # ``finish_render``: the parent draws this child instead of calling
        # its ``render()``, so the two passes of the metaclass wrap
        # (``classes=``, ``style=``, ``slots={"root"}``…) happen here.
        return finish_render(self, Element(
            tag="div",
            attrs=wrapper_attrs,
            children=(header_button, body),
        ))

    # ── Default render — silent fallback outside Accordion ──────────

    def render(self) -> Element:
        # Outside an Accordion the item has no meaningful toggle
        # context — emit a plain div with the body content so the
        # children at least appear. No header, no chevron.
        return Element(
            tag="div",
            attrs={"class": "outline-none"},
            children=tuple(self._render_children()),
        )


__all__ = ["Accordion", "AccordionItem"]
