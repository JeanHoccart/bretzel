"""State scopes — internal aggregator.

The user-facing surface (``ServerState``, ``ClientState`` plus the
sugar aliases) is re-exported by :mod:`bretzel.state`. This package
groups the implementations only.
"""

from bretzel.state.scopes.client import (
    PERSISTS,
    ClientBinding,
    ClientPersist,
    ClientState,
    ReactivityError,
    rendering_scope,
)
from bretzel.state.scopes.server import AUDIENCES, SCOPES, SHARED_SCOPES, ServerScope, ServerState

__all__ = [
    "AUDIENCES",
    "PERSISTS",
    "SCOPES",
    "SHARED_SCOPES",
    "ClientBinding",
    "ClientPersist",
    "ClientState",
    "ReactivityError",
    "ServerScope",
    "ServerState",
    "rendering_scope",
]
