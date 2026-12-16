"""Names the framework retired, and what replaced them.

``bretzel check`` refuses ``from bretzel.state import follow`` and pointed
at ``bretzel describe follow`` "to find what it became" — which answered
"not found": the name was not moved, it was retired, and an app that
missed the change had nowhere to read the replacement. One table,
read by both.
"""

from __future__ import annotations

#: ``{name: what to write instead}`` — a name leaves this table only when
#: no reader can still hold it.
RETIRED: dict[str, str] = {
    "follow": (
        "`follow()` was retired on 2026-11-09: a zone follows a `Topic`. "
        "Declare `TOPIC = Topic(\"name\")`, put `@reads(TOPIC)` on the "
        "functions that read it and `@writes(TOPIC)` on those that write it "
        "(`bretzel describe Topic`)."
    ),
    "ClientExpression": (
        "`ClientExpression(\"<js>\")` is no longer public: an app does not "
        "write the browser's code. Compose from a `ClientState` field — "
        "`state.n > 3`, `(state.n > 0).then_else(\"yes\", \"no\")`, "
        "`state.subject.strip().length()`, `state.total.format(\",.2f\")`, "
        "`state.status.lookup({\"open\": \"Open\"}, \"?\")` — the whole "
        "algebra: `bretzel describe ClientBinding`."
    ),
}
