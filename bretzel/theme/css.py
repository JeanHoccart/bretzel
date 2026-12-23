"""Full ``theme.css`` generator.

What :func:`generate_theme_css_full` produces is the file Lightning CSS
ingests as its entry point — it carries the ``@import "tailwindcss"``,
the ``@theme`` block (color tokens), dark-mode overrides, scrollbar
styles, the body-autofill fix carried over from v1, and a tiny
transition rule for smooth theme swaps.

Pure functions ; the result is cached on the :class:`Theme` instance
at startup and served from memory thereafter.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Final
from urllib.parse import quote

from bretzel.runtime.protocol import DATA_BZ_SCROLLING, ROUTE_FONTS
from bretzel.theme.bridges import generate_color_bridges
from bretzel.theme.config import ScrollbarConfig
from bretzel.theme.palette import Palette
from bretzel.theme.sources import (
    all_source_roots,
    generate_source_directives,
)
from bretzel.theme.tailwind import (
    generate_safelist_comment,
    generate_theme_css,
)

# A scrollbar color reference accepts ``"<color-name>"`` or
# ``"<color-name>/<opacity-pct>"``. Tailwind v4 stores each
# ``--color-X`` as a full ``rgb(...)`` expression, so we cannot wrap
# ``var(--color-X)`` in another ``rgb()`` — that nests two ``rgb()``
# calls and the browser falls back to ``auto``. Instead we hand back
# the bare var for solid colors and a ``color-mix()`` form for
# opacity-modulated ones.
_REF_RE = re.compile(r"^([a-z][a-z0-9_-]*)(?:/(\d{1,3}))?$")


def _resolve_color_expression(value: str, palette: Palette) -> str:
    """Translate a scrollbar color spec into a usable CSS color value.

    Accepts :

    - ``"muted/30"`` → ``"color-mix(in srgb, var(--color-muted) 30%, transparent)"``.
    - ``"primary"`` → ``"var(--color-primary)"``.
    - ``"#abcdef"`` → ``"#abcdef"`` (passes straight through).
    - ``"transparent"`` / ``"currentColor"`` → preserved literally.
    - Anything else → preserved literally (CSS expressions, etc.).
    """
    if value.startswith("#") or value in {"transparent", "currentColor", "inherit"}:
        return value
    match = _REF_RE.match(value)
    if not match:
        return value
    color, opacity_str = match.group(1), match.group(2)
    css_class = palette.bg_class(color)  # raises ThemeError on unknown
    if opacity_str is None:
        return f"var(--color-{css_class})"
    pct = max(0, min(100, int(opacity_str)))
    return f"color-mix(in srgb, var(--color-{css_class}) {pct}%, transparent)"


# ───────────────────────────────────────────────────────────────────────────
# Scrollbar
# ───────────────────────────────────────────────────────────────────────────


def generate_scrollbar_css(scrollbar: ScrollbarConfig, palette: Palette) -> str:
    """Build the scrollbar rules: ``::-webkit-scrollbar`` for Chromium and
    Safari, the standard properties for Firefox only.

    ⚠️ The standard properties stay inside
    ``@supports not selector(::-webkit-scrollbar)`` (Firefox alone): in
    Chrome 121+ they switch the ``::-webkit-scrollbar`` rules off — why,
    in ``tests/consistency/test_standard_scrollbar_properties_stay_out_of_chromium.py``.

    ``show="hover"`` paints the thumb transparent at rest and gives it its
    colour on ``:hover`` (the pointer is over the region that scrolls, or
    over one of its descendants) and under ``DATA_BZ_SCROLLING``, which the
    runtime sets while the region scrolls — the wheel is covered by
    ``:hover``, a finger or a key by the attribute. The bar keeps its
    width at rest : nothing moves when it appears.

    Everything sits in ``@layer base`` so that a component's own utility
    (``[scrollbar-width:none]``, ``[&::-webkit-scrollbar]:h-1.5``) wins,
    as utilities win over a default everywhere else.
    """
    width = scrollbar.width
    track = _resolve_color_expression(scrollbar.track, palette)
    thumb = _resolve_color_expression(scrollbar.thumb, palette)
    thumb_hover = _resolve_color_expression(scrollbar.thumb_hover, palette)
    on_demand = scrollbar.show == "hover"
    rest_thumb, rest_track = ("transparent", "transparent") if on_demand else (thumb, track)

    # The ``border + background-clip: content-box`` trick (V1 idiom) shrinks
    # the visible thumb inwards from the scrollbar's box edges. With a 4px
    # default width and a 1px transparent border on each side, the visible
    # thumb is 2px — discreet without disappearing entirely (a 2px border
    # would eat the entire width).
    # ``-button`` + ``-corner`` are explicitly neutralised so the OS chrome
    # doesn't sneak arrow caps or a frame square back in.
    prelude: list[str] = []
    firefox = [f"    * {{ scrollbar-width: thin; scrollbar-color: {rest_thumb} {rest_track}; }}"]
    webkit = [
        f"  ::-webkit-scrollbar {{ width: {width}; height: {width}; }}",
        f"  ::-webkit-scrollbar-track {{ background: {rest_track}; }}",
        "  ::-webkit-scrollbar-thumb {",
        f"    background-color: {rest_thumb};",
        "    border-radius: 9999px;",
        "    border: 1px solid transparent;",
        "    background-clip: content-box;",
        "  }",
    ]
    if on_demand:
        shown = (":hover", f"[{DATA_BZ_SCROLLING}]")
        # ⚠️ Chromium re-resolves an element's ``::-webkit-scrollbar-*``
        # styles only when the element's OWN style changes. The pseudo
        # rules below match on hover, but nothing on the element itself
        # depended on ``:hover``, so the bar stayed transparent under the
        # pointer (measured, Chromium 147: shown while scrolling, never on
        # hover). ``--bz-scrollbar-shown`` is that change, and nothing reads
        # it. Registered NON-inherited, so a hover restyles the element
        # alone, not its whole subtree.
        trigger = "--bz-scrollbar-shown"
        prelude = [f'@property {trigger} {{ syntax: "<number>"; inherits: false; initial-value: 0; }}']
        firefox.append(f"    {', '.join(shown)} {{ scrollbar-color: {thumb} {track}; }}")
        webkit = [
            f"  {', '.join(shown)} {{ {trigger}: 1; }}",
            *webkit,
            f"  {', '.join(sel + '::-webkit-scrollbar-track' for sel in shown)} {{ background: {track}; }}",
            f"  {', '.join(sel + '::-webkit-scrollbar-thumb' for sel in shown)} {{ background-color: {thumb}; }}",
        ]
    rules = [
        "/* scrollbar */",
        *prelude,
        "@layer base {",
        "  @supports not selector(::-webkit-scrollbar) {",
        *firefox,
        "  }",
        *webkit,
        f"  ::-webkit-scrollbar-thumb:hover {{ background-color: {thumb_hover}; }}",
        "  ::-webkit-scrollbar-button { display: none; }",
        "  ::-webkit-scrollbar-corner { background: transparent; }",
        "}",
    ]
    return "\n".join(rules) + "\n"


# ───────────────────────────────────────────────────────────────────────────
# Static fragments
# ───────────────────────────────────────────────────────────────────────────


# Chromium and Safari swap autofilled inputs to
# their own yellowish background AND their own whitish border, both
# ignoring Tailwind classes. Our fix **restores the input default**
# without changing the design :
#
# - **Fill** : paint a SUBTLE inverse tint of ``--color-interface``
#   (8% ``--color-text`` mixed in) via the ``-webkit-box-shadow inset``
#   trick. The autofilled field reads as gently elevated against a
#   typed one — light in dark mode, slightly darker in light mode —
#   so the user can tell at a glance which fields the browser filled
#   without breaking the calm aesthetic. ``--color-text`` is the
#   auto-derived foreground so the tint inverts the mode correctly.
# - **Border** : force ``color-mix(... var(--color-text) 10%, transparent)``
#   (= Tailwind ``border-text/10``, the input theme default), because
#   Chrome's UA stylesheet on ``:-webkit-autofill`` paints a lighter
#   border by default that doesn't match a typed input.
# - **Text** : ``-webkit-text-fill-color: var(--color-text)`` so the
#   value reads in the palette colour instead of Chrome's default black.
#
# Focus chrome (``focus:border-{bg_color}`` + ``focus:ring-*``) is NOT
# touched here — Tailwind's classes survive on the autofilled state
# fine (the colored ring + offset stay visible on focus regardless).
# Anything beyond fill / border / text is the component's responsibility.
#
# Tailwind v4 stores ``--color-X`` as a full ``rgb(...)`` expression,
# so we use ``var(...)`` directly — wrapping with another ``rgb()``
# nests two ``rgb()`` calls and the declaration is dropped.
_AUTOFILL_FIX = """\
/* autofill — restore the input defaults Chrome overrides */
input:-webkit-autofill,
input:-webkit-autofill:hover,
input:-webkit-autofill:focus,
input:-webkit-autofill:active,
textarea:-webkit-autofill,
textarea:-webkit-autofill:hover,
textarea:-webkit-autofill:focus,
textarea:-webkit-autofill:active {
  -webkit-text-fill-color: var(--color-text) !important;
  border-color: color-mix(in oklab, var(--color-text) 10%, transparent) !important;
  -webkit-box-shadow: 0 0 0 1000px color-mix(in oklab, var(--color-interface), var(--color-text) 8%) inset !important;
  caret-color: var(--color-text);
}
"""


# Tailwind v3's preflight carried ``button,[role=button]{cursor:pointer}``.
# v4 dropped it — the generated ``@layer base`` contains no ``cursor``
# declaration at all — and Bretzel has only ever run on v4, so every button
# in the catalogue showed the arrow while ``ui.link`` (which declares the
# class itself) showed the hand.
#
# This belongs HERE, not in each component theme. Nine slots that render a
# real ``<button>`` were missing the class — Alert / Notification dismiss,
# Calendar nav + day cell, both date pickers' clear + trigger, FileUpload
# remove — and FIVE of them already declared the ``disabled:`` half. Five
# authors reasoned about the cursor axis, wrote one side, and left the other
# undone : the default is invisible at the call site, so per-component is a
# treadmill, not a fix.
#
# ``@layer base`` is load-bearing. Unlayered, this rule would beat every
# ``cursor-*`` UTILITY (Tailwind v4 ranks unlayered CSS above @layer) and
# override Slider's ``cursor-grab``, Combobox's ``cursor-text``, Card's
# ``aria-disabled:cursor-default``. Inside ``base`` the utilities win, which
# is exactly how v3's preflight behaved.
#
# ``:not(:disabled)`` + ``:not([aria-disabled="true"])`` : a disabled control
# must keep ``cursor-not-allowed`` (cf. the disabled-affordance gate), and
# role-based controls disable via ``aria-disabled``, not the native attr.
_BUTTON_CURSOR = """\
/* button cursor — restore the pointer v3's preflight gave for free */
@layer base {
  button:not(:disabled):not([aria-disabled="true"]),
  [role="button"]:not([aria-disabled="true"]) {
    cursor: pointer;
  }
}
"""


# ``ui.viewport`` takes its frame out of the flow (``fixed inset-0``, cf.
# its theme), so a shell page would leave ``<body>`` with NO in-flow content
# and a box 0 px tall: a click on ``body`` would be refused by Playwright
# ("not visible"), and anything reading the body's size would read zero. A
# body at least as tall as the window changes nothing for a normal page (it
# grows past it) and does not inflate ``html.scrollHeight``, which is what
# ``fixed`` protects.
_BODY_FILLS_THE_WINDOW = """\
/* body fills the window — a viewport shell leaves it no in-flow content */
@layer base {
  body { min-height: 100dvh; }
}
"""


#: Inter, the default ``sans`` (``tailwind.DEFAULT_FONTS``), shipped in
#: ``bretzel/static/fonts`` with its licence: one file per subset, split by
#: ``unicode-range`` (fontsource's), so a French or English page loads the
#: latin file alone and a Polish one adds the extended file. The version is in
#: the name, so the route can cache the files for good.
INTER_FACES: Final[tuple[tuple[str, str], ...]] = (
    ("inter-5.2.8-latin-ext.woff2",
     "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, "
     "U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, "
     "U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF"),
    ("inter-5.2.8-latin.woff2",
     "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, "
     "U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, "
     "U+FEFF, U+FFFD"),
)

# Declared even when the theme names another ``sans``: a face no text uses is
# never downloaded.
_FONT_FACES = "/* Inter — SIL OFL 1.1, bretzel/static/fonts/OFL.txt */\n" + "".join(
    f'@font-face {{ font-family: "Inter"; font-style: normal; font-weight: 100 900; '
    f'font-display: swap; src: url("{ROUTE_FONTS}/{name}") format("woff2"); '
    f"unicode-range: {ranges}; }}\n"
    for name, ranges in INTER_FACES
)


# Signal to the browser which scheme its **native widgets** should
# render in : autofill / password-manager preview borders, native
# scrollbars, OS-painted selection, the autofill yellow flash. Without
# this declaration Chrome paints all native UI in light mode regardless
# of the page background — so an autofilled or password-previewed
# field in dark mode gets a whitish border that no author CSS can
# override (the state is ``:-internal-autofill-previewed``, which is
# UA-only). Bretzel toggles dark mode by adding ``.dark`` on
# ``<html>`` ; mirror that exactly here so the browser tracks the
# same boundary.
_COLOR_SCHEME = """\
/* color-scheme — propagate light/dark intent to browser-native UI */
:root {
  color-scheme: light;
}
.dark {
  color-scheme: dark;
}
"""


# Without an explicit rule, browsers fall back to the OS highlight
# (Windows blue), which clashes with any non-blue preset and is
# unreadable in dark mode. Tinting with ``--color-text`` (the
# auto-derived foreground) guarantees contrast against any background
# the preset paints — same approach as macOS / Firefox defaults. We
# avoid ``--color-primary`` because it goes muddy on green/orange
# presets and selection should read as "selected", not "themed".
#
# The autofill block below re-asserts the rule with stronger opacity
# inside ``:-webkit-autofill`` inputs : the autofill fix paints an
# opaque ``-webkit-box-shadow`` inset, which sits ABOVE a normal
# ``::selection`` background and hides it. ``-webkit-text-fill-color``
# also wins over ``color: inherit`` on Chromium, so we don't override
# the foreground in that branch — selected text stays the autofill
# text color, only the background tint changes.
_SELECTION = """\
/* text selection — neutral tint that tracks --color-text */
::selection {
  background-color: color-mix(in oklab, var(--color-text) 20%, transparent);
  color: inherit;
}
input:-webkit-autofill::selection,
textarea:-webkit-autofill::selection {
  background-color: color-mix(in oklab, var(--color-text) 35%, transparent);
}
"""


# Collapsed desktop rail: an icon-only 64px strip wants NO visible scrollbar
# (the 4px gutter offsets the centred icons and reads as noise at that width —
# cf. VS Code's activity bar). We simply HIDE the scrollbar there so the icon
# column stays perfectly centred (no reserved gutter); scroll still works via
# wheel / trackpad. No overflow fade — a clean, empty rail matches the
# framework's minimal aesthetic. Scoped to ``[data-open=false]`` + ``md:`` so
# the expanded sidebar and the mobile drawer keep the normal thin scrollbar.
# Hook class: ``bz-rail-scroll`` on the sidebar's scroll region (see sidebar
# theme ``scroll`` slot). ``scrollbar-width:none`` covers Firefox + Chromium
# 121+; ``::-webkit-scrollbar{display:none}`` is the Safari (< 18.2) fallback.
#
# ⚠️ The attribute is ``data-collapse``, the one the Sidebar emits; on any
# other, the rule would match NOTHING and the collapsed rail would render
# its scrollbar. Nothing raises when a CSS selector stops matching: the
# ``test_css_selectors_match_the_catalogue`` gate says so.
_RAIL_SCROLL = """\
/* collapsed rail : hidden scrollbar (centred icon column, no reserved gutter) */
@media (min-width: 768px) {
  aside[data-collapse="rail"][data-open="false"] .bz-rail-scroll {
    scrollbar-width: none;
  }
  aside[data-collapse="rail"][data-open="false"] .bz-rail-scroll::-webkit-scrollbar {
    width: 0;
    display: none;
  }
}
"""

# The GENERIC counterpart of ``_RAIL_SCROLL``: "this element scrolls, but
# does not show its bar". The sidebar's rail keeps a rule of its own
# because its one is CONDITIONAL (collapsed only, ``md:`` only), which a
# static class cannot express; this one is unconditional and serves any
# element that provides its own navigation.
#
# ⚠️ Why a real CSS class and not an arbitrary Tailwind utility
# (``[scrollbar-width:none] [&::-webkit-scrollbar]:hidden``): the production
# binary emits both forms, but the dev mode's BROWSER compiler handles
# neither. In **DEV**, neither rule would exist in the page's sheets, and the
# theme's bar would show on platforms that draw a classic one (Windows,
# Linux) — invisible in headless Chromium, which uses overlay bars. The
# arbitrary variant's
# ``&`` is furthermore escaped as ``&amp;`` in the HTML attribute.
#
# The class works on BOTH sides, where the arbitrary form only exists in
# production. A class that applies only half the time depending on the mode
# is worse than a named hook.
_NO_SCROLLBAR = """\
/* scrolls without showing its bar (the component provides its navigation) */
.bz-no-scrollbar {
  scrollbar-width: none;
}
.bz-no-scrollbar::-webkit-scrollbar {
  width: 0;
  height: 0;
  display: none;
}
"""


# ───────────────────────────────────────────────────────────────────────────
# Drag preview — the node that follows the pointer
# ───────────────────────────────────────────────────────────────────────────
#
# A CSS hook, not a theme slot, and the reason is structural: this node
# is **created by the runtime** (``dnd.js`` clones the grabbed item),
# so no Python render ever goes through it. A Tailwind class composed
# for it from JS would be assembled outside the scanner: it would exist
# only in dev and disappear in production.
#
# The positioning (``left`` / ``top`` / ``width``) stays inline: it is
# recomputed on every ``pointermove`` and has no business in a sheet.
# What lives here is what does NOT move — taking it out of flow, the
# "lifted" shadow, and above all ``pointer-events: none``: without it
# ``elementFromPoint`` would see only the preview, glued under the
# cursor, and the card would never land anywhere.
_DRAG_PREVIEW = """\
/* the clone that follows the pointer during a drag (created by the runtime) */
.bz-drag-preview {
  position: fixed;
  z-index: 9999;
  pointer-events: none;
  margin: 0;
  box-shadow: 0 12px 28px -8px rgb(0 0 0 / 0.35);
  transform: scale(1.02);
  transform-origin: center;
  opacity: 0.95;
}
@media (prefers-reduced-motion: reduce) {
  .bz-drag-preview { transform: none; }
}
"""


_REDUCED_MOTION = """\
/* "Reduce motion" (the system setting): no transition anywhere — every
   state lands at once. ONE rule, here, rather than a motion-safe: on
   each of ~90 transitions: until 2026-11-05 the charts, the toasts, the
   busy state and the drag preview honoured the setting, while dialogs,
   drawers, accordions, the sidebar and every panel's fade ignored it.
   The keyframes that say "working" (spinner, skeleton, busy) are not
   transitions and keep turning: a still spinner says nothing. */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { transition-duration: 0s !important; transition-delay: 0s !important; }
}
"""


_CHAT = """\
/* ``ui.message_list``: what of an answer is not « written » yet. The text is
   in the page, whole; the runtime moves this highlight's start along it
   (message_list.js), so nothing in the server's DOM is touched. */
