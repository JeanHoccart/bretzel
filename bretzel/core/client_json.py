"""JSON a client sent: read once, the same way, refused when it cannot be served.

``json.loads`` turns the ASCII escape ``\\ud800`` into a lone surrogate, a
string Python holds but UTF-8 cannot write. Stored as it came — in an
``AppState``, shared — it makes every page that shows it answer 500 for
every visitor, until someone repairs the stored value. So what the client
sends as JSON is read here, and a string that UTF-8 cannot write is an
input error, like malformed JSON.
"""

from __future__ import annotations

import json
from typing import Any

__all__ = ["loads_client_json"]


def loads_client_json(text: str | bytes) -> Any:
    """``json.loads(text)``, refusing a value that holds a lone surrogate.

    Raises ``ValueError`` — what ``json.loads`` raises for malformed JSON,
    so a caller that already handles one handles both.
    """
    value = json.loads(text)
    try:
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(
            "the JSON holds a lone surrogate (an escape such as \\ud800 with "
            "no pair), which no page can write in UTF-8"
        ) from exc
    return value
