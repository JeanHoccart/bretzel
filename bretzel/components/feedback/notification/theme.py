"""Default theme for the ``ui.notification`` toast helper.

Notification is the only feedback component whose visible DOM is
managed by the runtime (``bretzel/components/feedback/notification/notification.js``)
rather than Python — there's no ``Component`` to mount, no render()
to call. The runtime owns the per-toast chrome.

⚠️ There are **SIX** stacks, not four — ``top``/``bottom`` ×
``left``/``center``/``right`` (cf. ``positions`` below). And it is not
the runtime that "owns" them: their HTML skeleton is generated in Python
(``notification.py::skeleton_html``) and injected into ``<body>`` by the
shell **on every page render**, so present from the first paint. The
runtime only pushes data into the scope.

To keep the styling source-of-truth in Python (Tailwind JIT scans
``.py`` files for class literals ; the app theme module + per-app
overrides apply uniformly), this theme dict is exposed to the
runtime via :func:`runtime_payload` and injected into the shell as
``window.$bz_theme.notification`` on every full page load. The JS
reads from there instead of carrying its own hardcoded maps.

Four variants — ``info`` / ``success`` / ``warning`` / ``error`` —
mirror the Alert family, and are the only values ``color=`` takes: the
JIT constraint forbids dynamic ``bg-{color}/10`` substitution at runtime ;
the four are the pre-compiled set the framework ships. App developers can
override individual entries in the theme to customise the look or
add app-specific variants — Tailwind picks them up at the next
rebuild because the strings still live in ``.py`` files.
"""

from __future__ import annotations

from typing import Any

# ───────────────────────────────────────────────────────────────────
# Theme dict — directly JSON-serialisable for the shell injection.
# ───────────────────────────────────────────────────────────────────

NOTIFICATION_THEME: dict[str, Any] = {
    # Rich-tint chrome — the "colourful tasteful" idiom (Linear /
    # Vercel / Mantine soft). Toasts sit ABOVE existing content for
    # ~4s, so the fill must be OPAQUE, not translucent : ``bg-{c}/20``
    # (opacity) would let the content underneath bleed through the
    # missing 80%. Instead the toast takes the colour's WASH, an opaque
    # blend of the hue into ``--color-surface`` whose dose the theme
    # measures (``--bz-bg``), so it reads coloured-at-a-glance yet
    # fully hides whatever is behind it, in both modes. Legibility is
    # kept by neutral body text (``text-text``) over the wash, with the
    # colour concentrated in the tinted border, the icon, the title and
    # the action.
    #
    # Each variant installs its colour's BRIDGE: the slots below then write
    # the colour's text step (``--bz-text``), which holds 4.5:1 on the wash.
    # The fill colour does not (``text-warning``: 1.8), nor does the app's
    # ``text-primary`` (2.8 on a dark toast).
    "variants": {
        "info":    "bz-c-info bg-(--bz-bg) border-(--bz-border) text-text",
        "success": "bz-c-success bg-(--bz-bg) border-(--bz-border) text-text",
        "warning": "bz-c-warning bg-(--bz-bg) border-(--bz-border) text-text",
        "error":   "bz-c-error bg-(--bz-bg) border-(--bz-border) text-text",
    },
    # Iconify glyph names (lucide set) per variant. Used when the
    # caller doesn't pass an explicit ``icon=``.
    "icons": {
        "info":    "info",
        "success": "circle-check",
        "warning": "triangle-alert",
        "error":   "octagon-x",
    },
    # Anchor classes for each toast stack position. Built into the
    # outer ``<div class="fixed z-50 ...">`` of each corner stack.
    "positions": {
        "top-right":     "top-4 right-4",
        "top-center":    "top-4 left-1/2 -translate-x-1/2",
        "top-left":      "top-4 left-4",
        "bottom-right":  "bottom-4 right-4",
        "bottom-center": "bottom-4 left-1/2 -translate-x-1/2",
        "bottom-left":   "bottom-4 left-4",
    },
    # Slot classes that don't depend on variant — toast root chrome
    # (excluding the bg/border/text from variants), icon wrapper,
    # content stack, title, message, dismiss button. Centralising
    # them here makes per-app tweaks possible without touching the
    # runtime JS.
    "slots": {
        # No animation classes here — the enter keyframe lives in the
        # shell (``_NOTIFICATION_ANIM_STYLE``) and is applied via
        # ``bz-toast-enter`` in ``notification.py``; the leave is instant.
        # ``border`` gives the 1px stroke on all sides ; its colour comes
        # from the variant string (``border-{c}-edge``) merged on top.
        "root": (
            "pointer-events-auto flex items-center gap-3 "
            "rounded-box border-(length:--bz-stroke) px-4 py-3 shadow-lg"
        ),
        "icon": (
            "shrink-0 flex items-center justify-center leading-none text-(--bz-text)"
        ),
        "content": (
            "flex-1 flex flex-col gap-0.5 min-w-0 justify-center"
        ),
        "title": "font-medium text-sm leading-tight text-(--bz-text)",
        "message": "text-sm leading-snug break-words",
        # The toast's one action (``on_action=``): a word
        # before the dismiss cross, in the toast's own colour.
        "action": (
            "shrink-0 rounded-selector px-2 py-1 text-sm font-semibold "
            "text-(--bz-text) hover:bg-(--bz-bg-hover)"
        ),
        "dismiss": (
            "shrink-0 inline-flex items-center justify-center "
            "rounded-selector p-1 text-faint hover:bg-hover "
            "hover:text-text transition-colors"
        ),
        # Outer stack container (the ``fixed`` corner wrapper). The
        # position class is appended at runtime based on the toast's
        # ``position`` field.
        "stack_outer": "fixed z-50 pointer-events-none",
        # Inner column inside the stack — caps width so toasts don't
        # blow past the viewport on mobile.
        "stack_inner": (
            "flex flex-col gap-2 w-[20rem] max-w-[calc(100vw-2rem)]"
        ),
    },
    # Neutral fallback chrome when the runtime is asked for an
    # unknown variant (shouldn't happen with the strict Python API,
    # but defensive against drift between the two sides).
    "neutral": "bg-tint border-line-strong text-text",
}


# Canonical list of the variants the public API accepts. Kept in
# sync with ``NOTIFICATION_THEME["variants"]`` keys — the helper
# validates against this so a typo surfaces immediately.
VARIANTS: tuple[str, ...] = tuple(NOTIFICATION_THEME["variants"].keys())
POSITIONS: tuple[str, ...] = tuple(NOTIFICATION_THEME["positions"].keys())


def runtime_payload() -> dict[str, Any]:
    """Return the theme dict in the exact shape the runtime JS expects.

    The shell injects this as ``window.$bz_theme.notification`` on
    every full page load, before ``runtime.js`` defers itself. The
    JS module reads from there and never carries its own copy of
    the class strings.
    """

    return NOTIFICATION_THEME