::highlight(bz-unwritten) { color: transparent; }
/* ``ui.message_input``: the bars beside the microphone while it listens. They
   say "working", as a spinner does: kept under "reduce motion". */
@keyframes bz-voice-wave { 0%, 100% { transform: scaleY(.3); } 50% { transform: scaleY(1); } }
"""


_ICON_BOX = """\
/* An icon keeps its 1em box while its glyph is not drawn yet: until the
   web component renders, its host is EMPTY, so the label next to it sat
   one icon to the left and jumped when the icon appeared. ``min-``, not a
   fixed size: a wider glyph still takes its own width. */
iconify-icon[icon]:not([icon=""]) {
  min-width: 1em;
  min-height: 1em;
}
/* Before its script runs, the host is an unknown element, so INLINE: the
   minimum sizes above do not apply to it, and the label still jumped
   (screenshot of 2026-10-23). ``:where`` weighs nothing, so a ``hidden``
   or ``inline-flex`` class on the icon still wins. */
:where(iconify-icon:not(:defined)) {
  display: inline-block;
}
"""


#: A small spinner for a text field: a background image, so it needs no
#: element of its own. Grey at mid-opacity reads on both themes; an image
#: cannot take ``currentColor``.
#: The busy states draw ``ui.spinner``'s ring — one look for « waiting ».
#: Held by ``tests/consistency/test_busy_draws_the_spinner.py``.
#: ``ui.spinner``'s ``animate-spin``: Tailwind's ``spin``, 1 s, linear.
SPINNER_TURN = "1s linear infinite"
#: A field draws its ring as a BACKGROUND image, which cannot read the
#: theme's colours: a neutral grey, three quarters of the ring, the top
#: quarter left open (``border-t-transparent``: from 10:30 to 1:30).
_FIELD_SPINNER = quote(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
    "stroke='#888' stroke-width='3'><circle cx='12' cy='12' r='9' "
    "stroke-dasharray='42.41 14.14'><animateTransform attributeName='transform' "
    "type='rotate' from='-45 12 12' to='315 12 12' dur='1s' "
    "repeatCount='indefinite'/></circle></svg>",
    safe="",
)

_BUSY = f"""\
/* The automatic busy state: the runtime sets the bz-busy class on a
   trigger whose request is still unanswered after 200 ms, and on a zone
   it asks again (runtime bridge.js). Each shape keeps its size, so
   nothing around it moves. ``loading=False`` renders "off" instead. */
