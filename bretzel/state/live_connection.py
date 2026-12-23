"""``LiveConnection`` — the state of the page's link to its server, held by the runtime.

Same shape as ``ColorScheme``: an app never instantiates it to DRIVE it —
the runtime writes both fields. The app only READS them ::

    from bretzel import LiveConnection

    ui.badge("LIVE",    color="success", visible=LiveConnection().connected)
    ui.badge("offline", color="muted",   visible=~LiveConnection().connected)

``connected`` is the real-time stream. It starts at ``False`` and turns
``True`` as soon as the runtime's lazy EventSource — opened only when a
zone on the page shows a state another tab can change — is established;
it drops back to ``False`` on a transient cut and comes back up on
reconnection. Absent from a page that follows no stream.

``offline`` is "the page has lost its server", on every page: the browser
says it is offline (``offline`` / ``online`` events), or a stream that was
open has been down for a few seconds — a cut shorter than that is the
EventSource reconnecting on its own, and a sign that flashed at each one
would teach to ignore it. It is what the shell's indicator shows
(``render/shell.offline_html``); an app that draws its own turns that one
off with ``Bretzel(offline_indicator=False)`` and binds
``visible=LiveConnection().offline``.

Nothing to wire server-side, the runtime owns the whole cycle
(``bretzel/runtime/_src/index.js``, ``ensureSse`` and the boot). Never
posted back (``send_to_server=False``): the browser writes it, a handler
has nothing to learn from it, and every action of every page would carry it.
"""

from __future__ import annotations

from bretzel.state import field
from bretzel.state.scopes.client import ClientState


class LiveConnection(ClientState, persist="memory", send_to_server=False):
    """Whether the page is still connected to its server, to show it on screen."""

    connected: bool = field(default=False)
    offline: bool = field(default=False)
