"""``Tabs`` / ``Tab`` / ``TabPanel`` — switchable content panels.

Usage ::

    with ui.tabs(value=state.tab):
        ui.tab("overview", label="Overview", icon="info")
        ui.tab("settings", label="Settings")
        with ui.tab_panel("overview"):
            ui.text("Overview content")
        with ui.tab_panel("settings"):
            ui.text("Settings content")

**One style, no variants.** Each tab label rides inside a rounded pill
(a badge) ; the active tab tints its pill and draws a 2px coloured
underline under its slot — a Crédit-Agricole style strip. Geometry +
colours all live in :data:`~bretzel.components.navigation.tabs.theme`.
There is NO orientation fork and NO JavaScript sliding indicator : the
active underline is pure CSS driven by the ``data-selected`` attribute.

The active tab id lives client-side in a ``bz-data`` scope field
(literal mode) or is mirrored to a ``ClientBinding`` (binding mode).
Tab clicks flip the field ; every panel's ``bz-show="value === '<id>'"``
toggles visibility without a server round-trip, and every tab's
``bz-attr:data-selected`` flips its active styling.

Form integration : when ``value`` is a binding, ``AUTONAME_FROM
= "value"`` derives the HTML ``name`` from the field — a hidden
``<input>`` rides the active id into form data, with the change
listener (``bz-on:change`` for a client string handler, the
``hx-*`` server-action bundle for a callable) relocated onto it
(same idiom as :class:`Select` / :class:`ToggleGroup`). The hidden
input fires its own ``change`` from a ``bz-effect`` that reads the
active value — the scope proxy has no ``$refs`` / ``$nextTick``
inside a method body, so the dispatch can't live in ``setTab``.

Children registration : ``Tab`` and ``TabPanel`` auto-attach to the
enclosing ``Tabs._children`` list during their own ``__init__``
(they're constructed inside the ``with ui.tabs(...)`` block).
``Tabs.render()`` walks this list and dispatches each child to the
right slice of the rendered DOM — no parent-stack lookup needed.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    reactive_prop,
    stamp_display_none,
)
from bretzel.components.base.arguments import has_content, shown
from bretzel.components.base.composition import unwrap_transparent
from bretzel.components.base.field_wiring import hidden_carrier_attrs, relocate_handlers
from bretzel.components.base.scope_wiring import bool_attr, scope_literal
from bretzel.components.base.universals import finish_render
from bretzel.components.navigation.tabs.theme import TABS_THEME
from bretzel.core import TRACKER
from bretzel.core.identity import key_segment
from bretzel.core.tree import Element
from bretzel.state.scopes.client import ClientAction
from bretzel.state.types import wire_text


def _tab_from_url(param: str) -> str:
    """The value of ``param`` in the current request's URL, or ``""``.

    Best-effort and never raising: outside a request (the unit tests
    mount a component with no context) there is no URL, and that is not
    a fault — the tab simply falls back on its default.

    ⚠️ We do NOT VALIDATE that the value designates an existing tab. At
    this point in the render the children have not been walked yet, so
    the list of ids does not exist. A ``?tab=whatever`` then leaves NO
    tab selected — which is visible, unlike a silent fallback to the
    default, and stays fixable in one click.
    """
    from bretzel.render.context import maybe_current_context

    ctx = maybe_current_context()
    request = getattr(ctx, "request", None) if ctx is not None else None
    TRACKER.note_session()
    params = getattr(request, "query_params", None)
    if params is None:
        return ""
    try:
        return str(params.get(param) or "")
    except Exception:
        return ""


# ───────────────────────────────────────────────────────────────────────────
# Tabs — root container
# ───────────────────────────────────────────────────────────────────────────


class Tabs(Component):
    """A row of tabs that switches, in the browser, between panels of
    content.

    Args:
        value: The ``value`` of the open tab. Bound to a ``ClientState``
            field, it follows the clicks. Without it, no tab is open until
            the user clicks one.
        name: The form field that carries the open tab. Without it, the
            name of the field bound to ``value=``.
        url: The name of a query parameter that keeps the open tab in the
            address: with ``url="tab"``, ``?tab=settings`` opens that tab,
            and each switch adds a history entry the back button returns to.
    """

    THEME: ClassVar[dict[str, Any]] = TABS_THEME
    THEME_KEY: ClassVar[str] = "tabs"
    #: Draws its children itself: a zone among them is refused
    #: (``base/composition.unwrap_transparent``).
    _COMPOSES_CHILDREN: ClassVar[bool] = True
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value",)
    EVENTS: ClassVar[tuple[str, ...]] = ("change",)
    IMPERATIVE: ClassVar[tuple[str, ...]] = ("set",)

    # ``writes=True`` → the metaclass derives ``TWO_WAY_PROPS =
    # ("value",)`` and the scope key, which is the PROP'S NAME. It was
    # called ``active`` and declared as ``scope_keys=("active",)``: one
    # more synonym among the eight the catalogue carried.
    value: Any = reactive_prop(
        default="", emit_attr=False, writes=True, names_field=True
    )
    size: str = reactive_prop(default="md", emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    # Form-input name lands on the hidden input ; consumed by the
    # dispatcher to key the form payload sent with ``change`` events.
    # Autoname via ``AUTONAME_FROM = "value"`` covers binding cases ;
    # pass ``name=`` explicitly for literal-valued Tabs that still
    # need a server handler. Same idiom as Pagination.
    name: str | None = reactive_prop(default=None, emit_attr=False)
    #: The name of the URL parameter that carries the open tab —
    #: ``ui.tabs(url="tab")`` gives ``/contacts/5?tab=activity``.
    #:
    #: **Design-time, never bindable**: it is a name, not a value.
    #: Making it reactive would amount to renaming a URL parameter
    #: mid-course, which would break the back button on the entries
    #: already stacked.
    #:
    #: Absent by default. A tab only has an address if you ask for one —
    #: the same opt-in as ``URL = {…}`` on a server state, and for the
    #: same reason: what is in the URL is PUBLIC.
    url: str | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        *,
        value: Any = None,
        size: str | None = None,
        color: str | None = None,
        name: str | None = None,
        url: str | None = None,
        on_change: Callable[..., Any] | ClientAction | list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            value=value,
            size=size,
            color=color,
            name=name,
            url=url,
            on_change=on_change,
            **kwargs,
        )

    def set(self, value: Any) -> str:
        """Open the tab ``value``. Write-through binding if there is one."""
        return self._value_command(value)

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        # Slots via the shared ``compose_class`` composer (resolves the
        # ``{bg_color}`` placeholders against the ``color`` prop ; user
        # ``classes=`` land on the root later, not on these inner slots).
        tablist_class = self.compose_class("tablist")
        tab_class = self.compose_class("tab")
        # Pill badge : slot base + the per-size text/padding.
        pill_class = self.compose_class("pill")
        panel_class = self.compose_class("panel")

        # ── Resolve binding for ``value`` ────────────────────────────
        value_binding = self._binding_metadata.get("value")
        raw_value = self._reactive_values.get("value")
        initial_value = wire_text(raw_value)
        # A local ``value=state.field`` carries a ``field_name`` stamp —
        # the server is authoritative, so its ``value`` field opts into
        # ``_serverSync`` (re-adopted on a @refreshable morph). A plain
        # ``value="a"`` literal has no stamp and stays client-owned.
        value_server_backed = self._value_server_backed("value")

        # ── Does the tab come from the URL? ─────────────────────────
        #
        # The SEEDING. Without it, ``/contacts/5?tab=activity`` would
        # open the default tab and the address bar would lie — a shared
        # link would show something other than what the sender saw.
        #
        # It is also what makes the back button work AFTER a reload: the
        # runtime restores the tab from the scope as long as the page is
        # alive, the server does it when it is born again.
        url_param = self._reactive_values.get("url") or None
        if url_param:
            from_url = _tab_from_url(url_param)
            if from_url:
                initial_value = from_url
        # Key of the scope signal, declared on the prop ("active").
        scope_key = self._scope_keys("value")[0]

        binding_path = (
            self.path_of(value_binding)
            if value_binding is not None
            else None
        )
        # The "active id" expression the tab / panel directives read AND
        # the hidden input mirrors : the bare local ``value`` signal in
        # local mode, the tracked ``$bz.state.<path>`` store cell in
        # binding mode (NO scope getter — cf. ``scope_literal``). Both
        # are reactive, so a click (``setTab``) or an external writer (a
        # Select bound to the same field) re-runs every ``bz-show`` /
        # ``bz-attr:data-selected`` that reads it.
        active_expr = binding_path or scope_key
        # ``bz-attr:value`` on the hidden input reads the same expression.
        value_expr = active_expr

        # ``setTab`` lives once in ``$bz.tabs.scope`` (``accordion.js``).
        # ``_url``: the parameter's NAME, not its value — ``setTab`` pushes
        # the address after writing, ``_urlInit`` re-wires the back
        # button. Absent when nobody asked for an address, so the whole
        # mechanism stays inert by default. (The ``change`` dispatch
        # cannot live in a scope method: the proxy exposes neither
        # ``$refs`` nor ``$nextTick`` there — the hidden input's
        # ``bz-effect`` does it.)
        x_data = scope_literal(
            "$bz.tabs.scope",
            cell=scope_key,
            initial=json.dumps(initial_value),
            binding_path=binding_path,
            server_synced=value_server_backed,
            fields={"_url": json.dumps(url_param)} if url_param else None,
        )

        # ── Walk children, split into tabs and panels ────────────────
        tab_nodes: list[Element] = []
        panel_nodes: list[Element] = []
        for raw in self._children:
            # ``unwrap_transparent``: a tab is very often WRAPPED — in
            # a ``@refreshable`` zone to refresh alone, or in a
            # ``ui.fragment``. The wrapper is not an instance of
            # ``Tab``, so sorting by type would miss it and the tab
            # would **disappear from the bar**, with no error. ``rewrap``
            # gives
            # its ``bz-id`` back to the zone on the node just composed —
            # without it the tab would display and never refresh again.
            child, rewrap = unwrap_transparent(raw, self)
            if isinstance(child, Tab):
                tab_nodes.append(rewrap(
                    child._render_button(
                        tab_class=tab_class,
                        pill_class=pill_class,
                        active_expr=active_expr,
                        initial_active=initial_value,
                        owner_id=self.id,
                    )
                ))
            elif isinstance(child, TabPanel):
                panel_nodes.append(rewrap(
                    child._render_panel(
                        panel_class=panel_class,
                        active_expr=active_expr,
                        initial_active=initial_value,
                        owner_id=self.id,
                    )
                ))
            else:
                child = raw
                # Foreign children (text, comments, etc.) flow through
                # untouched — useful for spacer / divider injections.
                rendered = self._render_one(child)
                if rendered is not None and isinstance(rendered, Element):
                    panel_nodes.append(rendered)

        # ── Hidden input — form integration + change source ──────────
        # The hidden input is BOTH the form-data carrier AND the
        # element the change event fires from. Every change listener
        # (client ``bz-on:change`` + the ``hx-*`` server-action bundle)
        # is relocated off the wrapper <div> (which has no native
        # ``change`` event) onto the hidden input via the shared
        # :func:`relocate_handlers`. Without relocation the listeners
        # sit on the wrapper but nothing fires ``change`` from there —
        # the hidden input's ``bz-effect`` (below) re-fires it on every
        # active-value move.
        root_attrs = self.emit_attrs()
        relocated: dict[str, Any] = {}
        relocate_handlers(root_attrs, {"change": relocated})

        name = self._reactive_values.get("name") or self._derive_field_name()

        # Render the hidden input whenever a name is in play OR ANY
        # change listener was relocated. The input's ``bz-effect``
        # reads ``value_expr`` (the active id) and re-fires a native
        # ``change`` whenever it moves — that's what re-triggers the
        # relocated listeners (client ``bz-on:change`` or the server
        # ``hx-trigger="change"``). Same idiom ToggleGroup's hidden
        # input uses.
        hidden_node: Element | None = None
        if name or relocated:
            hidden_attrs: dict[str, Any] = {
                **hidden_carrier_attrs(value_expr, initial=initial_value),
                # Fire ``change`` from the input itself on every move of
                # the active value. Reading ``value_expr`` registers the
                # dependency so the effect re-runs on each change ; the
                # bootstrap guard skips the SSR→hydration handoff, the
                # ``!==`` guard skips no-op re-runs, and ``$nextTick``
                # lets the runtime flush ``bz-attr:value`` onto the DOM
                # input BEFORE HTMX serialises it. Same shape as
                # Pagination's ``_change_emit_effect``.
            }
            if name:
                hidden_attrs["name"] = str(name)
            hidden_attrs.update(relocated)
            hidden_node = Element(
                tag="input", attrs=hidden_attrs, children=()
            )

        # ── Assemble the tree ────────────────────────────────────────
        # Root direction (flex-col) is baked into the ``root`` slot —
        # the tablist sits above the panels, single style, no fork.
        root_attrs["class"] = self.compose_class(
            "root", apply_variant_size_modifiers=False
        )
        root_attrs["bz-data"] = x_data
        root_attrs["bz-on:bz-set"] = "setTab($event.detail.value)"
        if url_param:
            # The BACK button. ``setTab`` pushes the address; without
            # this counterpart, the browser's arrow would change the URL
            # and leave the tab in place — the displayed address would
            # then lie about what is on screen, which is worse than
            # having no address at all.
            #
            # ``bz-init`` and not a ``bz-effect``: we subscribe ONCE to a
            # ``window`` event, we do not watch a signal. It is the route
            # ``helpers.js`` documents for ``popstate``.
            root_attrs["bz-init"] = "_urlInit()"

        # The keyboard lives on the tablist, once: arrows and Home/End
        # move between tabs (``tabKey`` in ``accordion.js``). Without
        # it the roving tabindex left a keyboard user on the active tab.
        tablist = Element(
            tag="div",
            attrs={
                "class": tablist_class,
                "role": "tablist",
                "bz-on:keydown": "tabKey($event, $el)",
            },
            children=tuple(tab_nodes),
        )

        # Panel container : ``grid`` with all panels in the same
        # cell (``col-start-1 row-start-1``) so they overlap
        # physically instead of stacking in the normal flow. Without
        # this, the brief overlap during a CSS cross-fade (outgoing
        # fade-out + incoming fade-in both visible for ~150ms)
        # shows them stacked vertically — the new panel appears
        # below the old one until the old fades out. Grid-stack
        # keeps them in the same z-area for a clean cross-fade.
        # Container height matches the tallest panel.
        children: list[Element] = [tablist]
        if hidden_node is not None:
            children.append(hidden_node)
        if panel_nodes:
            children.append(
                Element(
                    tag="div",
                    attrs={"class": "grid"},
                    children=tuple(panel_nodes),
                )
            )

        return Element(
            tag=self._tag, attrs=root_attrs, children=tuple(children)
        )


def _tab_dom_id(owner_id: str, tab_id: str) -> str:
    """The button's ``id`` — what its panel's ``aria-labelledby`` names."""
    return f"{owner_id}-tab-{key_segment(tab_id)}"


def _panel_dom_id(owner_id: str, tab_id: str) -> str:
    """The panel's ``id`` — what its button's ``aria-controls`` names."""
    return f"{owner_id}-panel-{key_segment(tab_id)}"


# ───────────────────────────────────────────────────────────────────────────
# Tab — single button
# ───────────────────────────────────────────────────────────────────────────


class Tab(Component):
    """One button inside a :class:`Tabs` strip.

    Carries metadata only — :meth:`Tabs.render` consults each Tab's
    ``id``, ``label``, optional icon, and disabled flag to build the
    actual ``<button role="tab">``. No standalone ``render()`` body :
    when called outside a Tabs ``with`` block the tab simply doesn't
    appear in any tablist (and the auto-attach machinery puts it in
    the active parent anyway, but the parent won't know what to do
    with it — caveat caller).

    Args:
        value: The tab's id, which ``ui.tabs(value=…)`` and its
            ``ui.tab_panel(…)`` name.
        label: The text on the tab. Without it, only the icon shows.
        icon: An icon before the label: a name such as ``"info"``, or a
            ``ui.icon(...)``.
        disabled: Greys the tab out; it cannot be opened, by click or by
            the arrow keys.
    """

    #: The element is not the caller's to choose (``tag=`` refused).
    REFUSED_PROPS: ClassVar[dict[str, str]] = {
        "tag": 'the tab strip draws each tab as a `<button role="tab">`.',
    }

    THEME_KEY: ClassVar[str] = "tab"
    DEFAULT_TAG: ClassVar[str] = "button"
    IS_CONTAINER: ClassVar[bool] = False
    # Tab is a metadata holder — id/label/disabled are design-time
    # for the strip. Tabs.value (parent) drives selection.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    NAMED_SLOTS: ClassVar[tuple[str, ...]] = ("icon",)
    ICON_SLOTS: ClassVar[tuple[str, ...]] = ("icon",)

    #: What ``ui.tabs(value=…)`` holds when this tab is selected — the
    #: same name as ``accordion_item`` and ``tree_node``.
    value: str = reactive_prop(default="", emit_attr=False)
    label: str | Component = reactive_prop(default="", emit_attr=False)
    disabled: bool = reactive_prop(default=False, emit_attr=False)

    def __init__(
        self,
        value: str,
        *,
        label: str | Component = "",
        icon: str | Component | None = None,
        disabled: bool | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            value=value,
            label=label,
            disabled=disabled,
            icon=icon,
            **kwargs,
        )

    # ── Internal render — invoked by Tabs ─────────────────────────────

    def _render_button(
        self,
        *,
        tab_class: str,
        pill_class: str,
        active_expr: str,
        initial_active: str,
        owner_id: str,
    ) -> Element:
        tab_id = wire_text(self._reactive_values.get("value"))
        # NO ``str(...)``: ``label`` is a textual slot (it accepts a
        # Component), and ``emit_text_slot`` sorts it out downstream.
        # ``shown``: a bound label is drawn
        # live; ``has_content`` below since a binding refuses ``if label:``.
        label = shown(self, "label")
        disabled = bool(self._reactive_values.get("disabled"))
        id_js = json.dumps(tab_id)
        is_initial_active = tab_id == initial_active

        # ``active_expr`` is the active-id read handed down by
        # ``Tabs.render`` : the bare ``value`` scope signal in local
        # mode, or the tracked ``$bz.state.<path>`` store cell in binding
        # mode (NO scope getter — cf. ``scope_literal``). Both resolve in
        # the directive's ``with($scope)`` wrap ; ``this.value`` would
        # read the DOM element, not the scope (cf. ``traps.md`` §
        # "`this` n'est pas le scope d'une expression").
        #
        # ``data-selected`` : the active-state driver. Rendered
        # STATIC server-side on the initial active tab so the
        # ``data-[selected=true]:border-{color}`` underline + the pill's
        # ``group-data-[selected=true]:*`` tint pick the active styling
        # up at first paint, BEFORE the runtime boots. Then
        # ``bz-attr:data-selected`` keeps it reactive on subsequent
        # clicks. The expression yields a ``'true'`` / ``'false'``
        # STRING via ``bool_attr``, which emits the stringified ternary —
        # and NOT ``.toString()``, which raises on ``null``. A bare
        # boolean would make
        # ``bz-attr`` strip the attribute on ``false`` and the
        # ``data-[selected=false]`` selectors would never match.
        attrs: dict[str, Any] = {
            "type": "button",
            "role": "tab",
            "id": _tab_dom_id(owner_id, tab_id),
            "aria-controls": _panel_dom_id(owner_id, tab_id),
            # Read by ``tabKey`` to activate the tab the keyboard reached.
            "data-bz-tab": tab_id,
            "class": tab_class,
            "bz-attr:data-selected": bool_attr(f"{active_expr} === {id_js}"),
            "bz-attr:aria-selected": bool_attr(f"{active_expr} === {id_js}"),
            "bz-attr:tabindex": f"{active_expr} === {id_js} ? 0 : -1",
            "bz-on:click": f"setTab({id_js})",
        }
        if is_initial_active:
            attrs["data-selected"] = "true"
        if disabled:
            attrs["disabled"] = True

        # The visible label + optional icon live in a rounded pill
        # (badge) — the button itself is just the click target + the
        # underline carrier. The pill reads the button's data-selected
        # through ``group-*`` selectors (the button carries ``group``).
        pill_children: list[Any] = []
        icon = self._slot_components.get("icon")
        if isinstance(icon, Component):
            Component._detach_from_parent(icon)
            pill_children.append(icon.render())
        if has_content(label):
            pill_children.append(self.emit_text_slot(label))
        pill = Element(
            tag="span",
            attrs={"class": pill_class},
            children=tuple(pill_children),
        )

        # ``finish_render``: the parent draws this child instead of calling
        # its ``render()``, so the two passes of the metaclass wrap
        # (``classes=``, ``style=``, ``slots={"root"}``…) happen here.
        return finish_render(
            self, Element(tag="button", attrs=attrs, children=(pill,)))

    # ── Default render — silent no-op when used outside Tabs ─────────

    def render(self) -> Element:
        # Outside a Tabs container, tabs have no meaningful DOM —
        # emit an inert empty span so a stray ``ui.tab(...)`` at page
        # scope doesn't blow up the renderer.
        return Element(tag="span", attrs={}, children=())


# ───────────────────────────────────────────────────────────────────────────
# TabPanel — content area for one tab
# ───────────────────────────────────────────────────────────────────────────


class TabPanel(Component):
    """The content shown while its tab is open.

    Args:
        tab: The ``value`` of the tab that shows this panel.
    """

    #: The element is not the caller's to choose (``tag=`` refused).
    REFUSED_PROPS: ClassVar[dict[str, str]] = {
        "tag": "the tabs draw each panel. Put your element inside the panel's `with` block.",
    }

    THEME_KEY: ClassVar[str] = "tab_panel"
    # Show/hide derived from Tabs.value at the parent level.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    tab: str = reactive_prop(default="", emit_attr=False)

    def __init__(
        self,
        tab: str = "",
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(tab=tab, **kwargs)

    # ── Internal render — invoked by Tabs ─────────────────────────────

    def _render_panel(
        self,
        *,
        panel_class: str,
        active_expr: str,
        initial_active: str,
        owner_id: str,
    ) -> Element:
        tab_id = wire_text(self._reactive_values.get("tab"))
        id_js = json.dumps(tab_id)
        is_initial_active = tab_id == initial_active

        # ``bz-show`` toggles ``display`` while the panel stays mounted.
        # The fade between panels is handled by CSS (theme).
        #
        # FOUC : non-active panels are pre-stamped ``display:none`` via
        # :func:`stamp_display_none` so nothing flashes before the
        # runtime's first ``bz-show`` effect runs. The initial active
        # panel is rendered visible SSR ; the runtime takes over after
        # bind. Same idiom as the overlay ``bz-show`` ports.
        attrs: dict[str, Any] = {
            "role": "tabpanel",
            "id": _panel_dom_id(owner_id, tab_id),
            "aria-labelledby": _tab_dom_id(owner_id, tab_id),
            "class": panel_class,
            # ``active_expr`` — the local ``value`` signal or the
            # ``$bz.state.<path>`` store cell (cf. ``Tab._render_button``).
            "bz-show": f"{active_expr} === {id_js}",
        }
        if not is_initial_active:
            stamp_display_none(attrs)
        # ``finish_render``: the parent draws this child instead of calling
        # its ``render()``, so the two passes of the metaclass wrap
        # (``classes=``, ``style=``, ``slots={"root"}``…) happen here.
        return finish_render(self, Element(
            tag="div",
            attrs=attrs,
            children=self._render_children(),
        ))

    def render(self) -> Element:
        # Standalone usage — render a normal div so child content
        # still appears, but without the tab toggle wiring.
        return Element(
            tag="div",
            attrs={"class": "outline-none"},
            children=self._render_children(),
        )


__all__ = ["Tab", "TabPanel", "Tabs"]