@keyframes bz-busy-spin {{ to {{ transform: rotate(360deg); }} }}
@keyframes bz-busy-pulse {{ 50% {{ opacity: .4; }} }}
@layer base {{
  .bz-busy {{ cursor: progress; }}
  /* The spinner is placed against the button; a utility that positions
     it otherwise (absolute, fixed…) still wins, from its layer. */
  button.bz-busy {{ position: relative; }}
}}
/* A button: its content hides — its width stays — and a spinner in its
   own colour takes the middle. The label is often bare text, which no
   ``> *`` reaches: its glyphs go transparent, while ``color`` — so the
   spinner's ``currentColor`` — stays. */
button.bz-busy {{ -webkit-text-fill-color: transparent; }}
button.bz-busy > * {{ visibility: hidden; }}
button.bz-busy::after {{
  content: "";
  position: absolute;
  inset: 0;
  margin: auto;
  width: 1em;
  height: 1em;
  border: var(--bz-stroke-strong) solid currentColor;
  border-top-color: transparent;
  border-radius: 9999px;
  animation: bz-busy-spin {SPINNER_TURN};
}}
/* A text field: a spinner at the end of its TEXT area — the content box,
   so a clear button sitting in its right padding stays visible. */
input.bz-busy:where(:not([type="checkbox"]):not([type="radio"])) {{
  background-image: url("data:image/svg+xml,{_FIELD_SPINNER}");
  background-repeat: no-repeat;
  background-origin: content-box;
  background-position: right center;
  background-size: 1em 1em;
}}
/* A search field draws its own clear button inside that text area.
   (``:where`` above keeps the general rule light enough to lose here.) */
