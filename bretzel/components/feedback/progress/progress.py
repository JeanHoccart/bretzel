"""``Progress`` — horizontal value indicator.

Two modes :

- *determinate* (default) : ``value`` between 0 and ``max`` (default
  100) drives the fill width. Pass a :class:`ClientBinding` for the
  value and the bar updates live as the bound state mutates — the
  width is wired via a ``bz-attr:style="`width: ${...}%`"`` runtime
  directive so it reacts without a server round-trip.
- *indeterminate* : ``indeterminate=True`` replaces the fill with an
  animated stripe. Useful when the operation has no measurable
  progress (waiting for a server response, parsing an unknown-size
  stream).

Label control :
- ``show_label=True`` puts a short ``"42%"`` next to the bar.
- ``label="Uploading…"`` overrides with a custom string.
- Without either, no label renders.

A11y : the root element carries ``role="progressbar"`` plus
``aria-valuenow / aria-valuemin / aria-valuemax``. Indeterminate
mode drops ``aria-valuenow`` per the WAI-ARIA spec.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

from bretzel.components.base import Component, reactive_prop
from bretzel.components.base.attrs import number_attr
from bretzel.components.feedback.progress.theme import PROGRESS_THEME
from bretzel.core.tree import Element
from bretzel.core.tree import TextNode as TextNode
from bretzel.render import text
from bretzel.render.texts import template


def percent(value: float) -> str:
    """« 42 % » in French, « 42% » in English — the table's ``number.percent``."""
    return text("number.percent", value=round(value))


def percent_js(number_js: str) -> str:
    """The same, written by the browser from a JS number."""
    return f"{json.dumps(template('number.percent'))}.replace('{{value}}', {number_js})"

