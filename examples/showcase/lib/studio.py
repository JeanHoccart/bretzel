"""The theme store, the widget that paints it, and the code it exports.

Every page of the showcase is painted by ONE client store, ``Studio``.
The shell carries :class:`StudioPaint`, a widget whose module
(``studio_paint.js``) follows every knob, so an identity picked in the
top bar, or a colour moved in ``/studio``, repaints the whole app — the
components never know. The studio page adds the knobs and
:func:`export_expression`, the ``Theme(...)`` to paste into
``core/theme.py``.

Why it sets VARIABLES and calls no server
------------------------------------------

The twelve steps (``--bz-bg``, ``--bz-text``…) are derived in CSS from
``--color-<name>``, the radii from ``--radius-<family>``, every size
from ``--spacing``: changing the sources is enough to repaint the page,
and the browser does it alone.

⚠️ **An injected ``<style>``, not INLINE styles.** Writing
``--color-primary`` as an inline style on ``<html>`` wins against ALL
the rules, hence against the theme's ``.dark`` block: dark mode stopped
working for any colour one touched. An injected sheet carries both
rules, ``:root`` and ``.dark``, and the cascade keeps its job.

⚠️ **What is set here is set HOT. The rest is not here.** Tailwind
inlines a bare number for ``ring-2``, ``duration-150``, ``z-40`` — no
variable carries them, so no knob can move them without recompiling.
The relief (``--shadow-*``) is in the same case today.
"""

import hashlib
import json

from bretzel import AnyWidget
from bretzel.state import ClientState, field
from bretzel.theme import (
    DEFAULT_SEMANTIC_DARK,
    DEFAULT_SEMANTIC_LIGHT,
    DEFAULT_SHAPE,
    DEFAULT_SPACING,
    DEFAULT_STROKE,
    NEUTRAL_STEPS,
    SHAPE_SLOT_NAMES,
    STEP_RULES,
    WASH_COLOR_NAMES,
)

#: The eleven semantic slots and what each one is for. The order is the
#: reading one — the accents first, the planes next.
ROLES: list[tuple[str, str]] = [
    ("primary",    "the brand accent"),
    ("secondary",  "the second accent"),
    ("success",    "what succeeded"),
    ("warning",    "what needs attention"),
    ("error",      "what failed"),
    ("info",       "a neutral piece of information"),
    ("background", "the page"),
    ("surface",    "a panel"),
    ("interface",  "a control's fill"),
    ("text",       "the running text"),
    ("muted",      "the secondary text"),
]

#: (name, role, light default, dark default) — the defaults READ from the
#: framework's palette, never copied: a copy drifts from the shipped
#: colours in silence. A slot that does not swap in dark mode keeps its
#: light value there.
SLOTS: list[tuple[str, str, str, str]] = [
    (name, role, DEFAULT_SEMANTIC_LIGHT[name],
     DEFAULT_SEMANTIC_DARK.get(name, DEFAULT_SEMANTIC_LIGHT[name]))
    for name, role in ROLES
]

#: The colour defaults, DERIVED from :data:`SLOTS` — light mode for the
#: bare field, dark for its ``d_`` twin. One source: two copies of a
#: value drift, and this one would drift in silence.
COLOR_DEFAULTS: dict[str, str] = {
    **{name: light for name, _role, light, _dark in SLOTS},
    **{f"d_{name}": dark for name, _role, _light, dark in SLOTS},
}

#: The font stacks one can pick. Inter first: it ships with Bretzel and is
#: its default ``sans``. The others are system stacks, which fall back
#: cleanly on every OS without a ``@font-face``. Single quotes inside,
#: because the exported code wraps the stack in double quotes.
SYSTEM_STACK = ("ui-sans-serif, system-ui, sans-serif, 'Apple Color Emoji', "
                "'Segoe UI Emoji', 'Segoe UI Symbol', 'Noto Color Emoji'")
FONTS: list[tuple[str, str]] = [
    ("Inter", f"Inter, {SYSTEM_STACK}"),
    ("System", SYSTEM_STACK),
    ("Grotesk", "'Helvetica Neue', Helvetica, Arial, sans-serif"),
    ("Geometric", "'Century Gothic', 'Avenir Next', Avenir, Futura, "
                  "system-ui, sans-serif"),
    ("Humanist", "'Trebuchet MS', 'Gill Sans', 'Lucida Grande', "
                 "system-ui, sans-serif"),
    ("Rounded", "ui-rounded, 'SF Pro Rounded', 'Arial Rounded MT Bold', "
                "system-ui, sans-serif"),
    ("Serif", "ui-serif, Georgia, Cambria, 'Times New Roman', serif"),
    ("Book", "'Palatino Linotype', Palatino, 'Book Antiqua', Georgia, serif"),
    ("Mono", "ui-monospace, SFMono-Regular, Menlo, Consolas, "
             "'Liberation Mono', monospace"),
]

