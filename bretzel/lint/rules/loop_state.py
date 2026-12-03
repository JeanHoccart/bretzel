"""Rule: a `ServerState` built in an ``async def`` body.

The silence it closes, and it is silent ONLY IN DEV
---------------------------------------------------

``MyState()`` is a constructor: it cannot wait. When the backend also
reads synchronously — which is the case of ``MemoryBackend`` and
``SqliteBackend``, so of any app whose ``state_url`` is not Redis —
hydration happens on the spot and
everything works. When it only reads with ``await`` (Redis), the registry
goes through a pool thread… and an ``async def`` body does NOT run in
that thread, it runs on the loop, where waiting would freeze the whole
worker. ``StateRegistry`` therefore raises
:class:`~bretzel.state.StateHydrationError` rather than returning default
values the end-of-request commit would write over the real ones.

Consequence: **the same line works in dev and raises in production**, the
day ``state_url`` points at Redis. It is this repository's most expensive
class of failure — the one that waits for deployment to show itself, like
the assembled Tailwind class (``rules/tailwind.py``). Hence a static
rule: it gives the verdict in dev, with no backend, executing nothing.

The correct gesture is written in the message: ``state = await
MyState.load()``, or put the body back to ``def`` — the framework will
offload it onto a thread, where ``MyState()`` works as-is.

⚠️ What this rule does NOT see
------------------------------

It reads **one** module and follows the LEXICON, not the calls. A
construction tucked into a synchronous helper called from the ``async
def`` escapes it entirely — and that is the real case that motivated the
rule: an ``async`` handler calls ``judge(rows, visible_owner())``, and it is
``visible_owner()``, in ANOTHER file, that builds the state. Following
that would require an inter-module call graph, which
``bretzel.lint``'s corpus does not build (a rule sees one
:class:`~bretzel.lint.corpus.Module`, one only).

So it catches the direct FORM, not the chain. That is written here so
that its silence is not read as an acquittal.

What it spares, and why that is the half that counts
----------------------------------------------------

- ``await MyState.load()`` — an ATTRIBUTE call, never a bare name: it is
  the intended door, it cannot be confused.
- A ``ClientState``: it touches no backend, its value arrives in the
  request body. Building it on the loop is free.
- A ``def`` nested inside an ``async def`` still counts as "on the
  loop": the framework will not offload a local function the author
  calls themselves.
"""

from __future__ import annotations

import ast

from bretzel.lint.corpus import Module
from bretzel.lint.report import Finding
from bretzel.lint.symbols import framework_states, symbols

RULE = "state-built-on-the-loop"


def _server_state_names() -> frozenset[str]:
    """The public SERVER state classes. The filter is ``ServerState`` and
    not ``State`` — a ``ClientState`` has no backend to wait for, so
    nothing to refuse."""
    from bretzel.state.scopes.server import ServerState

    return frozenset(n for n, c in framework_states().items() if issubclass(c, ServerState))


def _local_server_states(module: Module) -> set[str]:
    """The app's server states this module can name — declared here or
    imported from another file of the app (``state.py``), whatever their
    depth: an app readily derives a common base state."""
    from bretzel.state.scopes.server import ServerState

    return {name for name, state in symbols().states(module).items()
            if issubclass(state.base, ServerState)}


def check(module: Module) -> list[Finding]:
    """The server-state constructions made from the loop."""
    names = _server_state_names() | _local_server_states(module)

    findings: list[Finding] = []
    for func in module.nodes:
        if not isinstance(func, ast.AsyncFunctionDef):
            continue
        for node in ast.walk(func):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            built = node.func.id
            if built not in names:
                continue
            findings.append(
                Finding(
                    rule=RULE,
                    path=module.path,
                    line=node.lineno,
                    message=(
                        f"`{built}()` is built in `{func.name}`, which is "
                        f"`async def` — so on the loop, where the state "
                        f"cannot hydrate if the backend reads over the "
                        f"network."
                    ),
                    hint=(
                        f"Write `state = await {built}.load()`, or put "
                        f"`{func.name}` back to `def` (the framework will "
                        f"offload it onto a thread, where `{built}()` works "
                        f"as-is). In memory the current line works; with a "
                        f"Redis `state_url` it raises — it is a fault that "
                        f"waits for production."
                    ),
                )
            )
    return findings