class Progress(Component):
    """A horizontal bar showing how far a task has gone.

    Args:
        value: How far along it is, from 0 to ``max``; a ``ClientState``
            field moves the bar live.
        max: The value that fills the bar; 100 by default.
        indeterminate: Replaces the fill with a moving stripe, for work
            whose progress is unknown.
        show_label: Shows the percentage beside the bar.
        label: A text beside the bar, shown in place of the percentage.
    """

    THEME: ClassVar[dict[str, Any]] = PROGRESS_THEME
    THEME_KEY: ClassVar[str] = "progress"
    IS_CONTAINER: ClassVar[bool] = False
    # Reactive surface — current value + label text. max / color / size /
    # show_label / indeterminate are design-time.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ("value",)

    value: Any = reactive_prop(default=0, emit_attr=False)
    max: float = reactive_prop(default=100, emit_attr=False)
    indeterminate: bool = reactive_prop(default=False, emit_attr=False)
    color: str = reactive_prop(default="primary", emit_attr=False)
    size: str = reactive_prop(default="md", emit_attr=False)
    show_label: bool = reactive_prop(default=False, emit_attr=False)
    label: str | Component | None = reactive_prop(default=None, emit_attr=False)

    def __init__(
        self,
        value: Any = None,
        *,
        max: float | None = None,
        indeterminate: bool | None = None,
        color: str | None = None,
        size: str | None = None,
        show_label: bool | None = None,
        label: str | Component | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(
            value=value, max=max,
            indeterminate=indeterminate,
            color=color, size=size,
            show_label=show_label, label=label,
            **kwargs,
        )

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        indeterminate = bool(self._reactive_values.get("indeterminate"))
        max_raw = self._reactive_values.get("max")
        max_val = 100.0 if max_raw is None else float(max_raw)
        # Binding drives live width/label ; the resolved SSR value (in
        # ``_reactive_values["value"]``) drives initial width + aria-valuenow.
        value_binding = self._binding_metadata.get("value")
        value_raw = self._reactive_values.get("value")
        show_label = bool(self._reactive_values.get("show_label"))
        custom_label = self._reactive_values.get("label")

        # SSR percentage of the resolved value, clamped to [0, 100] —
        # shared by the fill width, the percentage labels and the
        # FOUC snapshots below.
        # Nothing to do (``max=0``) fills nothing.
        value_now = max(0.0, min(max_val, float(value_raw or 0)))
        ssr_pct = value_now / max_val * 100 if max_val > 0 else 0.0
        # The same in the browser, for a bound value. ⚠️ Parenthesising
        # ``path_of`` is NOT cosmetic: a ClientExpression is raw JS, a
        # comparison does not parenthesise itself. Without the parens
        # ``n > 0 / 100 * 100`` evaluates to 100 instead of 1 — wrong,
        # silently.
        now_js = pct_js = ""
        if value_binding is not None:
            top = number_attr(max_val)
            now_js = (f"Math.max(0, Math.min({top}, "
                      f"Number({self.path_of(value_binding)}) || 0))")
            pct_js = f"({now_js} / {top} * 100)" if max_val > 0 else "0"

        # ── Track + fill ─────────────────────────────────────────────
        track_class = self.compose_class("track")

        if indeterminate:
            fill_attrs: dict[str, Any] = {
                "class": self.compose_class("fill_indeterminate"),
            }
        else:
            fill_class = self.compose_class("fill")
            fill_attrs = {"class": fill_class}
            if value_binding is not None:
                # Live binding : ``bz-attr:style`` is the single writer
                # rewriting the width.
                fill_attrs["bz-attr:style"] = f"`width: ${{{pct_js}}}%`"
            # SSR snapshot of the resolved value (binding or literal)
            # so the bar paints at the right width before the runtime
            # boots (FOUC discipline).
            fill_attrs["style"] = f"width: {ssr_pct:.1f}%"

        track = Element(
            tag="div",
            attrs={"class": track_class},
            children=(Element(tag="div", attrs=fill_attrs, children=()),),
        )

        # ── Label (optional) ─────────────────────────────────────────
        # Mutex order custom_label > show_label > none ; each has a
        # reactive flavour when the prop is a ClientBinding :
        # 1. ``label=ClientBinding`` → bz-text ; with ``show_label`` it
        #    falls back to the percentage when the bound label is empty.
        # 2. ``label="literal"`` → static text.
        # 3. ``show_label=True`` → reactive percentage if ``value`` bound,
        #    else static.
        # 4. none → no span.
        children: list[Any] = [track]
        label_binding = self._binding_metadata.get("label")
        label_class = self.compose_class("label")

        if label_binding is not None and not indeterminate:
            label_path = self.path_of(label_binding)
            if show_label and value_binding is not None:
                # Fallback to live percentage when the bound label is
                # empty. Both reactive ; the OR picks the truthy one.
                text_expr = (
                    f"({label_path}) || ({percent_js(f'Math.round({pct_js})')})"
                )
            elif show_label:
                # Static percentage as fallback.
                text_expr = f"({label_path}) || {json.dumps(percent(ssr_pct))}"
            else:
                text_expr = label_path
            label_attrs: dict[str, Any] = {
                "class": label_class,
                "bz-text": text_expr,
            }
            # SSR-stamped initial value (the binding's resolved value
            # at render time) so the span shows the right text before
            # the runtime boots, no flash.
            initial = (
                str(custom_label) if custom_label
                else (percent(ssr_pct) if show_label else "")
            )
            children.append(
                Element(
                    tag="span",
                    attrs=label_attrs,
                    children=(TextNode(initial),),
                )
            )
        elif custom_label:
            # A literal label — beats ``show_label``, static text.
            #
            # It is here, and only here, that a Component lands: the
            # branch above is only taken for a ClientBinding. The two
            # therefore cannot compete for the same node — ``bz-text``
            # and arbitrary markup are exclusive by the value's TYPE, not
            # competitors. (Same shape as Badge, bindable on ``label``
            # and accepting a Component.)
            children.append(
                Element(
                    tag="span",
                    attrs={"class": label_class},
                    children=(self.emit_text_slot(custom_label),),
                )
            )
        elif show_label and not indeterminate:
            if value_binding is not None:
                # Reactive percentage tracking the bound value. SSR
                # snapshot as child text so the span shows the right
                # percentage before the runtime boots.
                label_attrs = {
                    "class": label_class,
                    "bz-text": percent_js(f"Math.round({pct_js})"),
                }
                children.append(
                    Element(
                        tag="span",
                        attrs=label_attrs,
                        children=(TextNode(percent(ssr_pct)),),
                    )
                )
            else:
                children.append(
                    Element(
                        tag="span",
                        attrs={"class": label_class},
                        children=(TextNode(percent(ssr_pct)),),
                    )
                )

        # ── Root ─────────────────────────────────────────────────────
        attrs = self.emit_attrs()
        attrs["class"] = self.compose_class(
            "root", apply_variant_size_modifiers=False
        )
        attrs.setdefault("role", "progressbar")
        attrs.setdefault("aria-valuemin", "0")
        attrs.setdefault("aria-valuemax", number_attr(max_val))
        if not indeterminate:
            # SSR snapshot (setdefault) + reactive ``bz-attr:`` half so
            # screen readers see the value pre-boot AND track mutations —
            # otherwise a11y freezes at the SSR value while the visual
            # fill (bound via ``bz-attr:style``) moves on.
            attrs.setdefault("aria-valuenow", number_attr(value_now))
            if value_binding is not None:
                attrs["bz-attr:aria-valuenow"] = now_js
        return Element(tag=self._tag, attrs=attrs, children=tuple(children))
