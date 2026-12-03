"""A finding the code says it means: ``# bretzel: allow <rule> — <reason>``.

Some findings are the point of the code that raises them — a playground
page that shows ``ui.html`` with a computed value, a bench that drives the
swap engine by hand. Until now they could only be excused in a list kept
inside this repository's tests, which nothing else reads: the plugin's
check hook, run in any app, re-raised them every time a file holding one
was touched.

The marker excuses them where they are, with their reason::

    ui.html(rendered)  # bretzel: allow non-literal-html — the page's own markdown

or on the line just above the statement::

    # bretzel: allow mixed-sizes — the narrow cell is the demo's subject
    with ui.hstack():

**One statement, never a block.** A marker covers the statement its line
belongs to (the one that follows, for a marker on its own line); for a
``with`` / ``if`` / ``for`` it covers the header, not the body.

**It cannot rot nor hide.** Three cases are findings of their own
(``allow-marker``): a marker with no reason, a marker naming no rule, and
a marker that excuses nothing any more — the finding it was for went away,
so must it.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from collections.abc import Iterable
from dataclasses import dataclass

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.rules import STATIC

#: The findings about the markers themselves.
RULE = "allow-marker"

_MARKER = re.compile(
    r"#\s*bretzel:\s*allow\s+(?P<rule>[A-Za-z0-9_-]+)\s*(?:—|–|--|-|:)?\s*(?P<reason>.*)$")

_LAYOUT = frozenset({tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                     tokenize.ENCODING, tokenize.ENDMARKER})


@dataclass(frozen=True)
class Allowance:
    """One marker: the rule it excuses, on which lines, and why."""

    line: int
    rule: str
    reason: str
    first: int
    last: int

    def covers(self, finding: Finding) -> bool:
        return finding.rule == self.rule and self.first <= finding.line <= self.last


def _spans(module: Module) -> list[tuple[int, int]]:
    """Each statement's lines — a compound statement's HEADER only."""
    spans = []
    for node in module.nodes:
        if not isinstance(node, ast.stmt):
            continue
        end = node.end_lineno or node.lineno
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.stmt):
            end = max(node.lineno, body[0].lineno - 1)
        spans.append((node.lineno, end))
    return spans


def allowances(module: Module) -> list[Allowance]:
    """The markers of a module, each with the statement lines it covers."""
    if "bretzel:" not in module.source:
        return []
    spans = _spans(module)
    found = []
    code_lines: set[int] = set()
    # Tokens come in source order: a line's code is seen before its comment.
    for tok in tokenize.generate_tokens(io.StringIO(module.source).readline):
        line = tok.start[0]
        if tok.type != tokenize.COMMENT:
            if tok.type not in _LAYOUT:
                code_lines.add(line)
            continue
        match = _MARKER.search(tok.string)
        if not match:
            continue
        if line in code_lines:      # at the end of a line of code
            around = [s for s in spans if s[0] <= line <= s[1]]
            first, last = min(around, key=lambda s: s[1] - s[0]) if around else (line, line)
        else:                       # alone: the statement that follows
            first, last = min((s for s in spans if s[0] > line), default=(line, line))
        found.append(Allowance(line, match["rule"], match["reason"].strip(), first, last))
    return found


def _fault(mark: Allowance) -> tuple[str, str] | None:
    """What is wrong with a marker in itself, as (message tail, hint)."""
    if mark.rule not in STATIC:
        return "names no rule.", f"The rules: {', '.join(sorted(STATIC))}."
    if not mark.reason:
        return ("gives no reason.", "Say why the finding is meant, after the rule: "
                f"`# bretzel: allow {mark.rule} — <why>`.")
    return None


def apply(module: Module, findings: list[Finding], selected: Iterable[str]) -> list[Finding]:
    """A module's findings left once its markers have excused theirs, plus
    the findings about the markers. A marker is judged stale only when its
    rule ran in this pass."""
    marks = allowances(module)
    if not marks:
        return findings
    used: set[Allowance] = set()
    kept = []
    for finding in findings:
        excused = next((m for m in marks if m.reason and m.covers(finding)), None)
        if excused is None:
            kept.append(finding)
        else:
            used.add(excused)
    for mark in marks:
        fault = _fault(mark)
        if fault is None and mark.rule in selected and mark not in used:
            fault = "excuses no finding here.", "The finding it was for went away: remove the marker."
        if fault is not None:
            tail, hint = fault
            kept.append(Finding(rule=RULE, path=module.path, line=mark.line,
                                message=f"`# bretzel: allow {mark.rule}` {tail}", hint=hint))
    return kept
