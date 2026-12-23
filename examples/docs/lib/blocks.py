"""The reference tables of the docs, read from the code.

A reference page writes its Markdown when it is drawn, and
:func:`examples.docs.lib.article.prose` draws it like a guide: its tables are
filled here from :mod:`bretzel.introspect` (a signature, a
component's parameters, the client expressions, the package's names), so
what the reader sees can't drift from the code, and it looks like the rest.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace

from bretzel.introspect import (
    NOT_GIVEN,
    REQUIRED_LABEL,
    ParamInfo,
    describe_callable,
    describe_client_algebra,
    describe_toplevel_surface,
    first_paragraph,
)

#: How a parameter that gathers the rest is written in a call.
GATHERS = {"*args": "*", "**kwargs": "**"}


#: reStructuredText's inline markup in a docstring: ``code`` and
#: :role:`target`.
RST_INLINE = re.compile(r"``(.+?)``|:[a-z]+:`~?([^`]+)`")


def inline(text: str) -> str:
    """A docstring's sentence in Markdown: ``code`` and :func:`a.b` become
    `code` and `b`."""
    return RST_INLINE.sub(
        lambda m: f"`{m.group(1)}`" if m.group(1) is not None
        else f"`{m.group(2).rsplit('.', 1)[-1]}`",
        text,
    )


def summary(doc: str | None) -> str:
    """A docstring's first paragraph, on one line, in Markdown: the summary
    ``bretzel describe`` prints."""
    return inline(first_paragraph(doc or ""))


def names(values: Iterable[str], suffix: str = "") -> str:
    """``a``, ``b``, ``c``: names as code, in a sentence."""
    return ", ".join(f"`{value}{suffix}`" for value in values)


def cell(text: str) -> str:
    """Text for one table cell: one line, its pipes escaped."""
    return " ".join(text.split()).replace("|", "\\|")


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """A Markdown table."""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def param_name(p: ParamInfo) -> str:
    return f"`{GATHERS.get(p.kind, '')}{p.name}`"


def default(p: ParamInfo) -> str:
    """The default as a reader wants it: ``None`` says nothing more than an
    empty cell, and a parameter with no default is one to give."""
    if p.default_label == REQUIRED_LABEL:
        return "required"
    if p.default_label == NOT_GIVEN:
        return NOT_GIVEN
    return "" if p.default_label in ("", "None") else f"`{p.default_label}`"


def params_table(params: Sequence[ParamInfo]) -> str:
    """A component's or a helper's parameters, each with its sentence."""
    return table(("Parameter", "What it does", "Default"),
                 ((param_name(p), inline(p.doc or ""), default(p)) for p in params))


def signature_table(fn: object, about: Mapping[str, str]) -> str:
    """A function's parameters, read from its live signature, each beside
    what it does: ``about``, written next to the call and held to the
    signature by ``test_docs_coverage``. Used for ``Bretzel(...)`` and
    ``run(...)``."""
    return params_table([replace(p, doc=about.get(p.name))
                         for p in describe_callable(fn).params])


#: The heading of a family of client expressions, when its name, capitalised,
#: is not the right one.
ALGEBRA_HEADINGS = {
    "comparison": "Comparing",
    "list": "Lists",
    "mutation": "Changing the value, in an on_click=",
}


#: The operators in the order one reads them; the methods follow, as listed.
OPERATOR_ORDER = ("__eq__", "__ne__", "__lt__", "__le__", "__gt__", "__ge__",
                  "__add__", "__sub__", "__mul__", "__truediv__", "__floordiv__",
                  "__mod__", "__neg__", "__abs__", "__round__",
                  "__and__", "__or__", "__invert__")

#: ``y + x``: the same operator with the field on the right, said once in
#: :func:`client_algebra` rather than listed beside ``x + y``.
REFLECTED = frozenset({"__radd__", "__rsub__", "__rmul__", "__rtruediv__",
                       "__rfloordiv__", "__rmod__", "__rand__", "__ror__"})


def client_algebra() -> str:
    """What can be written with a ``ClientState`` field, by family, read
    from ``ClientBinding`` by :func:`describe_client_algebra`: an operator
    added to the framework shows up here with no edit. The operators come
    first, in reading order, then the methods that do the same with a name."""
    order = {name: i for i, name in enumerate(OPERATOR_ORDER)}

    parts = []
    for category, group in itertools.groupby(
        describe_client_algebra(), key=lambda op: op.category
    ):
        ops = sorted((op for op in group if op.name not in REFLECTED), key=lambda op: order.get(op.name, len(order)))
        heading = ALGEBRA_HEADINGS.get(category, category.capitalize())
        parts.append(f"### {heading}\n\n" + "  ·  ".join(f"`{op.python}`" for op in ops))
    return "\n\n".join(parts)


def toplevel_surface() -> str:
    """``bretzel.__all__``, grouped by need, read live.

    Grouping by need is the point: knowing ``refresh`` is a function
    helps nobody, knowing it lives beside ``abort`` and ``redirect`` in
    "acting from a handler" answers the real question. The population
    comes from the package — a name added to ``__all__`` appears here at
    the next render, and ``test_docs_coverage`` requires it to have been
    given a category.
    """
    return "\n\n".join(
        f"## {category.capitalize()}\n\n"
        + table(("Name", "What it is"),
                ((f"`{s.name}`", inline(s.summary or "")) for s in group))
        for category, group in itertools.groupby(
            describe_toplevel_surface(), key=lambda s: s.category
        )
    )
