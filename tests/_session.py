"""The session a test client acts in.

An action's signature is bound to the session it was rendered for
(``bretzel.server.handlers.sign_action``). A test that signs by hand signs
for the session its client will send: the cookie it holds, or one set now
when it has none yet — the session middleware adopts it.

The cookie carries the id SIGNED (``bretzel.server.auth.session_cookie``,
2026-11-06): this returns the id, and a cookie set here is signed with
the client's app key, as the server would have.
"""

from __future__ import annotations

import re
import secrets

from starlette.testclient import TestClient

from bretzel.runtime.protocol import DATA_ZONE_HASH, DATA_ZONE_PROOF, DATA_ZONE_READS, HEADER_ZONES
from bretzel.server.auth import COOKIE_SESSION, session_cookie, session_of_cookie
from bretzel.server.middleware.render_context import zone_proof


def _key_of(client: TestClient) -> bytes:
    app = client.app
    config = getattr(app, "config", None) or getattr(getattr(app, "bretzel", None), "config", None)
    return getattr(config, "_session_key", b"") or b""


def session_of(client: TestClient) -> str:
    key = _key_of(client)
    held = session_of_cookie(client.cookies.get(COOKIE_SESSION), key)
    if held:
        return held
    session = secrets.token_hex(16)
    client.cookies.set(COOKIE_SESSION, session_cookie(session, key))
    return session


#: A zone's opening tag and the attributes the runtime reads on it.
_ZONE_TAG = re.compile(r"<[^>]*\sdata-bz-zone(?:=\"\")?[\s>][^>]*>")
_ATTR = re.compile(r'([\w:-]+)="([^"]*)"')


def zones_header(page: str) -> dict[str, str]:
    """``X-Bretzel-Zones`` as the runtime sends it from ``page``: each
    zone ``id~proof``, then ``:fingerprint`` and ``:reads`` when it carries
    them (``$bz._zoneEntry``, ``bridge.js``). Empty when the page has no zone."""
    entries = []
    for tag in _ZONE_TAG.findall(page):
        attrs = dict(_ATTR.findall(tag))
        head = attrs["bz-id"] + (f"~{attrs[DATA_ZONE_PROOF]}" if DATA_ZONE_PROOF in attrs else "")
        held = attrs.get(DATA_ZONE_HASH, "")
        if DATA_ZONE_READS in attrs:
            entries.append(f"{head}:{held}:{attrs[DATA_ZONE_READS]}")
        else:
            entries.append(f"{head}:{held}" if held else head)
    return {HEADER_ZONES: ",".join(entries)} if entries else {}


def proven(client: TestClient, header: str, *, user_id: str | None = None) -> str:
    """``header`` with each zone id proven for ``client``'s session (or
    for ``user_id``), as if the server had drawn those zones for it."""
    app = client.app
    config = getattr(app, "config", None) or getattr(getattr(app, "bretzel", None), "config", None)
    session = session_of(client)
    out = []
    for entry in header.split(","):
        zone_id, sep, rest = entry.strip().partition(":")
        if not zone_id:
            continue
        proof = zone_proof(config._zone_key, user_id, session, zone_id)
        out.append(f"{zone_id}~{proof}{sep}{rest}")
    return ",".join(out)
