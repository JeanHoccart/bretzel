"""``ui.notification`` — toast helper, V1 idiom.

Server-side, ``ui.notification("Saved!", color="success")`` is fire-
and-forget : it appends a payload to the request's notification
queue. The partial-renderer drains the queue at end-of-action into
a single ``<bz-patch>{"patches": {"_notifications": […]}}`` tag ;
the bridge (``bridge.js``) recognises that reserved key and
forwards each entry to ``$bz.notify`` (a ``bz:notify`` DOM event),
which the toaster's ``bz-init`` subscription pushes through
``show``. The toaster DOM auto-mounts in ``<body>`` on the first toast.

There is no ``NotificationContainer`` to mount. The runtime owns the
visible DOM and lazily inserts the six corner stacks the very first
time a toast is shown — same UX as V1.

``color=`` takes the four semantic colours (``info`` / ``success`` /
``warning`` / ``error``), pre-compiled in the theme
(``notification/theme.py``) and in sync with the runtime's class map. Any
other colour is refused: the toaster DOM is built in JS, where the Tailwind
compiler cannot see assembled class strings.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from bretzel.components.base import ComponentUsageError, reject_component
from bretzel.components.feedback.notification.theme import (
    NOTIFICATION_THEME,
    POSITIONS,
    VARIANTS,
)
from bretzel.core.serialize import serialize
from bretzel.core.tree import Element
from bretzel.render import text
from bretzel.state.scopes.client import ClientAction

# ───────────────────────────────────────────────────────────────────────────
# Public helper — ``ui.notification(...)``
# ───────────────────────────────────────────────────────────────────────────


def notification(
    message: str,
    *,
    color: str = "info",
    title: str | None = None,
    duration_ms: int | None = None,
    position: str = "top-right",
    dismissible: bool = True,
    icon: str | bool | None = None,
    on_action: Callable[..., Any] | ClientAction | list[Any] | None = None,
    action_label: str | None = None,
    **retired: Any,
) -> None:
    """Pops a short message (a toast) in a corner of the page once the current action is done.

    Safe to call from action handlers, refreshable bodies, anywhere a
    render context is active. Out-of-context calls are a no-op
    (mirrors how the free :func:`refresh` degrades).

    ``color`` must be one of ``"info"`` / ``"success"`` / ``"warning"``
    / ``"error"`` — these are the four semantic states the framework
    ships with pre-compiled Tailwind classes. Anything else raises
    :class:`ComponentUsageError`, as does a ``position`` the theme's
    ``positions`` table does not list. A theme cannot add a color: the
    four are the runtime's own class map.

    ``icon`` :
    - ``None`` (default) → use the color's default icon.
    - ``"rocket"`` (string) → override with a specific Iconify glyph
      from the lucide set.
    - ``False`` → render the toast without any icon at all.

    ``on_action=`` puts one button in the toast — « Archived · Undo » — and
    takes what any ``on_click`` takes: a server handler (a module-level
    function, or ``functools.partial`` to bind an id), signed the same way;
    a client action (``bretzel.copy("T-42")``); or a list of both. The
    click runs it, then the toast goes. ``action_label=`` is the button's
    word, « Undo » by default in the page's language. A toast that carries
    an action stays 8 s by default instead of 4, to leave time to click.

    Args:
        message: The text of the toast, plain text only.
        color: The tint and icon: ``info`` (the default), ``success``,
            ``warning`` or ``error``; any other color is refused.
        title: A bold line above the message.
        duration_ms: How long the toast stays, in milliseconds; ``0`` keeps
            it until it is closed. Without it, 4 seconds, or 8 with an action.
        position: Where it appears: ``top-right`` (the default),
            ``top-center``, ``top-left``, ``bottom-right``, ``bottom-center``
            or ``bottom-left``.
        dismissible: Shows a × to close it early; on by default.
        icon: An icon name such as ``"rocket"`` in place of the color's
            icon, or ``False`` for none.
        on_action: What the toast's one button runs, as an ``on_click``
            would: a server function (one at most), a client action, or a
            list; the toast then closes.
        action_label: The word on that button; without it, « Undo » in the
            page's language.
    """

    if retired:
        name = next(iter(retired))
        raise ComponentUsageError(
            f"ui.notification({name}=…): "
            + ("write ``color=``." if name == "variant" else "no such argument.")
        )

    for prop, value, known in (("color", color, VARIANTS),
                               ("position", position, POSITIONS)):
        if value not in known:
            raise ComponentUsageError(
                f"ui.notification: {prop}={value!r} — expected one of "
                f"{sorted(known)}."
            )

    for prop, value in (("message", message), ("title", title),
                        ("action_label", action_label)):
        reject_component(
            value,
            owner="ui.notification",
            prop=prop,
            because=(
                "the toast is built in the browser from a JSON payload and "
                "its texts are written with ``bz-text``, which only sets "
                "characters."
            ),
            instead=(
                "For rich content that stays on screen, that is "
                "``ui.alert`` or a ``ui.dialog``."
            ),
        )

    handlers = _handlers(on_action)
    if action_label is not None and on_action is None:
        raise ComponentUsageError(
            "ui.notification(action_label=…) names the button of ``on_action=``, "
            "which is missing."
        )

    from bretzel.render.context import maybe_current_context

    ctx = maybe_current_context()
    if ctx is None:
        return
    if duration_ms is None:
        duration_ms = 8000 if on_action is not None else 4000
    payload: dict[str, Any] = {
        "message": message,
        "variant": color,
        "duration_ms": int(duration_ms),
        "position": position,
        "dismissible": bool(dismissible),
    }
    if title is not None:
        payload["title"] = title
    if icon is False:
        # The runtime treats empty string / false as "no icon at all" —
        # serialise as empty string so JSON.parse on the client gets a
        # value that ``normalise`` recognises as opt-out.
        payload["icon"] = ""
    elif icon is not None:
        payload["icon"] = icon
    if on_action is not None:
        payload["action"] = _action(ctx, action_label or text("notification.undo"), handlers)
    ctx.notifications.append(payload)


def _handlers(on_action: Any) -> list[Any]:
    """``on_action`` as any ``on_*`` takes it: one server handler at most
    (the button posts once), client expressions around it."""
    from bretzel.components.base.events import HandlerError, refuse_raw_script

    if on_action is None:
        return []
    handlers = list(on_action) if isinstance(on_action, (list, tuple)) else [on_action]
    for one in handlers:
        refuse_raw_script("ui.notification", "on_action", one)
        if not (isinstance(one, str) or callable(one)):
            raise HandlerError(
                f"ui.notification(on_action=) received {type(one).__name__}. Expected: "
                "a module-level callable (server action), a client action, "
                "or a list of both."
            )
    if sum(1 for one in handlers if not isinstance(one, str)) > 1:
        raise HandlerError(
            "ui.notification(on_action=) takes one server handler: the button "
            "posts once. Call the others from it."
        )
    return handlers


def _action(ctx: Any, label: str, handlers: list[Any]) -> dict[str, str]:
    """What the toast's button needs: the client part to run, and the server
    part to post as a button would — the action route, the bound arguments,
    and the render's signature and timestamp, which the runtime sets on the
    button at the click."""
    from bretzel.core.base_path import with_base
    from bretzel.runtime.protocol import ROUTE_ACTION

    action: dict[str, str] = {"label": label}
    client = [one for one in handlers if isinstance(one, str)]
    if client:
        action["run"] = "; ".join(client)
    for handler in handlers:
        if isinstance(handler, str):
            continue
        action_id, args_blob, sig = ctx.register_action(handler, "notification", "click")
        # ``with_base``: an address in an ``hx-post`` is prefixed on its way
        # out (``BASED_ATTRS``); this one rides in JSON, so it is prefixed here.
        action.update(url=with_base(f"{ROUTE_ACTION}/{action_id}"), args=args_blob,
                      sig=sig, ts=ctx.render_ts or "")
    return action


def _js_object_literal(obj: dict[str, str]) -> str:
    """Build a JS object literal with single-quoted keys/values.

    Single quotes so the result is safe inside double-quoted HTML
    attribute values (``bz-attr:class``, etc.) — double quotes would
    terminate the attribute mid-stream.
    """

    parts = [f"'{k}':'{v}'" for k, v in obj.items()]
    return "{" + ",".join(parts) + "}"


#: The icon set of the toasts: the variant icons (``icons`` of the theme)
#: and the close button are names in it.
_ICON_SET = "lucide"
_DISMISS_ICON = f"{_ICON_SET}:x"


def _runtime_glyphs(theme: dict) -> tuple[str, ...]:
    return (f"{_ICON_SET}:{theme['icons']['error']}", _DISMISS_ICON)


#: The glyphs of a toast the RUNTIME shows on its own — an action that
#: failed, the server cut off (``bridge.js``, ``requestFailed``): its
#: variant's icon and the close button. Every full page carries their data
#: (``render/icons.py``), so the toast draws them with no request: at that
#: moment there is no network to fetch them from. The module's theme, as
#: :func:`skeleton_html` reads it: the toaster is built outside any
#: component, so no app theme resolves for it.
RUNTIME_GLYPHS: tuple[str, ...] = _runtime_glyphs(NOTIFICATION_THEME)


def skeleton_html() -> str:
    """Build the empty toaster skeleton injected into ``<body>`` once
    per page render.

    Six position stacks, each holding an empty ``<template bz-for>``
    over its bucket in the toaster's ``bz-data`` scope
    (``$bz.notification.makeScope()``). The toaster's ``bz-init``
    subscribes to the ``bz:notify`` DOM event (fired by the bridge
    when the server sends a ``_notifications`` patch, or by a direct
    ``$bz.notify(...)`` call) and pushes the toast into the right
    bucket — the ``bz-for`` materialises it.

    All Tailwind classes from the theme appear as **literal attribute
    values** in the HTML — Tailwind scans them on the SSR pass so the
    CSS is ready before the first toast appears. Enter animation is
    pure CSS (the ``bz-toast-enter`` keyframe fires on mount, in the
    shell's ``_NOTIFICATION_ANIM_STYLE``) ; leave is a two-phase dismiss
    (``notification.js`` flags ``t._leaving``, the ``bz-toast-leave``
    keyframe fades it in 150 ms, then the node goes).
    """

    theme = NOTIFICATION_THEME
    slots = theme["slots"]
    variant_map = _js_object_literal(theme["variants"])
    neutral = theme["neutral"]
    # Elements and not ``dismiss_button``: the shell also draws pages with
    # no render context (an error page), where no ``Icon`` can be built.
    dismiss = serialize(Element(
        tag="button",
        attrs={
            "type": "button",
            "bz-show": "t.dismissible",
            "bz-on:click": "dismiss(t.id)",
            "class": slots["dismiss"],
            "aria-label": text("notification.dismiss"),
        },
        children=(Element(
            tag="iconify-icon",
            attrs={"icon": _DISMISS_ICON, "style": "font-size: 1rem"},
            children=(),
        ),),
    ))

    stacks: list[str] = []
    for position, position_classes in theme["positions"].items():
        stack = (
            f'<div class="{slots["stack_outer"]} {position_classes}" '
            f'data-bz-notification-position="{position}">'
            f'<div class="{slots["stack_inner"]}">'
            # ``:flip`` opts the stack into FLIP reflow so a dismissed toast's
            # neighbours glide into the freed slot instead of teleporting
            # (cf. runtime bz-for).
            f"<template bz-for=\"t in stacks['{position}'] :key=t.id :flip\">"
            # Toast root + reactive chrome. ``bz-class`` MERGES the
            # variant classes onto the static ``root`` slot (a plain
            # ``bz-attr:class`` would wipe it — cf. traps.md). The static
            # ``bz-toast-enter`` fires the enter keyframe on mount (bz-for
            # is keyed on ``t.id`` so only new toasts animate) ; the merged
            # ``bz-toast-leave`` comes with ``t._leaving`` (two-phase
            # dismiss, ``notification.js``).
            f'<div class="{slots["root"]} bz-toast-enter" '
            f'bz-class="(({variant_map})[t.variant] || \'{neutral}\')'
            f' + (t._leaving ? \' bz-toast-leave\' : \'\')" '
            f'role="status" bz-attr:id="t.id">'
            # Icon (only when ``t.icon`` is set)
            f'<iconify-icon class="{slots["icon"]}" '
            f'bz-show="t.icon" '
            f"bz-attr:icon=\"'{_ICON_SET}:' + t.icon\" "
            f'style="font-size: 1.25rem"></iconify-icon>'
            # Content : optional title + message
            f'<div class="{slots["content"]}">'
            f'<div class="{slots["title"]}" '
            f'bz-show="t.title" bz-text="t.title"></div>'
            f'<div class="{slots["message"]}" bz-text="t.message"></div>'
            f'</div>'
            # The toast's action, when it has one: it runs and goes.
            f'<button type="button" class="{slots["action"]}" bz-show="t.action" '
            f'bz-text="t.action && t.action.label" bz-on:click="act(t, $el)"></button>'
            # Dismiss button
            f"{dismiss}"
            f'</div>'
            f'</template>'
            f'</div>'
            f'</div>'
        )
        stacks.append(stack)

    # ``class="contents"`` makes the wrapper layout-transparent so the
    # six fixed-positioned stacks anchor to the viewport, not to us.
    # NOTHING ELSE goes in this class : transform / opacity utilities
    # on a ``display: contents`` element create a containing block for
    # ``position: fixed`` descendants in some browsers, AND their
    # ``--tw-*`` custom properties inherit to children. Both produce
    # visible layout pollution (the "horizontal cascade" trap).
    #
    # ``bz-data`` builds the toaster's local scope (one bucket per
    # position) ; ``bz-init`` wires the ``bz:notify`` subscription so
    # every server / client notification lands in ``show``.
    return (
        '<div id="bz-notification-root" class="contents" '
        'bz-data="$bz.notification.makeScope()" '
        "bz-init=\"document.addEventListener('bz:notify', "
        '(e) => show(e.detail))">'
        + "".join(stacks)
        + '</div>'
    )


def serialise_pending(notifications: list[dict[str, Any]]) -> str:
    """Render the pending toast queue into a ``<bz-patch>`` block (V3).

    Returns the empty string when the queue is empty so the partial
    render can append it unconditionally without trailing whitespace.

    Output shape : one ``<bz-patch>{"patches":{"_notifications":[…]}}``
    tag. The bridge (``bridge.js``) recognises the reserved
    ``_notifications`` key and forwards each entry to ``$bz.notify`` (a
    ``bz:notify`` DOM event), which the toaster's ``bz-init``
    subscription catches and pushes through ``show``. Replaces the V2
    ``#bz-script-outbox`` inline-``<script>`` injection.
    """
    if not notifications:
        return ""
    from bretzel.core.escape import escape_inline_json
    from bretzel.runtime.protocol import PATCH_TAG_NAME

    payload = escape_inline_json(
        json.dumps(
            {"patches": {"_notifications": list(notifications)}},
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    return f"<{PATCH_TAG_NAME}>{payload}</{PATCH_TAG_NAME}>"
