"""Rule: a text is not written in a fill colour.

The silence it closes
---------------------

``classes="text-warning"`` works: the class exists, the text turns yellow.
And it does not read. ``error``, ``warning``, ``primary``… are the colours
one PAINTS with; as an ink they stand at 1.6 to 3.8:1 on their usual
grounds, where a text needs 4.5 (WCAG AA). Nothing says so, and it often
passes in the mode one is working in: the shipped ``primary`` reads on a
light page and not on a dark card.

The readable version of a colour exists, measured per theme and per mode:
the bridge's ``--bz-text`` step. ``ui.text(color="error")`` and
``ui.icon(…, color="error")`` take it; by hand, it is
``bz-c-error text-(--bz-text)``.

What the rule reads
-------------------

Every string the module makes — a class reaches ``classes=`` through a
condition, a table, a function, a theme — docstrings and comments left
out. A raw vivid colour used as an ink is reported however it is spelled:
``hover:text-error``, ``text-ui-tomato/80``, ``text-(--bz-solid)``,
``text-[var(--color-error)]``, ``color: var(--color-error)``.

The ``-foreground`` of a colour passes (it is what one writes ON the
fill), and so does ``marker:``, a list's bullets. ``fill-`` and
``stroke-`` draw, they do not write.

⚠️ What the rule does NOT see
-----------------------------

Whether a ``text-(--bz-text)`` really has a bridge above it, and a colour
spelled in full (``text-[#e6a100]``) or taken from Tailwind
(``text-red-500``).

The framework's own components are held to the same detector, by
``tests/consistency/test_no_vivid_colour_is_an_ink.py``.
"""

from __future__ import annotations

import re

from bretzel.lint.corpus import Module, made_strings
from bretzel.lint.report import Finding
from bretzel.theme.tokens import FOREGROUND_SUFFIX, PALETTE_CLASS_PREFIX, WASH_COLOR_NAMES

RULE = "fill-color-as-text"

#: The palette's names are the app's (``ui-brand-2``), their
#: ``-foreground`` left out: that one is an ink.
_VIVID = "|".join((
    *WASH_COLOR_NAMES,
    rf"{PALETTE_CLASS_PREFIX}(?![\w-]*{FOREGROUND_SUFFIX}(?![\w-]))[A-Za-z0-9][\w-]*",
))
_VARIABLE = rf"--(?:bz-solid|bz-src|color-(?:{_VIVID}))(?![\w-])"
#: Not after a ``/``, ``#`` or ``.``, nor before a ``.``: a path, an anchor.
_RAW_INK = re.compile(
    rf"(?<![\w/#.-])text-(?:(?:{_VIVID})(?![\w.-])"
    rf"|\({_VARIABLE}\)?|\[(?:color:)?var\({_VARIABLE}\)?\]?)"
    rf"|(?<![\w-])color:\s*var\({_VARIABLE}\)?")
_NAMED = re.compile(_VIVID)


def raw_inks(classes: str) -> list[str]:
    """Each place ``classes`` writes in a fill colour, as spelled."""
    return [m.group(0) for m in _RAW_INK.finditer(classes)
            if "marker:" not in classes[:m.start()].rpartition(" ")[2]]


def check(module: Module) -> list[Finding]:
    if "text-" not in module.source and "color:" not in module.source:
        return []
    findings: list[Finding] = []
    for node in made_strings(module.nodes):
        for ink in raw_inks(node.value):
            named = _NAMED.search(ink)
            if named:
                color = named.group(0).removeprefix(PALETTE_CLASS_PREFIX)
                hint = (f"Take the colour's readable step: `color=\"{color}\"` on the component, "
                        f"else `bz-c-{color} text-(--bz-text)` in the classes.")
            else:
                hint = "Take the same bridge's readable step: `text-(--bz-text)`."
            findings.append(Finding(
                rule=RULE,
                path=module.path,
                line=node.lineno,
                message=(f"`{ink}` writes in a FILL colour, made to be painted: as a text it "
                         f"stands at 1.6 to 3.8:1 in the shipped theme, where 4.5 is needed."),
                hint=hint,
            ))
    return findings