def length(token: str, unit: str) -> float:
    """``"0.625rem"`` → ``0.625`` : a shipped token as a slider's number."""
    if not token.endswith(unit):
        raise ValueError(f"{token!r} is not in {unit}: the slider reads {unit}.")
    return float(token.removesuffix(unit))


#: The shipped spacing step, in rem. The identities write their spacing
#: as multiples of it, so they keep their character when it moves.
STEP = length(DEFAULT_SPACING, "rem")

#: The knobs that are not colours, READ from the framework's tokens: a
#: copy here drifted for three days when the shipped scale moved from
#: 3 px to Tailwind's 4 px (2026-10-23), and the showcase kept painting
#: the old theme over every page. The font is Tailwind's stack, which is
#: what an app gets when its theme says nothing.
SLIDER_DEFAULTS: dict[str, float | str] = {
    "box": length(DEFAULT_SHAPE["box"], "rem"),
    "field_": length(DEFAULT_SHAPE["field"], "rem"),
    "selector": length(DEFAULT_SHAPE["selector"], "rem"),
    "stroke": length(DEFAULT_STROKE, "px"),
    "spacing": STEP,
    # The two other spacing families start where the controls' is: an
    # untouched theme follows ``field`` (``Theme(spacing=…)``, 2026-10-26).
    "space_box": STEP,
    "space_gap": STEP,
    "font": FONTS[0][1],
}

#: Every shipped value, in one block. It is what "Reset" puts back, and
#: the SAME source as the class's defaults — so the button cannot bring
#: things back to a third state.
SHIPPED_DEFAULTS: dict[str, str | float] = {**COLOR_DEFAULTS, **SLIDER_DEFAULTS}

#: A fingerprint of the shipped values. The store persists in the
#: visitor's browser, so a setting saved before the shipped theme moved
#: would repaint every page with a theme that no longer exists: when the
#: fingerprint kept beside it differs, :class:`StudioPaint` resets once.
SHIPPED_FINGERPRINT = hashlib.sha1(
    json.dumps(SHIPPED_DEFAULTS, sort_keys=True).encode()
).hexdigest()[:12]


class Studio(ClientState, persist="local"):
    """The theme being shown. ``persist="local"``: one finds one's theme
    again on coming back, without anything going to the server."""

    primary:    str = field(default=COLOR_DEFAULTS["primary"])
    secondary:  str = field(default=COLOR_DEFAULTS["secondary"])
    success:    str = field(default=COLOR_DEFAULTS["success"])
    warning:    str = field(default=COLOR_DEFAULTS["warning"])
    error:      str = field(default=COLOR_DEFAULTS["error"])
    info:       str = field(default=COLOR_DEFAULTS["info"])
    background: str = field(default=COLOR_DEFAULTS["background"])
    surface:    str = field(default=COLOR_DEFAULTS["surface"])
    interface:  str = field(default=COLOR_DEFAULTS["interface"])
    text:       str = field(default=COLOR_DEFAULTS["text"])
    muted:      str = field(default=COLOR_DEFAULTS["muted"])

    d_primary:    str = field(default=COLOR_DEFAULTS["d_primary"])
    d_secondary:  str = field(default=COLOR_DEFAULTS["d_secondary"])
    d_success:    str = field(default=COLOR_DEFAULTS["d_success"])
    d_warning:    str = field(default=COLOR_DEFAULTS["d_warning"])
    d_error:      str = field(default=COLOR_DEFAULTS["d_error"])
    d_info:       str = field(default=COLOR_DEFAULTS["d_info"])
    d_background: str = field(default=COLOR_DEFAULTS["d_background"])
    d_surface:    str = field(default=COLOR_DEFAULTS["d_surface"])
    d_interface:  str = field(default=COLOR_DEFAULTS["d_interface"])
    d_text:       str = field(default=COLOR_DEFAULTS["d_text"])
    d_muted:      str = field(default=COLOR_DEFAULTS["d_muted"])

    spacing: float = field(default=SLIDER_DEFAULTS["spacing"])
    space_box: float = field(default=SLIDER_DEFAULTS["space_box"])
    space_gap: float = field(default=SLIDER_DEFAULTS["space_gap"])
    box: float = field(default=SLIDER_DEFAULTS["box"])
    field_: float = field(default=SLIDER_DEFAULTS["field_"])
    selector: float = field(default=SLIDER_DEFAULTS["selector"])
    stroke: float = field(default=SLIDER_DEFAULTS["stroke"])
    font: str = field(default=SLIDER_DEFAULTS["font"])


#: The slots whose bridge carries measured text steps — the planes keep
#: the server's (``bridges._SURFACE_SLOTS``).
STEPPED_SLOTS: tuple[str, ...] = tuple(
    name for name, _role, _light, _dark in SLOTS
    if name not in ("background", "surface", "interface")
)


