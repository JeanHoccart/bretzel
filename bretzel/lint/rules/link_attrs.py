"""Rule: a link attribute on a component that does not render a link.

``href`` / ``target`` / ``rel`` / ``download`` are admitted as raw kwargs
because ``tag="a"`` makes them legitimate. On a component whose element
is a ``<span>`` or a ``<div>`` they would do nothing, so the CONSTRUCTOR
refuses them (``attrs.refuse_stray_anchor_attrs``) — and the page answers
500.

The rule says it before anything runs, with the same judgement
(``attrs.stray_anchor_attrs``) on what the source shows: a component that
does not take ``href=`` as its OWN parameter, whose element is not an
anchor (its declared tag, or a literal ``tag=``), given one of the four.
A computed ``tag=`` is left to the constructor; ``href=None`` is no link.
"""

from __future__ import annotations

import ast

from bretzel.components.base.attrs import ANCHOR_ATTRS, ANCHOR_REMEDY, stray_anchor_attrs
from bretzel.lint.corpus import Module, catalogue
from bretzel.lint.report import Finding
from bretzel.lint.rules._app_calls import keyword, ui_name

RULE = "link-attribute-off-a-link"


def _rendered_tag(call: ast.Call, default: str) -> str | None:
    """The tag ``call`` renders: a literal ``tag=``, else the default;
    ``None`` when ``tag=`` is computed."""
    tag = keyword(call, "tag")
    if tag is None:
        return default
    if isinstance(tag, ast.Constant) and isinstance(tag.value, str):
        return tag.value
    return None


def check(module: Module) -> list[Finding]:
    from bretzel.introspect import ComponentInfo

    findings: list[Finding] = []
    for node in module.nodes:
        if not isinstance(node, ast.Call) or (name := ui_name(node)) is None:
            continue
        if not any(kw.arg in ANCHOR_ATTRS for kw in node.keywords):
            continue
        info = catalogue().get(name)
        if not isinstance(info, ComponentInfo):
            continue
        own = {p.name for p in info.params}
        if "href" in own:
            continue
        # ``ui.stat(target=…)`` is the stat's goal, its OWN parameter.
        given = {kw.arg for kw in node.keywords if kw.arg in ANCHOR_ATTRS - own
                 and not (isinstance(kw.value, ast.Constant) and kw.value.value is None)}
        tag = _rendered_tag(node, info.tag)
        if tag is None or not (stray := stray_anchor_attrs(tag, given)):
            continue
        findings.append(Finding(
            rule=RULE, path=module.path, line=node.lineno,
            message=(
                f"`ui.{name}` renders a <{tag}>, where "
                f"{', '.join(f'`{a}=`' for a in stray)} does nothing — the "
                f"constructor refuses it, and the page answers 500."
            ),
            hint=ANCHOR_REMEDY,
        ))
    return findings
