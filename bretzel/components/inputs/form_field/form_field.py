"""``FormField`` — wraps an input with label / hint / error display.

Error inference is **implemented**: ``_infer_child_error()`` reads
the error of the bound field (``owner.errors.get(field_name)``)
through the child's ``AUTONAME_FROM`` stamp,
and ``render()`` calls it — so a ``ui.input(value=form.email)`` inside a
``form_field`` surfaces ``form.errors["email"]`` by itself, with no
explicit ``error=``. ``error`` and ``hint`` are bindable besides
(``BINDABLE_PROPS``).

An explicit ``error="…"`` stays possible and beats the inference.

Usage ::

    with ui.form(on_submit=submit):
        with ui.form_field(label="Email", required=True, hint="…"):
            ui.input(name="email", type="email", required=True)
        with ui.form_field(label="Password", required=True):
            ui.input(name="password", type="password", minlength=12)
        ui.button("Sign up", type="submit")
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop, stamp_display_none
from bretzel.components.base.arguments import has_content, shown
from bretzel.components.base.attrs import ComponentUsageError
from bretzel.components.base.field_wiring import is_a_field_control
from bretzel.components.inputs.form_field.theme import FORM_FIELD_THEME
from bretzel.core.tree import Element
from bretzel.core.tree import TextNode as TextNode
from bretzel.state import ServerState


class FormField(Component):
    """A label above a form control, and a hint or an error message under it.

    Args:
        label: The text above the control; it also names the control for
            screen readers, and a click on it reaches the control.
        hint: A help line under the control, hidden while an error shows.
        error: The message under the control, which marks it invalid.
            Without it, the server's validation message for the state field
            the control is bound to, hidden again once the user types.
        required: Draws an asterisk beside the label and marks the controls
            inside as required for screen readers; by default, it does not
            stop a ``ui.form`` from sending them empty.
        name: Written as the label's ``for=``: a control given the same
            ``id=`` takes the focus when the label is clicked.
    """

    THEME: ClassVar[dict[str, Any]] = FORM_FIELD_THEME
    THEME_KEY: ClassVar[str] = "form_field"
    #: Its label names the controls inside it: it takes ``required``, but
    #: is no control itself (``field_wiring.is_a_field_control``).
    NAMES_ITS_CONTROLS: ClassVar[bool] = True
    # both change at runtime. label/required/name are design-time.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()

    label: str | Component | None = reactive_prop(default=None, emit_attr=False)
    hint: str | Component | None = reactive_prop(default=None, emit_attr=False)
    error: str | Component | None = reactive_prop(default=None, emit_attr=False, writes=True)
    required: bool = reactive_prop(default=False, emit_attr=False)
    name: str | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        label: str | Component | None = None,
        *,
        hint: str | Component | None = None,
        error: str | Component | None = None,
        required: bool | None = None,
        name: str | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            label=label, hint=hint, error=error,
            required=required, name=name,
            **kwargs,
        )

    def _infer_child_error(self) -> str | None:
        """Resolve the validation message for the wrapped form-control's
        bound field, or ``None``.

        The child carries its field via the autoname stamp : the value
        bound to ``AUTONAME_FROM`` (``value=form.amount``) is a server-
        state scalar wrapper exposing ``field_name`` (which field) and
        ``owner`` (which state instance). ``owner.errors.get(field_name)`` is
        the message the action dispatcher collected when hydrating the
        form. Mirrors the autoname lookup in
        :meth:`Component.emit_attrs` — so no ``error=form.errors.get(...)``
        is needed at the call site.
        """
        for child in self._descendants():
            autoname_prop = getattr(type(child), "AUTONAME_FROM", None)
            if not autoname_prop:
                continue
            raw = child.field_source()
            field_name = getattr(raw, "field_name", None)
            owner = getattr(raw, "owner", None)
            if not field_name or owner is None:
                continue
            # By key: a read of that field, not of the state
            # (``State.errors``). A client state has no messages.
            if not isinstance(owner, ServerState):
                continue
            message = owner.errors.get(field_name)
            if message:
                return message
        return None

    def _descendants(self) -> list[Any]:
        """The components under the field, at any depth: a control set in a
        row with its button (``with ui.hstack(): ui.input(); ui.button()``)
        is the field's as much as a direct child. A nested field keeps
        its own."""
        found: list[Any] = []
        stack = list(reversed(self._children))
        while stack:
            node = stack.pop()
            found.append(node)
            if getattr(type(node), "NAMES_ITS_CONTROLS", False):  # a nested field names its own
                continue
            stack.extend(reversed(getattr(node, "_children", None) or []))
        return found

    def render(self) -> Element:
        # The label, the asterisk and the error are WIRED onto the control
        # (``aria-labelledby`` and company, below). A control inside a
        # zone is not seen at page render, and cannot be when the zone
        # redraws alone, without this field around it. The field goes in
        # the zone.
        for child in self._children:
            if getattr(type(child), "IS_ZONE", False):
                raise ComponentUsageError(
                    "ui.form_field wires its label and its error onto its "
                    "control, so the control cannot sit in a @refreshable zone "
                    "of its own: the field would not find it, and the zone "
                    "would redraw without the field around it.\n"
                    "  Put the ui.form_field INSIDE the zone."
                )
        theme = self._resolved_theme()
        slots = theme.get("slots", {})

        # ── Resolve the error up front (inference + binding) ───────────
        # Done BEFORE children render so we can stamp aria-invalid /
        # aria-describedby on the bound form-control. When no explicit
        # ``error=`` was passed, the wrapped input's bound server-state
        # field supplies the message via ``owner.errors.get(field)`` (zero
        # call-site wiring). Explicit ``error=`` (literal or binding) wins.
        inferred_error = False
        if (self._reactive_values.get("error") is None
                and self._binding_metadata.get("error") is None):
            inferred = self._infer_child_error()
            if inferred:
                self._reactive_values["error"] = inferred
                inferred_error = True

        error_raw = self._reactive_values.get("error")
        hint_raw = self._reactive_values.get("hint")
        error_binding = self._binding_metadata.get("error")
        hint_binding = self._binding_metadata.get("hint")

        error_expr = (
            self.path_of(error_binding) if error_binding is not None
            else None
        )
        hint_expr = (
            self.path_of(hint_binding) if hint_binding is not None
            else None
        )

        # An error span is rendered when there's a static message OR a
        # bound error path (shown/hidden reactively). Give it a stable id
        # so the input's ``aria-describedby`` can point at it.
        has_error_span = error_expr is not None or bool(error_raw)
        error_id = f"{self.id}-error" if has_error_span else None

        # ── Propagate required + error a11y to form-control children ────
        # ``required`` → native HTML5 validation + ``aria-required`` (the
        # latter covers custom controls whose trigger isn't a native
        # ``<input>``). On error → ``aria-invalid`` + ``aria-describedby``
        # link the control to its message for assistive tech. Per-item
        # ``required=True`` wins. Duck-typed on ``__reactive_props__`` to
        # avoid importing the concrete Input / Select / Textarea (circular).
        required = bool(self._reactive_values.get("required"))
        # The label names its controls through ``aria-labelledby``. A
        # ``for=<name>`` would point at an id no control carries (the
        # input's id is the generated one, ``root_form_field_0_input_0``),
        # so the label would label NOTHING — a screen reader would announce
        # the placeholder, ``get_by_label`` would find no field.
        # ``aria-labelledby`` works on any element, and its name excludes
        # the ``aria-hidden`` asterisk of ``required=True``, which
        # ``<label for>`` text matching does not.
        # ``shown``: a bound label is drawn live, and the controls'
        # ``aria-labelledby`` follows it by id.
        label = shown(self, "label")
        label_id = f"{self.id}-label" if has_content(label) else None
        for child in self._descendants():
            # The label names every control of the field; required and error
            # go to the controls that take them.
            if not is_a_field_control(type(child)):
                continue
            descriptors = getattr(type(child), "__reactive_props__", {})
            if label_id is not None and "aria-labelledby" not in child._raw_attrs:
                child._raw_attrs["aria-labelledby"] = label_id
            if "required" not in descriptors:
                continue
            if required:
                if not child._reactive_values.get("required"):
                    child._reactive_values["required"] = True
                child._raw_attrs["aria-required"] = "true"
            if error_id is not None:
                child._raw_attrs["aria-describedby"] = error_id
            if error_raw:
                # A concrete message is present at render → mark invalid.
                child._raw_attrs["aria-invalid"] = "true"

        children: list[Any] = []

        # ── Label ──────────────────────────────────────────────────────
        if has_content(label):
            label_attrs: dict[str, Any] = {"class": slots.get("label", ""), "id": label_id}
            # When the field has a ``name``, point the <label for=…> at
            # it: an author who sets ``id=<name>`` on the control gets the
            # click-to-focus of a native label. The name itself comes
            # from ``aria-labelledby`` (cf. above).
            name = self._reactive_values.get("name")
            if name:
                label_attrs["for"] = str(name)
            # A click on the words reaches the control, as on any form: the
            # field's control mostly carries its id on a wrapper (a date
            # picker, a select), which no ``for=`` can point at
            # (``fieldLabel``, ``helpers.js``).
            label_attrs["bz-on:click"] = "$bz.helpers.fieldLabel($event, $el)"
            label_el = Element(
                tag="label",
                attrs=label_attrs,
                children=(self.emit_text_slot(label),),
            )
            if self._reactive_values.get("required"):
                # The asterisk sits NEXT TO the label, not inside it: inside,
                # the label's text read "Email*" and a lookup by label text
                # (Playwright's ``get_by_label("Email", exact=True)``, a
                # test's most common call) found nothing.
                children.append(
                    Element(
                        tag="div",
                        attrs={"class": slots.get("label_row", "")},
                        children=(
                            label_el,
                            Element(
                                tag="span",
                                attrs={
                                    "class": slots.get("label_required", ""),
                                    "aria-hidden": "true",
                                },
                                children=(TextNode("*"),),
                            ),
                        ),
                    )
                )
            else:
                children.append(label_el)

        # ── Children (the actual input(s)) ─────────────────────────────
        children.extend(self._render_children())

        # ── Error or hint span (mutex — error wins ; hint shows only
        # when there is no error). Bound error/hint = reactive
        # ``bz-show``/``bz-text`` ; static literal = frozen ; inferred =
        # auto-clear via the local ``bz-data`` flag set on the root. FOUC :
        # the falsy branch is pre-stamped ``display:none`` so nothing
        # flashes either way.
        if error_expr is not None:
            error_attrs: dict[str, Any] = {
                "class": slots.get("error", ""),
                "role": "alert",
                "id": error_id,
                "bz-show": error_expr,
                "bz-text": error_expr,
            }
            if not error_raw:
                # FOUC pre-stamp : hidden before the runtime's first
                # effect when the binding's SSR value is falsy.
                stamp_display_none(error_attrs)
            children.append(
                Element(
                    tag="span",
                    attrs=error_attrs,
                    children=(TextNode(str(error_raw or "")),),
                )
            )
        elif error_raw:
            err_attrs: dict[str, Any] = {
                "class": slots.get("error", ""),
                "role": "alert",
                "id": error_id,
            }
            if inferred_error:
                # Auto-clear : the span hides when the local ``errShown``
                # flag (declared + flipped on the root below) goes false.
                err_attrs["bz-show"] = "errShown"
            children.append(
                Element(
                    tag="span",
                    attrs=err_attrs,
                    children=(self.emit_text_slot(error_raw),),
                )
            )

        # Hint span — reactive when bound, static otherwise. Only
        # shown when error is falsy (error wins the mutex).
        if hint_expr is not None:
            hint_show = (
                f"({hint_expr}) && !({error_expr})"
                if error_expr is not None
                else hint_expr
            )
            ssr_visible = bool(hint_raw) and not bool(error_raw)
            hint_attrs: dict[str, Any] = {
                "class": slots.get("hint", ""),
                "bz-show": hint_show,
                "bz-text": hint_expr,
            }
            if not ssr_visible:
                # FOUC pre-stamp : hide pre-boot too so the SSR pass
                # doesn't flash a stale hint when an error is already
                # present.
                stamp_display_none(hint_attrs)
            children.append(
                Element(
                    tag="span",
                    attrs=hint_attrs,
                    children=(TextNode(str(hint_raw or "")),),
                )
            )
        elif hint_raw and not error_raw:
            children.append(
                Element(
                    tag="span",
                    attrs={"class": slots.get("hint", "")},
                    children=(self.emit_text_slot(hint_raw),),
                )
            )

        attrs = self.emit_attrs()
        attrs["class"] = self.compose_class("root")

        # ── Auto-clear stale errors on user input ──────────────────────
        # When ``error=`` is a ClientBinding, stamp ``bz-on:input`` at
        # the FormField root that resets the bound path to ``""`` on
        # any input event bubbling from the child form-control. This
        # implements the standard form UX : once the user starts editing
        # a field, the previous server-side error verdict is stale and the
        # message disappears instantly — no round-trip, no wait for
        # re-submit. Static literal ``error="..."`` keeps its message
        # frozen (the caller asked for a fixed error).
        #
        # ``bz-on:`` has no ``.capture`` modifier, so this listens in the
        # bubble phase — fine here : native ``input`` events bubble and no
        # descendant stops their propagation.
        if error_expr is not None:
            attrs["bz-on:input"] = f"{error_expr} = ''"
        elif inferred_error:
            # Server-collected (inferred) error : auto-clear the stale
            # validation message once the user edits the field. A local
            # ``bz-data`` flag, flipped by any child ``input`` event —
            # same local-scope pattern as Alert / Banner dismiss (keyed by
            # ``bz-id``, survives morphs ; descendants inherit the scope so
            # the error span's ``bz-show="errShown"`` reads it). An explicit
            # literal ``error=`` keeps its message frozen.
            attrs["bz-data"] = "{errShown: true}"
            attrs["bz-on:input"] = "errShown = false"

        return Element(
            tag=self._tag,
            attrs=attrs,
            children=tuple(children),
        )
