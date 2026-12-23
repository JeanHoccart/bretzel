"""Rule: a handler is a function handed over, never a lambda nor its own call.

The framework addresses a handler by its ``module::qualname`` and
re-resolves it through ``sys.modules`` when the action arrives — that is
what lets the client carry only a signed identifier rather than a
reference. A lambda has no addressable name, so ``encode_handler_id``
**raises** (``HandlerError: Lambda handlers are forbidden``): lambda and
closure are refused, a top-level function is accepted.

So it is a **certain** failure, not a heuristic — and it shows
statically, before the app is even started. The form is natural to write
(``on_click=lambda: state.count + 1``) and that is precisely why it
deserves a rule: nothing in the syntax suggests it is forbidden.

**The function called instead of handed over** is the other half:
``on_click=delete_all()`` runs ``delete_all`` while the page is drawn — at
every visit — and gives the button ``None``. Reported when the function,
of this module or of another of the pass, returns nothing (or is ``async``:
its call gives a coroutine). One that returns a value may be building the
handler (``on_click=saver(row)``), and a decorated one may give anything:
both are left alone, like a method (``dialog.open()`` is a client action).

⚠️ **Closures are NOT covered here**, although they are refused the same
way (``Closure handler 'make.<locals>.inner'``). Detecting them requires
resolving a name down to its definition and knowing whether it is nested
— a scope analysis this module does not do. The omission is declared
rather than silent: the lambda is the frequent case, the closure is still
caught at runtime with a clear message.
"""

from __future__ import annotations

import ast

from bretzel.components.base.events import SERVER_HANDLER_RULE
from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.symbols import symbols

RULE = "lambda-handler"


def _alternatives(value: ast.expr) -> list[ast.expr]:
    """The handlers an ``on_*`` value may be: a list's items, both sides of
    ``a if x else b``, else the value itself."""
    if isinstance(value, ast.List | ast.Tuple):
        return [one for item in value.elts for one in _alternatives(item)]
    if isinstance(value, ast.IfExp):
        return [*_alternatives(value.body), *_alternatives(value.orelse)]
    return [value]


def _gives_no_handler(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Whether calling ``fn`` can only give ``None`` or a coroutine."""
    if fn.decorator_list:
        return False
    if isinstance(fn, ast.AsyncFunctionDef):
        return True
    stack: list[ast.AST] = list(fn.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            continue  # its returns are its own
        if isinstance(node, ast.Yield | ast.YieldFrom) or (
                isinstance(node, ast.Return) and node.value is not None):
            return False
        stack.extend(ast.iter_child_nodes(node))
    return True


def _called_by_mistake(value: ast.expr, module: Module) -> str | None:
    """``delete_all`` for ``delete_all()`` when that call gives no handler."""
    if not (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)):
        return None
    name = value.func.id
    home, defined = symbols().origin(module, name) or (module, name)
    fn = next((stmt for stmt in reversed(home.tree.body)
               if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef)
               and stmt.name == defined), None)
    return name if fn is not None and _gives_no_handler(fn) else None


def check(module: Module) -> list[Finding]:
    findings: list[Finding] = []
    for node in module.nodes:
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if not keyword.arg or not keyword.arg.startswith("on_"):
                continue
            findings.extend(
                Finding(
                    rule=RULE,
                    path=module.path,
                    line=value.lineno,
                    message=(
                        f"`{keyword.arg}={name}(…)` CALLS `{name}` while the "
                        f"page is drawn: it runs at every visit, and what is "
                        f"left for the event is no handler."
                    ),
                    hint=(
                        f"Hand the function over: `{keyword.arg}={name}`, or "
                        f"`{keyword.arg}=functools.partial({name}, value)` to "
                        f"give it a value."
                    ),
                )
                for value in _alternatives(keyword.value)
                if (name := _called_by_mistake(value, module))
            )
            if not isinstance(keyword.value, ast.Lambda):
                continue
            findings.append(
                Finding(
                    rule=RULE,
                    path=module.path,
                    line=keyword.value.lineno,
                    message=(
                        f"`{keyword.arg}=lambda …`: the framework addresses "
                        f"a handler by its `module::qualname` and re-resolves "
                        f"it through `sys.modules`. A lambda has no "
                        f"addressable name — this raises at render time."
                    ),
                    hint=SERVER_HANDLER_RULE,
                )
            )
    return findings