input[type="search"].bz-busy {{ background-position: right 1.5em center; }}
/* A checkbox, a radio, a switch: the box drawn after the real input pulses. */
input[type="checkbox"].bz-busy ~ *,
input[type="radio"].bz-busy ~ * {{
  animation: bz-busy-pulse 1s ease-in-out infinite;
}}
/* Anything else — a link, a select, a zone asked again — dims. */
.bz-busy:not(button):not(input) {{
  opacity: .6;
  transition: opacity .15s ease-out;
}}
@media (prefers-reduced-motion: reduce) {{
  button.bz-busy::after {{ animation-duration: 1.6s; }}
  input.bz-busy ~ * {{ animation: none; opacity: .6; }}
}}
"""

# ───────────────────────────────────────────────────────────────────────────
# Composer
# ───────────────────────────────────────────────────────────────────────────


_SOURCE_INLINE_RE = re.compile(r'^@source inline\(".*?"\);\s*$\n?', re.M | re.S)
#: The other form: a disk root to scan. A deliberately distinct pattern
#: from the previous one — ``inline(…)`` is not a path, and confusing the
#: two would amount to removing the safelist while believing one is
#: removing a root (or the other way round).
_SOURCE_PATH_RE = re.compile(r'^@source "[^"]*";\s*$\n?', re.M)


def strip_safelist(theme_css: str) -> str:
    """Strip the **scan instructions** from the theme CSS — the
    ``@source inline(...)`` safelist and the ``@source "<dir>"`` roots.

    Both exist only for the PRODUCTION compiler, which reads source
    files. The dev mode's browser compiler reads the live DOM, where the
    classes are already resolved: the safelist changes nothing in what it
    produces and weighs down every page, and a **disk**
    root literally makes no sense in a browser — ignored at best, a
    compilation error in the page at worst.

    The name stayed singular because the caller is unique and its need
    has not changed: ``_theme_css_inline`` wants the theme WITHOUT what
    only addresses the disk compiler.
    """
    return strip_scan_roots(_SOURCE_INLINE_RE.sub("", theme_css, count=1))


def strip_scan_roots(theme_css: str) -> str:
    """Strip the ``@source "<dir>"`` roots — and NOTHING else.

    Two callers, two reasons not to let an absolute path out:

    - the CSS inlined in dev, where a disk path makes no sense to the
      browser compiler (cf. :func:`strip_safelist`, which composes this
      one);
    - the ``/_bretzel/theme.css`` route, served "for inspection" and
      therefore **public**: it would otherwise publish the server's
      installation path in a response anyone can request.

    What the production compiler ingests keeps its roots — that is the
    whole point of
    :func:`~bretzel.theme.tailwind.generate_source_directives`.
    """
    return _SOURCE_PATH_RE.sub("", theme_css)


#: A comment, or an ``@import`` up to its own ``;`` — a font address
#: holds some (``wght@400;700``), between quotes or parentheses.
_IMPORT_RE = re.compile(
    r"""/\*.*?\*/|@import\s+(?:"[^"]*"|'[^']*'|url\([^)]*\))[^;]*;""", re.S | re.I)


