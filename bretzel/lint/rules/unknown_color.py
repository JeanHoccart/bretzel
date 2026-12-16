"""Rule: a ``color=`` that names no colour of the theme.

The silence it closes
---------------------

``ui.badge("Draft", color="neutral")`` passes every static read and
raises at its first render: ``neutral`` has no bridge class, so no
steps, and the framework refuses it rather than draw a bare badge
(:func:`~bretzel.components.base.theme_values.refuse_unknown_color`). The
mistake is seen only once the page runs — by a probe, or by the user.

What the rule reads
-------------------

The same table the refusal reads, :func:`bretzel.theme.bridges.
bridged_color_names`: the semantic names, ``current``, the shipped
palette — and the names the app's own ``Theme(palette={…})`` adds,
anywhere in the pass's corpus (``semantic=`` refuses a name outside its
eleven, ``palette_dark=`` alone adds none). A ``palette=`` it cannot read
(a computed mapping) makes it abstain: any name may be the app's.

Only a literal string ``color=`` on a ``ui.*`` call that takes ``color``;
a computed value is out of reach of a static read.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence

from bretzel.lint.corpus import Module, catalogue, current, derived
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import module_constants, ui_name
from bretzel.lint.rules._theme_calls import THEME_CALLABLE, called_name, dict_items

RULE = "unknown-color"

#: The ``Theme(...)`` argument whose keys add colour names.
_ADDS_COLORS = "palette"


def _shipped() -> frozenset[str]:
    """What ``color=`` accepts in an app that adds no colour."""
    from bretzel.theme import Theme
    from bretzel.theme.bridges import bridged_color_names

    return derived(f"{RULE}.shipped",
                   lambda: frozenset(bridged_color_names(Theme().get_palette())))


def _takes_color() -> frozenset[str]:
    """The ``ui.*`` names whose call takes ``color=``."""
    from bretzel.introspect import ComponentInfo

    return derived(f"{RULE}.takes", lambda: frozenset(
        name for name, info in catalogue().items()
        if isinstance(info, ComponentInfo) and any(p.name == "color" for p in info.params)
    ))


def _declared_in(module: Module) -> set[str] | None:
    """The colour names this module's ``Theme(...)`` add; None when one of
    them cannot be read."""
    names: set[str] = set()
    constants: dict[str, ast.expr] | None = None
    for node in module.nodes:
        if not (isinstance(node, ast.Call) and called_name(node) == THEME_CALLABLE):
            continue
        for kw in node.keywords:
            if kw.arg is None:
                return None
            if kw.arg != _ADDS_COLORS:
                continue
            value = kw.value
            if isinstance(value, ast.Name):
                if constants is None:
                    constants = module_constants(module.tree)
                value = constants.get(value.id, value)
            if isinstance(value, ast.Constant) and value.value is None:
                continue
            if not isinstance(value, ast.Dict):
                return None
            items = dict_items(value)
            if len(items) != len(value.keys):
                return None
            names.update(key for key, _, _ in items)
    return names


def _merge(modules: Sequence[Module]) -> frozenset[str] | None:
    names: set[str] = set()
    for module in modules:
        found = _declared_in(module)
        if found is None:
            return None
        names |= found
    return frozenset(names)


def _declared(module: Module) -> frozenset[str] | None:
    """The names the pass's corpus adds — the current module included,
    which a rule run on its own must still see."""
    corpus = current()
    if not corpus:
        return _merge([module])
    shared = derived(f"{RULE}.declared", lambda: _merge(corpus))
    if shared is None or any(m.tree is module.tree for m in corpus):
        return shared
    own = _declared_in(module)
    return None if own is None else shared | own


def check(module: Module) -> list[Finding]:
    calls = [(name, kw.value) for node in module.nodes
             if isinstance(node, ast.Call) and (name := ui_name(node)) is not None
             for kw in node.keywords
             if kw.arg == "color" and isinstance(kw.value, ast.Constant)
             and isinstance(kw.value.value, str)]
    if not calls:
        return []
    takes = _takes_color()
    shipped = _shipped()
    declared: frozenset[str] | None = None
    findings: list[Finding] = []
    for name, value in calls:
        color = str(value.value)
        if name not in takes or color in shipped:
            continue
        if declared is None:
            declared = _declared(module)
            if declared is None:
                return []
        if color in declared:
            continue
        findings.append(Finding(
            rule=RULE,
            path=module.path,
            line=value.lineno,
            message=(f"`ui.{name}(color={color!r})`: `{color}` is no colour of the theme — "
                     f"the component raises at its first render."),
            hint=(f"The colours: {', '.join(sorted(shipped))}. A brand colour is declared "
                  'once: `Theme(palette={"brand": "#…"})`.'),
        ))
    return findings
