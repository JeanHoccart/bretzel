"""Rule: an app does not drive the transport by hand.

The charter (CLAUDE.md, principle 2) keeps the transport boundary
runtime-only. An app declares an ``on_<event>=`` handler and the base
layer emits the **signed** POST (HMAC + timestamp + client-state
snapshot) through ``action_attrs``. Writing an ``hx-post`` by hand
produces a request that has none of that: it will be refused, or worse,
it will bypass a protection one believed was in place.

Two forms, because both reach the DOM:

- the ``hx_post=…`` kwarg — the base layer has a declared passthrough for
  ``hx-``, so it goes out verbatim and **does not raise**;
- the ``attrs={"hx-post": …}`` key — same path, different spelling.

One form is NOT transport: ``hx-trigger`` on a call that declares an
``on_<event>=`` handler. The request is still the base layer's, signed;
only WHEN it fires changes — ``"click, every 30s"``. Flagging it would say
"the request will go out without the signature", which is false. Without
a handler, an ``hx-trigger`` starts nothing of the framework's: still
flagged.

Unless that trigger is one the framework writes itself, from a kwarg:
``intersect`` / ``revealed`` (the element comes on screen) is
``on_visible=``, and a key listened to from elsewhere
(``keydown[ctrlKey&&key=='k'] from:body``) is ``keyshortcuts=``. Flagged
with the kwarg to write — one way to do each thing.

Nor is ``hx-boost="false"``: it sends nothing, it TAKES a link out of the
boost (a CSV download must be a real navigation).

A few framework components drive the swap engine directly, and that is
accepted: the list is frozen in
``tests/consistency/test_raw_htmx_stays_in_the_allowlist.py``, with the
charter's rule — "a new component that needed it must first push the
usage into a runtime helper". **That permission is the framework's, not
the apps'**: an app has no helper to write, it has a handler to declare.
"""

from __future__ import annotations

import ast
import re

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding

RULE = "hand-written-transport"

_HINT = (
    "Declare `on_<event>=my_handler`: the base layer sets the `hx-post` "
    "with its HMAC signature. A hand-written POST has none."
)


#: The hand-written triggers a kwarg writes: what the trigger does, and the
#: kwarg that does it.
_BY_A_KWARG = (
    (re.compile(r"(?:^|[\s,])(?:intersect|revealed)\b"),
     "fires when the element comes on screen",
     "`on_visible=my_handler` — the same handler as `on_click=`, for a "
     "\"Load more\" row"),
    (re.compile(r"(?:^|[\s,])key(?:down|up|press)\b[^,]*\bfrom:"),
     "listens to a key pressed anywhere",
     "`keyshortcuts=\"Control+K Meta+K\"` on the element that acts — a field "
     "takes the focus, the rest is clicked"),
)


def _by_a_kwarg(trigger: str) -> tuple[str, str] | None:
    """``(what it does, the kwarg)`` for a hand-written trigger a kwarg
    covers; ``None`` otherwise."""
    return next(((does, kwarg) for pattern, does, kwarg in _BY_A_KWARG
                 if pattern.search(trigger)), None)


def _hx_name(raw: str) -> str | None:
    """``hx_post`` / ``hx-post`` → ``hx-post``. Sinon ``None``."""
    normalised = raw.replace("_", "-")
    return normalised if normalised.startswith("hx-") else None


def check(module: Module) -> list[Finding]:
    findings: list[Finding] = []
    for node in module.nodes:
        if not isinstance(node, ast.Call):
            continue
        handled = any(k.arg and k.arg.startswith("on_") for k in node.keywords)

        def judge(attr: str, value: ast.expr, line: int, *, handled: bool = handled) -> None:
            if (attr == "hx-trigger" and isinstance(value, ast.Constant)
                    and isinstance(value.value, str) and (instead := _by_a_kwarg(value.value))):
                findings.append(_by_kwarg_finding(module, line, value.value, *instead))
                return
            if handled and attr == "hx-trigger":
                return
            opt_out = isinstance(value, ast.Constant) and value.value in ("false", False)
            if not (attr == "hx-boost" and opt_out):
                findings.append(_finding(module, line, attr))

        for keyword in node.keywords:
            if keyword.arg and (attr := _hx_name(keyword.arg)):
                judge(attr, keyword.value, keyword.value.lineno)
            if keyword.arg == "attrs" and isinstance(keyword.value, ast.Dict):
                for key, value in zip(keyword.value.keys, keyword.value.values, strict=True):
                    if (
                        isinstance(key, ast.Constant)
                        and isinstance(key.value, str)
                        and (attr := _hx_name(key.value))
                    ):
                        judge(attr, value, key.lineno)
    return findings


def _by_kwarg_finding(module: Module, line: int, trigger: str, does: str, kwarg: str) -> Finding:
    return Finding(
        rule=RULE,
        path=module.path,
        line=line,
        message=f"`hx-trigger: {trigger}` written by hand {does}: a kwarg writes it.",
        hint=f"Write {kwarg}.",
    )


def _finding(module: Module, line: int, attr: str) -> Finding:
    return Finding(
        rule=RULE,
        path=module.path,
        line=line,
        message=(
            f"`{attr}` written by hand: the request will go out WITHOUT "
            f"the HMAC signature nor the protocol headers the base layer "
            f"adds."
        ),
        hint=_HINT,
    )