def _split_imports(css: str) -> tuple[list[str], str]:
    """The ``@import`` lines of ``css``, and ``css`` without them. A
    browser ignores an ``@import`` that follows a rule: they open the
    sheet, the rest keeps the last word."""
    imports: list[str] = []

    def take(found: re.Match[str]) -> str:
        if found[0].startswith("/*"):
            return found[0]
        imports.append(found[0])
        return ""

    rest = _IMPORT_RE.sub(take, css)
    return imports, rest.strip()


def generate_theme_css_full(
    palette: Palette,
    *,
    scrollbar: ScrollbarConfig | None = None,
    responsive_classes: Sequence[str] = (),
    fonts: Mapping[str, str] | None = None,
    spacing: str | None = None,
    text: Mapping[str, str] | None = None,
    shape: Mapping[str, str] | None = None,
    stroke: str | None = None,
    spacing_layout: Mapping[str, str] | None = None,
    extra_css: str = "",
) -> str:
    """Assemble the full ``theme.css`` Lightning CSS will ingest.

    ``responsive_classes``: the tokens of the graded tables (cf.
    :func:`bretzel.components.dynamic_responsive_classes`), to be closed
    over the breakpoints. Same bridge, same reason.

    **The scan roots are not a parameter.** They come from
    :func:`bretzel.theme.sources.all_source_roots`: the framework
    package, plus what installed packages declare through the
    ``bretzel.scan_roots`` entry point. One more door here — a kwarg, a
    config option — would make two ways of doing the same thing, and the
    wrong one at that: it is the package THAT CARRIES the classes that
    knows where they are, not the app assembling it.

    The ``cwd`` is never declared: Tailwind scans it by itself, and that
    is exactly what masked the bug for the whole time the ``cwd``
    contained the package.

    Sections, in order:

    0. The scan roots (``@source "<dir>";``) — which folders the
       compiler reads to find classes in.
    1. Lightning CSS safelist comment (``@source inline {...}``) —
       keeps every framework class alive even when no source file
       references it literally.
    2. The ``@import + @theme + .dark`` block from
       :func:`generate_theme_css`.
    3. The **colour bridges** (``.bz-c-<name>``) — cf.
       :mod:`bretzel.theme.bridges`. After the ``@theme``/``.dark`` block
       because they READ its variables, before ``extra_css`` because the
       app must be able to redefine a step.
    4. Body-autofill fix.
    5. Button cursor (the pointer v4's preflight no longer gives).
    6. Theme transitions.
    7. ``color-scheme`` (light / dark) so browser-native UI tracks
       the active theme.
    8. Selection highlight (``::selection`` bound to ``--color-primary``).
    9. Collapsed-rail scrollbar hide (keeps the icon column centred).
    10. Scrollbar rules (omitted if ``scrollbar=None``).
    11. ``extra_css`` — the application's CSS way out.

    ``extra_css`` is **the last section, and that is the subject**. All
    those above belong to the framework; this one belongs to the app, so
    it must win the cascade at equal specificity — an escape hatch that
    loses against what it is meant to correct escapes nothing. Utilities
    have that illness when Tailwind orders them itself (``bg-black``
    losing against a theme's ``bg-surface``): here the order is ours, so
    it is decided instead of suffered.

    It goes through the **same** pipeline as the rest — so it is
    compiled, minified, and above all **covered by the sha256
    fingerprint** of ``build.get_or_build_css``: changing a rule
    invalidates the cached ``style.css`` the way changing a colour does.
    CSS injected elsewhere (a ``<style>`` set in the ``<head>``) would
    have had none of those three properties.

    What it makes possible and that no component theming replaces:
    ``@font-face`` (hence self-hosting a font from ``static_dir``),
    ``@keyframes``, ``@supports``, custom properties, and survival CSS
    over third-party markup.
    """
    parts: list[str] = [
        generate_source_directives(all_source_roots()),
        generate_safelist_comment(palette, responsive_classes),
        "",
        generate_theme_css(
            palette,
            fonts=fonts,
            spacing=spacing,
            text=text,
            shape=shape,
            stroke=stroke,
            spacing_layout=spacing_layout,
        ).rstrip(),
        "",
        generate_color_bridges(palette),
        _AUTOFILL_FIX,
        _BUTTON_CURSOR,
        _BODY_FILLS_THE_WINDOW,
        _FONT_FACES,
        _COLOR_SCHEME,
        _SELECTION,
        _RAIL_SCROLL,
        _NO_SCROLLBAR,
        _DRAG_PREVIEW,
        _ICON_BOX,
        _CHAT,
        _BUSY,
        _REDUCED_MOTION,
    ]
    if scrollbar is not None:
        # AFTER the two hiding rules, though order no longer decides: the
        # block sits in ``@layer base``, which every unlayered rule and
        # every utility beats.
        parts.append(generate_scrollbar_css(scrollbar, palette))
    if extra := extra_css.strip():
        imports, extra = _split_imports(extra)
        parts[:0] = imports
        parts.append("/* --- Theme(css=…) — l'app a le dernier mot --- */")
        parts.append(extra)
    return "\n".join(parts) + "\n"
