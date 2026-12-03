"""Rule: a link attribute on a component that does not render a link.

``href`` / ``target`` / ``rel`` / ``download`` are admitted as raw kwargs
because ``tag="a"`` makes them legitimate. On a component whose element
is a ``<span>`` or a ``<div>`` they would do nothing, so the RENDER
refuses them (``universals._refuse_stray_anchor_attrs``) — and the page
answers 500. ``ui.badge("Voir", href="/offre/3")`` passed ``bretzel
check`` that way and broke a Kairos page.

The rule says it at the call site, before anything runs: a component that
does not take ``href=`` as its OWN parameter, whose element is not an
anchor (its declared tag, or a literal ``tag=``), given one of the four.
A computed ``tag=`` is left to the render; ``href=None`` is no link.
"""

from __future__ import annotations

import ast

from bretzel.components.base.attrs import ANCHOR_ATTRS, ANCHOR_TAGS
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
        stray = [kw for kw in node.keywords if kw.arg in ANCHOR_ATTRS - own
                 and not (isinstance(kw.value, ast.Constant) and kw.value.value is None)]
        if not stray:
            continue
        tag = _rendered_tag(node, info.tag)
        if tag is None or tag in ANCHOR_TAGS:
            continue
        attrs = ", ".join(f"`{kw.arg}=`" for kw in stray)
        findings.append(Finding(
            rule=RULE, path=module.path, line=node.lineno,
            message=(
                f"`ui.{name}` renders a <{tag}>, where {attrs} does nothing — "
                f"the render refuses it, and the page answers 500."
            ),
            hint=(
                "Use a component that takes `href=` (ui.link, ui.button, "
                "ui.icon_button, ui.card…), or `tag=\"a\"` if an anchor is "
                "really meant."
            ),
        ))
    return findings
