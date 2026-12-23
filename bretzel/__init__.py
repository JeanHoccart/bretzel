"""Bretzel — Server-Driven UI for Python."""

from __future__ import annotations

from bretzel import state as state
from bretzel.components import ui
from bretzel.components.base import Component, reactive_prop
from bretzel.components.meta.anywidget import AnyWidget

#: The version of this code, written here because the code carries it:
#: the metadata of an editable install keeps the version it was installed
#: at. ``test_no_example_writes_the_version_by_hand`` holds it equal to
#: ``pyproject.toml``.
__version__ = "0.1.0a12"
from bretzel.render import Language
from bretzel.render.decorators import (
    download,
    error_page,
    layout,
    page,
    refresh,
    refreshable,
)
from bretzel.render.screen import Screen
from bretzel.render.translations import t
from bretzel.runtime.verbs import (
    copy,
    fullscreen,
    print_page,
    share,
    vibrate,
)
from bretzel.server import (
    AuthRequiredError,
    Bretzel,
    BretzelConfig,
    BretzelError,
    Feature,
    FeatureError,
    abort,
    background,
    idempotent,
    push_url,
    redirect,
    reload,
)
from bretzel.server import auth as _auth_module
from bretzel.server import oauth as _oauth_module
from bretzel.server.pwa import PWA, PWAIcon
from bretzel.state import LiveConnection
from bretzel.theme import ColorScheme

# ``auth`` is exposed as a module so ``from bretzel import auth`` then
# ``auth.login(user_id)`` works as documented in spec 07. ``oauth``
# takes the same shape: one writes ``oauth.OIDC(...)``, never a bare
# class import — the prefix says which protocol is being spoken.
auth = _auth_module
oauth = _oauth_module

__all__ = [
    "__version__",
    "Bretzel",
    "BretzelConfig",
    "PWA",
    "PWAIcon",
    "BretzelError",
    "AuthRequiredError",
    "Feature",
    "FeatureError",
    "abort",
    "redirect",
    "push_url",
    "Language",
    "t",
    "reload",
    "background",
    "copy",
    "fullscreen",
    "print_page",
    "share",
    "vibrate",
    "idempotent",
    "download",
    "error_page",
    "layout",
    "page",
    "refresh",
    "refreshable",
    "Screen",
    "ColorScheme",
    "LiveConnection",
    "ui",
    "AnyWidget",
    "Component",
    "reactive_prop",
    "state",
    "auth",
    "oauth",
]