#: ``(radius family, store field)``. The families come from
#: ``SHAPE_SLOT_NAMES``, the tuple ``Theme(shape=…)`` uses: a family
#: added there appears here. ``field`` is a function of
#: ``bretzel.state``, so its store field is called ``field_``.
SHAPE_FIELDS: tuple[tuple[str, str], ...] = tuple(
    (family, "field_" if family == "field" else family)
    for family in SHAPE_SLOT_NAMES
)


class StudioPaint(AnyWidget):
    """Paints the page with the theme the ``Studio`` store holds.

    Every knob is a trait bound to its store field (:func:`paint`): the
    module repaints on ``change:<knob>``, in the browser, with no request.
    The rest is what the module needs to compute the generated colours
    as the server does — the framework's rules, never a copy — and to
    reset a store saved under an older shipped theme."""

    _esm = "studio_paint.js"

    primary: str
    secondary: str
    success: str
    warning: str
    error: str
    info: str
    background: str
    surface: str
    interface: str
    text: str
    muted: str
    d_primary: str
    d_secondary: str
    d_success: str
    d_warning: str
    d_error: str
    d_info: str
    d_background: str
    d_surface: str
    d_interface: str
    d_text: str
    d_muted: str
    spacing: float
    space_box: float
    space_gap: float
    box: float
    field_: float
    selector: float
    stroke: float
    font: str

    #: The colour slots, the slots with measured steps, the vivid colours'
    #: names, ``(radius family, knob)``.
    colors: list
    stepped: list
    washes: list
    shapes: list
    #: ``bridges.STEP_RULES`` and ``neutrals.NEUTRAL_STEPS``.
    rules: dict
    neutrals: list
    #: What a reset writes, and its fingerprint.
    shipped: dict
    fingerprint: str


def paint() -> StudioPaint:
    """The widget, its knobs bound to the store."""
    studio = Studio()
    return StudioPaint(
        **{knob: getattr(studio, knob) for knob in SHIPPED_DEFAULTS},
        colors=[name for name, _role, _light, _dark in SLOTS],
        stepped=list(STEPPED_SLOTS),
        washes=list(WASH_COLOR_NAMES),
        shapes=[list(pair) for pair in SHAPE_FIELDS],
        rules=STEP_RULES,
        neutrals=NEUTRAL_STEPS,
        shipped=SHIPPED_DEFAULTS,
        fingerprint=SHIPPED_FINGERPRINT,
        classes="hidden",
    )


def path(name: str) -> str:
    """A store field's JS path — class, instance key, field."""
    return f"$bz.state.Studio.default.{name}"


def assign_actions(values: dict[str, str | float]) -> list[str]:
    """The client actions that write ``values`` into the store, in one
    gesture — what an ``on_click=`` takes. The persistence follows the
    store: no request, no reload."""
    studio = Studio()
    return [getattr(studio, name).set(value) for name, value in sorted(values.items())]


def reset_actions() -> list[str]:
    """The client actions that put every knob back to the shipped value."""
    return assign_actions(SHIPPED_DEFAULTS)


def rounded(name: str) -> str:
    """The field, rounded to the thousandth.

    A slider with a 0.05 step returns ``0.7500000000000001`` one time in
    twenty: invisible in a sheet, visible in the exported code. Not
    ``round(binding, 3)``: these emitters run at import, with no render
    context, where ``Studio().box`` is a ``float`` and not a binding.
    """
    return f"(Math.round({path(name)} * 1000) / 1000)"


def export_expression() -> str:
    """The code to paste, in a single expression for ``bz-text``.

    It carries EVERYTHING the page sets — an exporter that drops a knob
    produces plausible, incomplete code, the worst failure mode.
    ``test_the_studio_exports_every_knob`` guards it.
    """
    def block(prefix: str) -> str:
        return " + '\\n' + ".join(
            f"'        \"{name}\": \"' + {path(prefix + name)} + '\",'"
            for name, _role, _light, _dark in SLOTS
        )

    shape = " + ', ' + ".join(
        f"'\"{family}\": \"' + {rounded(attr)} + 'rem\"'"
        for family, attr in SHAPE_FIELDS
    )
    return (
        "'Theme(\\n    semantic={\\n' + "
        + block("")
        + " + '\\n    },\\n    semantic_dark={\\n' + "
        + block("d_")
        + " + '\\n    },\\n    shape={' + "
        + shape
        + " + '},\\n    stroke=\"' + "
        + rounded("stroke")
        + " + 'px\",\\n    spacing={\"field\": \"' + "
        + rounded("spacing")
        + " + 'rem\", \"box\": \"' + "
        + rounded("space_box")
        + " + 'rem\", \"gap\": \"' + "
        + rounded("space_gap")
        + " + 'rem\"},\\n    fonts={\"sans\": \"' + "
        + path("font")
        + " + '\"},\\n)'"
    )
