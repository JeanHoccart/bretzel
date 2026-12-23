"""Reading a live Python signature — the shared primitive.

It lives in the framework, with the rest of the engine, so that the
framework, a CLI and third-party tooling can depend on it (a module in
``bretzel/`` cannot import ``examples/``).

Named ``_signature`` and not ``_labels`` — it carries more than labels,
it carries :func:`describe_callable`, which every section of
:mod:`bretzel.introspect` will reuse (state, config, server…). Reuse it
BEFORE re-listing a callable's parameters by hand.
"""

from __future__ import annotations

import inspect
from functools import cache

from bretzel.introspect._param_docs import split_args
from bretzel.introspect.model import CallableInfo, ParamInfo

_PARAM_KIND_LABELS = {
    inspect.Parameter.POSITIONAL_ONLY: "positional",
    inspect.Parameter.POSITIONAL_OR_KEYWORD: "positional",
    inspect.Parameter.KEYWORD_ONLY: "keyword-only",
    inspect.Parameter.VAR_POSITIONAL: "*args",
    inspect.Parameter.VAR_KEYWORD: "**kwargs",
}

REQUIRED_LABEL = "— (required)"


def type_label(hint: object) -> str:
    """A compact, readable label for a resolved type."""
    if hint is None:
        return "?"
    name = getattr(hint, "__name__", None)
    if name:
        return name
    return str(hint).replace("typing.", "")


#: The label of a bare ``object()`` default: a sentinel that tells "not
#: given" apart from ``None``. Its ``repr`` is a memory address, which
#: says nothing to the reader and changes at every run.
NOT_GIVEN = "not given"


def default_label(value: object) -> str:
    """The label of an already-known default value (outside a signature)."""
    return NOT_GIVEN if type(value) is object else repr(value)


@cache
def describe_callable(fn: object) -> CallableInfo:
    """Read a callable's live signature.

    Cached on ``fn``: a signature is fixed for the process's lifetime.
    ``self`` is removed — the card reads like the call site.
    """
    sig = inspect.signature(fn)
    prose, args = split_args(inspect.getdoc(fn))
    params: list[ParamInfo] = []
    for name, p in sig.parameters.items():
        if name == "self":
            continue
        annotation = p.annotation
        label = type_label(annotation) if annotation is not inspect.Parameter.empty else "—"
        if p.default is not inspect.Parameter.empty:
            default = default_label(p.default)
        elif p.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            default = ""
        else:
            default = REQUIRED_LABEL
        params.append(
            ParamInfo(
                name=name,
                kind=_PARAM_KIND_LABELS.get(p.kind, "?"),
                type_label=label,
                default_label=default,
                doc=args.get(name),
            )
        )

    return CallableInfo(
        name=getattr(fn, "__name__", repr(fn)),
        params=tuple(params),
        doc=prose,
        is_async=inspect.iscoroutinefunction(fn),
    )
