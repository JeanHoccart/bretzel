"""Rule: a theme that resizes PART of the form controls.

The silence it closes
---------------------

A hand-written size table is a list of the components one thought to
name, and **nothing says it is complete** ::

    Theme(components={
        "input":    {"sizes": {"md": {"input": "h-8 px-3"}}},
        "select":   {"sizes": {"md": {"trigger": "h-8 px-3"}}},
        "combobox": {...},
        # date_picker, number_input, time_picker…: absent
    })

The components named go down, the others keep the default: one screen
ends up with several text-field heights, side by side in the same form.
Only the screen shows it; nothing else can say so.

Why the existing rules do not catch it
--------------------------------------

:mod:`bretzel.lint.rules.sizes` compares the ``size=`` **declared at call
sites**: here they are all at the default, and in agreement with each
other. It is the THEME that separates them, downstream. And
``tests/runtime_js/test_form_controls_share_one_height.py`` measures
height parity **with the shipped theme** — an app that sets its own
leaves its scope.

The invariant defended is the same as that gate's, and it is what makes
``size=`` usable: at an equal step, a form control is one height. A
partial override breaks that silently.

What the rule reads
-------------------

The keys of a ``Theme(components={…})`` that carry a ``sizes``, and the
control family **discovered** by
:func:`~bretzel.introspect.describe_components` — never a table written
here. A nineteenth field therefore enters the rule on its own, as it
enters :mod:`bretzel.lint.rules.sizes`.

⚠️ **And the controls the CORPUS actually uses.** That is what separates
an actionable finding from noise: a theme has no reason to resize a
``ui.otp_input`` no screen displays, and holding it against the theme
would turn a useful rule into an endless list. The pass's corpus is read
by :func:`bretzel.lint.corpus.derived`, so once only whatever the number
of modules.

Without that filter, the rule demands components no screen displays;
with it, it names only the ones the app shows.

If the theme resizes at least one and forgets at least one the app shows,
that is a finding, and it NAMES the missing ones.

⚠️ What the rule does NOT say
-----------------------------

That everybody must be resized. The recommended way out is the OPPOSITE
— name nobody, and move the scale's BASE: Tailwind's whole spacing scale
derives from ``--spacing``, which ``Theme(spacing=…)`` carries. One token
instead of N tables, hence a coverage
that is no longer a list and can no longer be partial. And the shipped
default is ALREADY a tool's: a size table that only tightens probably no
longer has a reason to exist.

Nor does it judge an override that does not touch ``sizes`` — colours,
radii, slots: those move no height.

Nor the case of a theme WITHOUT a corpus — a rule exercised on a single
module has no usage to read, and then judges the whole family. That is
the safe direction: outside ``run``, one finding too many beats a
silence.
"""

from __future__ import annotations

import ast
import pathlib

from bretzel.lint import corpus
from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import ui_name
from bretzel.lint.rules._theme_calls import THEME_CALLABLE, called_name

#: The rule's name, as it appears in a finding.
RULE = "half-overridden-size-step"

#: Built once: an inline ``A | B`` is rebuilt for every node walked.
_ASSIGNMENTS = (ast.Assign, ast.AnnAssign)


def _family() -> frozenset[str]:
    """The form controls that must share one height.

    Read live through introspection: the ``inputs`` family restricted to
    what carries a ``size`` vocabulary. It is the same corpus as
    :mod:`bretzel.lint.rules.sizes`, and for the same reason — a table
    copied into a linter drifts from the code it judges.
    """
    from bretzel.introspect import ComponentInfo

    return frozenset(
        info.ui_name
        for info in corpus.catalogue().values()
        if isinstance(info, ComponentInfo)
        and info.family == "inputs"
        and info.size_values
    )


def _theme_calls(module: Module) -> list[ast.Call]:
    return [
        node
        for node in module.nodes
        if isinstance(node, ast.Call) and called_name(node) == THEME_CALLABLE
    ]


def _module_dicts(module: Module) -> dict[str, ast.Dict]:
    """The module constants that are a literal dict.

    A theme is also written ``Theme(components=COMPONENTS)``, with the
    dict bound to a name. A rule that only accepts the INLINE dict would
    be green on that form, which is the most expensive form of false
    negative: it looks like it works.
    """
    out: dict[str, ast.Dict] = {}
    for node in module.nodes:
        if not isinstance(node, _ASSIGNMENTS):
            continue
        if not isinstance(node.value, ast.Dict):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name):
                out[target.id] = node.value
    return out


