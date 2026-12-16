"""The passes every component node undergoes after its ``render()``."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.class_composition import merge_app_classes
from bretzel.components.base.client_wiring import ClientWiring
from bretzel.components.base.events import place_carriers
from bretzel.components.base.focus import stamp_autofocus
from bretzel.components.base.nodes import is_stamped_hidden, merge_attr, stamp_display_none
from bretzel.components.base.scope_wiring import bool_attr, rendered_disabled
from bretzel.components.base.shortcuts import stamp_keyshortcuts
from bretzel.components.base.visible import visible_carriers, watch_on_visible
from bretzel.core.tree import Element, FragmentNode, Node
from bretzel.runtime.protocol import (
    BZ_ATTR_PREFIX,
    BZ_CLASS_PREFIX,
    BZ_SHOW_PREFIX,
    DATA_BZ_BUSY,
)
from bretzel.state.scopes.client import ClientBinding
from bretzel.theme.class_merge import split_token, utility_properties

if TYPE_CHECKING:
    from bretzel.components.base.component import Component


def _ensure_scope_identity(component: Component, node: Node) -> Node:
    """Stamp a STABLE ``id`` / ``bz-id`` on a rendered root that carries a
    ``bz-data`` scope but no id yet.

    Overlays (Tooltip / Select / Dropdown / Popover / …) build their
    ``bz-data`` inside ``render()`` — *after* ``emit_attrs`` ran, so
    ``_needs_identity`` (which runs during ``emit_attrs``) never saw the
    scope and emitted no id. The runtime then assigns a counter-based
    ``bz-id`` that CHANGES on every re-render. Inside a ``@refreshable``
    that re-keys the scope Map each refresh : the element's reused signals
    are dropped, and any teleported panel (still subscribed to the old
    signal) decouples — a tooltip stops showing / hiding after the first
    swap (cf. ``traps.md``).

    ``component.id`` is allocated in ``__init__`` and is position-stable
    across re-renders, so stamping it keeps the scope continuous and lets
    idiomorph match the element. No-op when an id is already present.
    """
    if not isinstance(node, Element):
        return node
    if node.attrs.get("id") or "bz-data" not in node.attrs:
        return node
    cid = component.id
    if not cid:
        return node
    return Element(
        tag=node.tag,
        attrs={**node.attrs, "id": cid, "bz-id": cid},
        children=node.children,
    )


def _append_attr(node: Element, key: str, value: str, *, merge: bool = True) -> Element:
    """Clone ``node`` with ``value`` appended to its ``key`` attribute.

    Append, not prepend — the caller's value lands AFTER whatever the theme
    composed. (That's why this isn't ``Component.with_slot_class``, which
    prepends by contract so a child's own classes stay last.) ``Element``
    is immutable, hence the clone.

    **The order inside the ``class`` attribute decides nothing.** What
    settles two competing Tailwind utilities is their order in the
    generated sheet. So every utility of the existing ``class`` that the
    incoming value redeclares, in the same variant scope, is REMOVED
    (:func:`merge_app_classes`): the conflict is resolved in the HTML,
    where we control it, instead of being delegated to a sheet order we
    do not control. The rule holds for ``class`` only — the other
    attributes are concatenated as-is.
    """
    existing = str(node.attrs.get(key, ""))
    if not existing:
        joined = value
    elif key == "class" and merge:
        joined = merge_app_classes(existing, value)
    else:
        joined = f"{existing} {value}"
    return Element(tag=node.tag, attrs={**node.attrs, key: joined}, children=node.children)


def _reject_unknown_slot_keys(component: Component, user_slots: Mapping[str, Any]) -> None:
    """Croak on a ``slots={…}`` key this component has no slot for.

    ``"root"`` is always valid — ``_apply_universal_modifiers`` applies it
    to the true root whatever the component does. Any other key only means
    something if the component's resolved theme declares that slot ; a key
    outside that set can never reach the DOM, so accepting it silently is
    the same class of defect this whole item closes. Typos
    (``slots={"pannel": …}``) and wrong-component copy-paste both land here.

    Reads the RESOLVED theme (not ``cls.THEME``) so an app-level
    ``Theme(components=…)`` override that renames slots is honoured rather
    than fought — safe to call from ``__init__``, it falls back to
    ``cls.THEME`` when no render context is active.

    ⚠️ Being a KNOWN slot is not the same as being HONOURED : a component
    that composes a non-root slot by hand can still drop the override in
    silence. This function only rules out keys that could never mean
    anything."""
    known = set(component._resolved_theme().get("slots", {}))
    unknown = [k for k in user_slots if k != "root" and k not in known]
    if not unknown:
        return
    name = type(component).__name__
    available = ", ".join(sorted(known)) or "(none — root only)"
    raise ComponentUsageError(
        f"{name}(slots=…) got {unknown!r}, which {name} has no slot for, "
        f"so the override would silently do nothing. Available slots : "
        f"{available}. Use slots={{'root': '…'}} to restyle the outer "
        f"element, or classes='…' to append cosmetic classes to it."
    )


def finish_render(component: Component, node: Node) -> Node:
    """The two passes EVERY component node must undergo after its
    ``render()``, in order.

    1. **``_ensure_scope_identity``** — ``id`` / ``bz-id`` when a
       ``bz-data`` scope must survive the morph.
    2. **``_apply_universal_modifiers``** — ``classes=``, ``style=``,
       ``visible=``, ``tooltip=``, ``slots={"root"}`` and the raw
       classes, on the TRUE root whatever slot composed it; then
       ``keyshortcuts=``, ``on_visible=`` and ``autofocus=`` on the
       component's own elements.

    Why it is a function and not the closure's body
    -----------------------------------------------
    A parent that **rebuilds** its children instead of calling their
    ``render()`` bypasses the metaclass wrap — and therefore the two
    passes: ``ui.toggle_button(..., classes=…, style=…,
    slots={"root": …})`` inside a ``ui.toggle_group`` would lose **all
    three**, because ``ToggleGroup`` calls ``child._render_button(...)``.

    As a function, the "I rebuild my child" path can end at the same
    obligatory crossing as the normal path. There is ONE place that
    describes what "rendering a component" means, and both paths go
    through it.
    """
    # ⚠️ HERE, and not in `compose_class`: components whose steps are
    # multi-slot dicts resolve their size themselves and never go through
    # that branch. A partial validation is WORSE than none: it makes the
    # behaviour depend on the component. `finish_render` is the only
    # point every render goes through.
    from bretzel.components.base.theme_values import refuse_a_value_off_the_table

    refuse_a_value_off_the_table(component)

    node = _ensure_scope_identity(component, node)
    # ``attrs=`` that the render set nowhere goes on the true root, before
    # the modifiers (and the tooltip's wrapper) — ``land_raw_attrs``.
    if isinstance(node, Element) and component._raw_attrs:
        node = land_raw_attrs(component, node)
    node = disable_what_it_holds(component, node)
    node, watched_id = _apply_universal_modifiers(component, node)
    # The hidden carriers of the server handlers the root cannot host:
    # ``on_visible=``'s, then each extra ``on_<event>=``. Here, because a
    # parent that draws its children (tabs, steps, tree nodes…) calls this
    # pass and not their ``render()``.
    if not component._event_carriers and watched_id is None:
        return node
    return place_carriers(node, [*visible_carriers(component, watched_id),
                                 *component._event_carrier_nodes()])


#: What a disabled component holds that the browser would still post,
#: focus or act on: the native controls its render draws.
_NATIVE_CONTROLS = frozenset({"input", "select", "textarea", "button"})


def disable_what_it_holds(component: Component, node: Node) -> Node:
    """``disabled=`` reaches everything the component draws, not only its
    visible control: the hidden ``<input name=…>`` a composite posts its
    value with, the buttons it draws (a tag's ×, a held file's ×, a pager's
    arrows).

    Under a disabled component, every native control and every element
    carrying a ``name`` is disabled too — not posted, out of the Tab
    order, and not signed by the form (``form.named_controls``). A root
    that is no control says ``aria-disabled="true"``, under which the
    runtime refuses every activation (``$bz._inert``, ``directives.js``;
    the server action in ``bridge.js``). A ``disabled=`` bound to the
    client is mirrored with ``bz-attr:``. What the render already decided
    is kept.
    """
    if not isinstance(node, Element):
        return node
    binding = component._binding_metadata.get("disabled")
    if binding is None and not rendered_disabled(component):
        return node
    path = ClientWiring.path_of(binding) if binding is not None else None
    disabled = {f"{BZ_ATTR_PREFIX}disabled": path} if path else {"disabled": True}
    aria = ({f"{BZ_ATTR_PREFIX}aria-disabled": bool_attr(path)} if path
            else {"aria-disabled": "true"})

    def decided(attrs: Mapping[str, Any], attr: str) -> bool:
        return attr in attrs or f"{BZ_ATTR_PREFIX}{attr}" in attrs

    def what_to_add(element: Element, is_root: bool) -> dict[str, Any]:
        attrs = element.attrs
        add: dict[str, Any] = {}
        name = attrs.get("name")
        named = isinstance(name, str) and bool(name) and not name.startswith("_")
        control = element.tag in _NATIVE_CONTROLS
        # A root control, or one already ``aria-disabled`` (a menu item
        # that stays focusable), keeps its own choice — unless it posts.
        own_choice = is_root or attrs.get("aria-disabled") == "true"
        # A named ``<div>`` (the root a client value names) is marked for the
        # form, which reads the fixed ``disabled``; a bound one does nothing
        # there. A custom element honours any attribute.
        named = named and (path is None or control or "-" in element.tag)
        if (named or (control and not own_choice)) and not decided(attrs, "disabled"):
            add.update(disabled)
        if is_root and not control and not decided(attrs, "aria-disabled"):
            add.update(aria)
        return add

    def disable(n: Node, is_root: bool = False) -> Node:
        if not isinstance(n, (Element, FragmentNode)):
            return n
        children = tuple(disable(c) for c in n.children)
        same = all(a is b for a, b in zip(children, n.children, strict=True))
        if isinstance(n, FragmentNode):
            return n if same else FragmentNode(children=children)
        add = what_to_add(n, is_root)
        if not add and same:
            return n
        return Element(n.tag, {**n.attrs, **add}, children)

    return disable(node, True)


def land_raw_attrs(component: Component, node: Element) -> Element:
    """``node`` with each attribute the APP wrote in ``attrs=`` that the
    render set nowhere in its subtree put on its root. ``class`` has its
    own pass, and an ``id`` the named ``id=`` set is not overwritten. What
    the framework hands a child (``ui.form_field``'s ``aria-required`` on a
    slider, where it means nothing) is left to the child.

    ``emit_attrs`` writes them; a child its parent draws (Tab, Step,
    TreeNode, ToggleButton…) builds its attributes by hand and dropped
    them in silence — ``ui.tab(attrs={"aria-label": …})`` rendered a tab
    with no name. A component that puts one on purpose elsewhere
    (``ui.input`` on its ``<input>``) keeps it there. Gate:
    ``test_attrs_reach_the_dom.py``."""
    wanted = {name: value for name, value in component._raw_attrs.items()
              if name in component._app_attr_names and name != "class"
              and value is not None
              and not (name == "id" and component._user_provided_id)}
    missing = {name: value for name, value in wanted.items() if name not in node.attrs}
    if not missing:
        return node
    stack = list(node.children)
    while stack and missing:
        child = stack.pop()
        if isinstance(child, Element):
            for name in [n for n in missing if n in child.attrs]:
                del missing[name]
        stack.extend(getattr(child, "children", None) or ())
    if not missing:
        return node
    attrs = dict(node.attrs)
    for name, value in missing.items():
        merge_attr(attrs, name, value)
    return Element(node.tag, attrs, node.children)


def statically_hidden(component: Component) -> bool:
    """``visible=False`` — literal, or a server state's stamped bool.

    Such a component is NOT THERE: it attaches to no parent (``__init__``)
    and renders nothing (``_apply_universal_modifiers``). Attaching it
    anyway would not be neutral — a parent that draws its children itself
    would compose around the hole: the breadcrumb would keep the
    separator, the stepper would number 1, 3, the scheduler would keep the
    event's lane, the resizable group would read the attributes of an
    empty node and raise. A ``visible=`` bound to a ``ClientState`` is
    not static: it stays attached and becomes ``bz-show``.
    """
    visible = component._visible
    if visible is None or isinstance(visible, ClientBinding):
        return False
    # By its truth, not by ``is False``: ``visible=len(items)`` with no
    # item, a SQLite ``0`` or ``numpy.False_`` showed the component
    # with no condition left to say so.
    return not visible


def _apply_universal_modifiers(component: Component, node: Node) -> tuple[Node, str | None]:
    """Apply ``classes`` / ``visible`` / ``tooltip`` modifiers to a
    freshly-rendered component node. Called by the metaclass wrap around
    every concrete component's ``render()``. Returns the (possibly
    transformed) node and the id ``on_visible=`` watches ; most components
    carry none of these so this is a fast no-op."""

    # ── visible = False, literal or a state's stamped bool (an int) ─────
    if statically_hidden(component):
        return FragmentNode(children=()), None

    if not component._auto_busy and isinstance(node, Element):  # ``loading=False``
        node = Element(node.tag, {**node.attrs, DATA_BZ_BUSY: "off"}, node.children)

    # ── The colour BRIDGE: bz-c-<colour> on the true root ─────────────
    # Here and not in ``compose_class`` for the reason that already moved
    # ``classes=`` and ``slots={"root"}`` up: a component whose root is
    # composed by ANOTHER slot, or which builds its ``class=`` by hand,
    # does not go through the composer.
    from bretzel.components.base.theme_values import root_color_bridge

    if (bridge := root_color_bridge(component, node)) is not None:
        # A ``bz-c-*`` sets variables, never a Tailwind property: nothing
        # to merge, and no pair to spend in the app's cache.
        node = _append_attr(node, "class", bridge, merge=False)

    # ── Universal slots={"root": …} : land on the component's TRUE root ─
    # Same reason as ``classes=`` below. Any component whose root is
    # composed by another slot, or which reads ``theme["slots"]["root"]``
    # by hand (ToggleGroup does), would otherwise drop the user's override
    # in silence, for a public mechanism (step 5 of the composition).
    # Applied here, it reaches all of them.
    #
    # Order : the theme's own composition is already in ``class=``, the
    # override goes on top of it, and ``classes=`` goes last — so the
    # user's cosmetic classes still win, as documented. (Unknown keys are
    # rejected at ``__init__``, not here.)
    root_slot = (component._user_slots or {}).get("root")
    if root_slot and isinstance(node, Element):
        node = _append_attr(node, "class", str(root_slot))

    # ── Raw classes (``class_=`` / ``attrs={"class": …}``) ────────────
    # Same reason to be here as ``slots={"root"}`` just above: a
    # component that builds its ``class=`` by hand in ``render()`` —
    # ``attrs["class"] = " ".join(parts)``, which Card does — OVERWRITES
    # everything ``emit_attrs`` had set. Without this pass, a
    # ``ui.card(class_="c2", attrs={"class": "c3"})`` would lose both
    # without a word.
    #
    # Applied post-render, so no component can overwrite it, and
    # BEFORE ``classes=``: the documented order stays "theme, then raw,
    # then the user's cosmetic classes last".
    raw_cls = component._raw_class_str
    if raw_cls and isinstance(node, Element):
        node = _append_attr(node, "class", raw_cls)

    # ── Universal classes= : land on the component's TRUE root ────────
    # The user's extra classes belong on whatever element render() chose
    # as its root, regardless of the theme slot that composed it. Applied
    # here (post-render) so EVERY component honours ``classes=`` — not
    # only those that compose their root via the "root" slot. (The static
    # ``compose_class`` does not append them, so there's no doubling ;
    # the reactive ``classes=ClientBinding`` path stays in
    # ``apply_class_attrs`` and leaves ``_classes`` None, so this no-ops.)
    user_cls = component._user_classes_str()
    if user_cls and isinstance(node, Element):
        node = _append_attr(node, "class", user_cls)

    # ── Universal classes=ClientBinding: same root, reactive ─────────
    # ``bz-class`` accepts a plain string and — by contract — NEVER
    # touches the statically-emitted ``class=`` (it tracks the classes it
    # adds, per bind). So the theme composition survives and the binding
    # simply layers on top.
    #
    # This lives HERE, at the universal choke point, and not in
    # ``apply_class_attrs``: only 2 of ~55 components ever called that
    # helper, so the documented "bindable on every component" contract
    # held nowhere. The old emission was ``:class="…"`` — Alpine
    # syntax the V3 runtime doesn't read at all — and it dropped the
    # static ``class=`` on the way out, leaving those 2 components
    # completely unstyled. Cf. gate
    # ``tests/consistency/test_reactive_classes_universal.py``.
    if component._classes_binding is not None and isinstance(node, Element):
        node = Element(
            tag=node.tag,
            attrs={
                **node.attrs,
                BZ_CLASS_PREFIX: ClientWiring.path_of(component._classes_binding),
            },
            children=node.children,
        )

    # ── Universal style=, literal or bound : the component's TRUE root ──
    # Same story as classes= : set from ``emit_attrs``, the peer-input
    # family (Switch / Checkbox / Radio — it lands on their hidden
    # ``sr-only`` <input>) buries ``style=`` on the invisible element.
    if component._style_binding is not None and isinstance(node, Element):
        bound_style = {f"{BZ_ATTR_PREFIX}style": ClientWiring.path_of(component._style_binding)}
        node = Element(node.tag, {**node.attrs, **bound_style}, node.children)
    user_style = component._style
    if user_style and isinstance(node, Element):
        prior = str(node.attrs.get("style", "")).rstrip().rstrip(";")
        merged_style = f"{prior}; {user_style}" if prior else str(user_style)
        node = Element(
            tag=node.tag,
            attrs={**node.attrs, "style": merged_style},
            children=node.children,
        )

    # ── visible = ClientBinding | ClientExpression : bz-show (V3) ─────
    # ``ClientExpression`` inherits from ``ClientBinding`` so a single
    # ``isinstance`` would treat compound expressions the same as a bare
    # field reference and double-prefix the JS with ``$bz.state.``,
    # corrupting the directive. Detect the expression case first and
    # emit its already-complete JS verbatim ; only the bare field path
    # gets the ``$bz.state.`` prefix. The condition is Python's truth
    # (``truth_path``: an empty list hides), as on the server. FOUC : when
    # the binding's SSR value is falsy, pre-stamp ``display:none`` so
    # nothing flashes before the runtime's first effect.
    visible = component._visible
    if isinstance(visible, ClientBinding):
        if isinstance(node, Element):
            new_attrs = {**node.attrs}
            new_attrs[BZ_SHOW_PREFIX] = visible.truth_path()
            # ``getattr(…, "value", True)`` — defensive ON PURPOSE: a
            # ClientExpression has no ``.value`` (nothing to evaluate
            # server-side), so no FOUC guard for it. An accepted limit,
            # not an oversight: there is no correct SSR value for an
            # expression computed on the client.
            if not getattr(visible, "value", True):
                stamp_display_none(new_attrs)
            node = Element(tag=node.tag, attrs=new_attrs, children=node.children)
        # FragmentNode / TextNode root : no place to hang a directive, silently
        # ignore. Rare in practice — primitive leaves like ``TextNode`` rarely
        # get a ``visible=binding`` ; users wrap them in a parent.

    # ── keyshortcuts=, on_visible=, autofocus= — BEFORE the tooltip wrap
    node, watched_id = _stamp_own_elements(component, node)

    # ── tooltip wrap : the wrapper was pre-built at __init__ time ─────
    # (when the render context was alive — Tooltip needs id allocation
    # there). At render-time we just inject the freshly-rendered node
    # as its trigger child and call ``.render()``. The base
    # ``_render_one`` dispatcher accepts a raw ``Node`` so the
    # pre-rendered Element drops in cleanly.
    wrapper = component._tooltip_wrapper
    if wrapper is not None:
        wrapper._children = [node]
        trigger = node
        node = wrapper.render()
        if isinstance(trigger, Element) and isinstance(node, Element):
            node = hide_with(trigger, node)

    return node, watched_id


def _stamp_own_elements(component: Component, node: Node) -> tuple[Node, str | None]:
    """``node`` with the marks that go on the component's own elements,
    not on the tooltip's wrapper that would otherwise carry them, and the
    id of the element ``on_visible=`` watches (``None`` without it).

    That watched id makes the carrier of ``on_visible=``'s server part,
    placed with the other carriers by :func:`finish_render`."""
    if component._keyshortcuts:
        node = stamp_keyshortcuts(component, node)
    watched_id = None
    if component._on_visible is not None:
        node, watched_id = watch_on_visible(component, node)
    if component._autofocus and isinstance(node, Element):
        node = stamp_autofocus(component, node)
    return node, watched_id


def hide_with(leader: Element, follower: Element) -> Element:
    """``follower`` hides whenever ``leader`` does.

    ``follower`` is a box that exists for ``leader`` alone: the box around
    it (the tooltip's wrapper, the one ``ui.resizable`` draws around a bare
    child), or the mark that leads to it (a breadcrumb's separator, a
    step's connector). Left visible with ``leader`` hidden, it stays behind
    — an empty box that takes its share of the parent's ``gap`` or
    ``flex-grow``, a chevron or a line to nothing.

    So ``leader``'s way of hiding goes to ``follower`` too: its
    ``visible=`` binding (``bz-show``, with the pre-stamped
    ``display:none``), and, when its ``classes=`` hide it, every display
    utility among them."""
    attrs = dict(follower.attrs)
    if BZ_SHOW_PREFIX in leader.attrs:
        attrs[BZ_SHOW_PREFIX] = leader.attrs[BZ_SHOW_PREFIX]
        if is_stamped_hidden(leader.attrs):
            stamp_display_none(attrs)
    display = [c for c in str(leader.attrs.get("class", "")).split()
               if utility_properties(split_token(c)[1]) == ("display",)]
    if any(split_token(c)[1] == "hidden" for c in display):
        # Merged, not appended: the tooltip's wrapper is ``inline-flex``,
        # which the sheet puts after ``hidden``.
        attrs["class"] = merge_app_classes(str(attrs.get("class", "")), " ".join(display))
    if attrs == follower.attrs:
        return follower
    return Element(tag=follower.tag, attrs=attrs, children=follower.children)
