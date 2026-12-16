"""anywidget component: Bretzel as a host of AFM modules."""

from __future__ import annotations

from bretzel.components.meta.anywidget.anywidget import (
    MESSAGE_COMMAND,
    AnyWidget,
    Trait,
    describe_traits,
    module_url,
)
from bretzel.components.meta.anywidget.module import (
    ModuleFacts,
    imports_closure,
    libraries_of,
    read_module,
)

__all__ = [
    "MESSAGE_COMMAND",
    "AnyWidget",
    "ModuleFacts",
    "Trait",
    "describe_traits",
    "imports_closure",
    "libraries_of",
    "module_url",
    "read_module",
]
