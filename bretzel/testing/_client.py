"""The little of the client a visitor reads without JavaScript.

Two things, both written by the framework itself, so both of a known
shape: an expression of the client algebra (``state.name.strip() == ""``,
rendered ``($bz.py.strip($bz.state…) === "")``), and the numbers a
component leaves as data in its ``bz-data`` (``_max: 50.0``).

Anything else — a method of a component's scope (``_atMax()``), a
formatted number — is a browser's, and is said not to be known.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from typing import Any

from bretzel.runtime.protocol import BZ_ATTR_PREFIX, BZ_DATA_PREFIX
from bretzel.testing._dom import Element

BOUND_DISABLED = BZ_ATTR_PREFIX + "disabled"
#: A value of the client store: ``$bz.state.<Class>.<key>.<field>``.
STORE_PATH = re.compile(r"\$bz\.state\.([\w]+\.[\w]+\.[\w]+)")
#: The words the algebra writes (``bretzel/state/scopes/client.py``).
_TOKEN = re.compile(
    r'\s*(?:(?P<text>"(?:[^"\\]|\\.)*")'
    rf"|(?P<path>{STORE_PATH.pattern})"
    r"|\$bz\.py\.(?P<helper>\w+)(?=\()"
    r"|(?P<word>true|false|null)\b"
    r"|(?P<number>\d+(?:\.\d+)?)"
    r"|(?P<sign>===|!==|&&|\|\||<=|>=|[!<>()+\-*/,\[\]]))\s*"
)
_WORDS = {"true": "True", "false": "False", "null": "None",
          "===": "==", "!==": "!=", "&&": " and ", "||": " or ", "!": " not "}


def _text(value: Any) -> str:
    return "" if value is None else str(value)


#: The part of ``$bz.py`` (``runtime/_src/py.js``) a condition is made of.
_HELPERS: dict[str, Callable[..., Any]] = {
    "eq": lambda a, b: a == b,
    "truth": bool,
    "and_": lambda a, b: a and b,
    "or_": lambda a, b: a or b,
    "mod": lambda a, b: a % b,
    "len": lambda v: len(v or ""),
    "contains": lambda v, x: x in (v or ()),
    "strip": lambda v: _text(v).strip(),
    "lower": lambda v: _text(v).lower(),
    "upper": lambda v: _text(v).upper(),
    "startswith": lambda v, s: _text(v).startswith(s),
    "endswith": lambda v, s: _text(v).endswith(s),
}


def evaluate(expression: str, store: Mapping[str, Any]) -> Any:
    """What ``expression`` gives on ``store``; ``ValueError`` when it holds
    more than the algebra's own words."""
    out, at = [], 0
    while at < len(expression):
        m = _TOKEN.match(expression, at)
        if m is None:
            raise ValueError(expression)
        at = m.end()
        if m["text"]:
            out.append(repr(json.loads(m["text"])))
        elif m["path"]:
            out.append(f"store({STORE_PATH.match(m['path'])[1]!r})")
        else:
            word = m["helper"] or m["word"] or m["number"] or m["sign"]
            out.append(_WORDS.get(word, word))
    try:
        # Only the tokens above reach it: no name but ``store`` and the helpers.
        return eval("".join(out), {"__builtins__": {}, "store": store.get, **_HELPERS})
    except Exception as exc:
        raise ValueError(expression) from exc


def scope_source(el: Element) -> str:
    """The ``bz-data`` of the component that holds ``el``."""
    return next((a.attrs[BZ_DATA_PREFIX] for a in el.ancestors() if BZ_DATA_PREFIX in a.attrs), "")


def written_path(el: Element) -> str | None:
    """The client store value the component of ``el`` writes, if any."""
    m = re.search(rf"\b_write\(v\) \{{ {STORE_PATH.pattern} = v;", scope_source(el))
    return m[1] if m else None


def scope_number(el: Element, name: str) -> float | None:
    """A number of the component's data (``_max: 50.0``), ``None`` when unset."""
    m = re.search(rf"\b{name}: (-?\d+(?:\.\d+)?)", scope_source(el))
    return float(m[1]) if m else None