def _resized(call: ast.Call, known: dict[str, ast.Dict]) -> tuple[set[str], int]:
    """The components whose ``sizes`` this ``Theme`` redefines."""
    for kw in call.keywords:
        if kw.arg != "components":
            continue
        value_kw = kw.value
        if isinstance(value_kw, ast.Name):
            value_kw = known.get(value_kw.id)
        if not isinstance(value_kw, ast.Dict):
            continue
        names: set[str] = set()
        for key, value in zip(value_kw.keys, value_kw.values, strict=False):
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)):
                continue
            if not isinstance(value, ast.Dict):
                continue
            if any(
                isinstance(k, ast.Constant) and k.value == "sizes"
                for k in value.keys
            ):
                names.add(key.value)
        return names, call.lineno
    return set(), call.lineno


def _apps() -> dict[pathlib.Path, list[Module]]:
    """The corpus's app folders, each with its modules: one look at each
    module's folders for the pass, not one per app."""

    def build() -> dict[pathlib.Path, list[Module]]:
        apps: dict[pathlib.Path, list[Module]] = {
            m.resolved.parent: [] for m in corpus.current() if m.path.name == "main.py"
        }
        for module in corpus.current():
            for folder in module.resolved.parents:
                if folder in apps:
                    apps[folder].append(module)
        return apps

    return corpus.derived("partial_sizes.apps", build)


def _app_root(theme: pathlib.Path) -> pathlib.Path | None:
    """The app folder this theme belongs to, or ``None``.

    Recognised by the presence of a ``main.py`` IN THE CORPUS — not on
    disk: a static rule must discover nothing the pass has not already
    read. We climb from the theme and stop at the first folder carrying
    one.

    ⚠️ Without that split, the rule is useless on a repository with
    several apps: sweeping ``examples/`` in one go puts the playground in
    the same bag, and the playground exercises EVERY component — so any
    theme would have to resize everything. The broad version looks
    stricter and serves nothing.
    """
    folders = _apps()
    for parent in theme.resolve().parents:
        if parent in folders:
            return parent
    return None


def _used_in_theme(theme: pathlib.Path) -> frozenset[str]:
    """The ``ui.<name>`` called in the app this theme belongs to.

    Derived once per app and per pass (cf.
    :func:`bretzel.lint.corpus.derived`): the rule runs on every module,
    the question does not change.
    """
    root = _app_root(theme)
    if root is None:
        return frozenset()

    def build() -> frozenset[str]:
        return frozenset(
            name
            for m in _apps()[root]
            for node in m.nodes
            if isinstance(node, ast.Call) and (name := ui_name(node)) is not None
        )

    return corpus.derived(f"partial_sizes.ui_calls:{root}", build)


def check(module: Module) -> list[Finding]:
    """The themes that resize only part of the family."""
    calls = _theme_calls(module)
    if not calls:
        return []
    family = _family()
    if not family:  # pragma: no cover — introspection is gated elsewhere
        return []
    used = _used_in_theme(module.path)
    if used:
        family = frozenset(family & used)

    findings: list[Finding] = []
    known = _module_dicts(module)
    for call in calls:
        resized, line = _resized(call, known)
        touched = resized & family
        if not touched:
            continue
        forgotten = sorted(family - resized)
        if not forgotten:
            continue
        findings.append(
            Finding(
                rule=RULE,
                path=module.path,
                line=line,
                message=(
                    f"this theme resizes {len(touched)} form control(s) "
                    f"and leaves {len(forgotten)} at the default — "
                    f"{', '.join(forgotten[:4])}"
                    + (" …" if len(forgotten) > 4 else "")
                    + "."
                ),
                hint=(
                    "At an equal step, two controls must be one height: "
                    "that is what makes `size=` usable. A partial table "
                    "breaks the invariant without raising anything "
                    "(measured: four field heights on one screen). Rather "
                    "than lengthening the list, move the scale's BASE: "
                    'Theme(spacing="0.1875rem") for a dense tool. '
                    "Tailwind's whole scale derives from it, so nothing "
                    "can be forgotten."
                ),
            )
        )
    return findings
