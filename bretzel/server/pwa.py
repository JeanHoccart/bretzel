"""``PWA`` — the declaration that makes an app installable.

::

    app = Bretzel(secret_key=…, pwa=PWA(name="Tracker",
                                        icon="/static/logo.png"))

TWO TIERS, and the first is the one you write
---------------------------------------------
``icon=`` takes ONE path and the framework does the rest. ``icons=``
exists for the 20 %: per-size DRAWING — a simplified icon at 48 px, a
detailed one at 512.

⚠️ **Tier 2 alone would MIRROR the spec**, which asks for a list of icons
with their sizes. Mirroring a spec 1:1 gives a spec API — one writes
``192`` twice (in the file name AND in the argument), ``"192x192"`` is a
string meaning a square, and ``maskable`` a piece of jargon. Hence the
magic default for the 80 %, the escape hatch for the 20 %.

It mounts ``GET /manifest.webmanifest`` and sets its ``<link>`` in the
document head, plus the ``<meta name="theme-color">`` that colours the
system bar once the app is installed.

What it gives, and what it does NOT
-----------------------------------
The manifest is what describes the app to the system: its name, its
icon, its colour, and the fact that it opens in a CLEAN window
(``display: "standalone"``) rather than in a tab. That is what turns an
internal tool into something with an icon in the Start menu.

⚠️ **It makes nothing available offline**, and that has to be said
plainly. Offline requires a *service worker* — a script intercepting
every request and serving a cache. That is NOT shipped here,
deliberately: a service worker is a whole lifecycle of its own
(versions, invalidation, updating an app already installed on a user's
machine), and it is a place where one silently breaks an app in
production while believing one is improving it. The ``cache="shell"``
the thesis sketched therefore awaits a slice of its own.

**The install prompt appears without a service worker**: an app served
over HTTPS with this manifest only (192 and 512 PNG icons, one of them
``maskable``) installs from Chrome on Android with "Install app" — a
real app in the system's list, opening standalone. Chrome does not
require a service worker with a ``fetch`` handler on top.
``tests/probes/probe_pwa.py`` checks that the manifest is served,
valid, correctly typed and linked.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from bretzel.core.base_path import with_base
from bretzel.runtime.protocol import ROUTE_MANIFEST

#: The manifest's path. Root and not ``/_bretzel/``: its SCOPE is the
#: folder containing it, and a manifest served under ``/_bretzel/`` would
#: describe an app whose root was ``/_bretzel/``.
MANIFEST_ROUTE = ROUTE_MANIFEST


#: ``sizes="any"`` says "this image is valid at every size". That is
#: exact for an SVG, and accepted for a PNG the system will scale. It is
#: what lets tier 1 ask for ONLY a path: without it, one would have to
#: know the file's pixels, hence read it — and a path can point at a CDN.
_ANY_SIZE = "any"


@dataclass(frozen=True, slots=True)
class PWAIcon:
    """One icon of an installable app, and its size."""

    src: str
    sizes: str | int
    type: str | None = None
    purpose: str | None = None

    def as_dict(self) -> dict[str, str]:
        # An integer is a SQUARE, the usual shape of an app icon:
        # writing it ``"192x192"`` would repeat the number already
        # present in the file name.
        size = (f"{self.sizes}x{self.sizes}"
                  if isinstance(self.sizes, int) else self.sizes)
        out = {"src": self.src, "sizes": size}
        if self.type:
            out["type"] = self.type
        elif self.src.lower().endswith(".png"):
            out["type"] = "image/png"
        elif self.src.lower().endswith(".svg"):
            out["type"] = "image/svg+xml"
        if self.purpose:
            out["purpose"] = self.purpose
        return out


@dataclass(frozen=True, slots=True)
class PWA:
    """What makes the app installable on a phone or a desktop: its name, colors
    and icons."""

    name: str
    short_name: str | None = None
    description: str | None = None
    #: **Tier 1**: ONE path, and the framework does the rest. Emitted
    #: with ``sizes="any"``, which is exact for an SVG and accepted for a
    #: PNG the system scales.
    #:
    #: The alternative would have been to read the file's pixels to
    #: declare its real size. Rejected: a path can point at a CDN, so it
    #: would only work half the time — and magic that works
    #: intermittently costs more than no magic.
    icon: str | None = None
    #: Allow the system to CROP the icon into its own shape. ⚠️ Only
    #: turn this on when the drawing has margin around it: otherwise
    #: Android cuts into it. Applies only to ``icon=``.
    maskable: bool = False
    #: ``standalone`` is the default because it is the reason to exist:
    #: a clean window, with no address bar. ``browser`` would cancel the
    #: point, ``fullscreen`` is for kiosks.
    display: str = "standalone"
    start_url: str = "/"
    #: What the installed app covers, as a path of the origin — left alone
    #: by ``base_path``. ``None``: the browser's default, the folder of
    #: ``start_url``. ``"/"`` for an app that opens its sibling apps in place.
    scope: str | None = None
    #: The colour of the system bar once installed. ``None`` → nothing
    #: is emitted, and the system chooses.
    theme_color: str | None = None
    background_color: str | None = None
    icons: tuple[PWAIcon, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError(
                "PWA(name=…) is empty. It is the name the system "
                "displays under the icon; without it the app would "
                "install without being nameable."
            )
        if self.icon and self.icons:
            raise ValueError(
                "PWA: ``icon=`` and ``icons=`` are both given. They are "
                "the TWO TIERS of the same thing — ``icon=`` for the "
                "common case (one file, every size), ``icons=`` when "
                "per-size drawing is needed. Letting them coexist would "
                "force inventing a precedence rule nobody would guess."
            )
        if not self.start_url.startswith("/"):
            raise ValueError(
                f"PWA(start_url={self.start_url!r}): a start path "
                f"begins with '/'. Relative, it would resolve against the "
                f"manifest's location and open a page nobody chose."
            )

    def as_manifest(self, base: str = "") -> dict[str, Any]:
        """Return the web application manifest as a serializable dictionary."""
        out: dict[str, Any] = {
            "name": self.name,
            "short_name": self.short_name or self.name,
            "display": self.display,
            "start_url": with_base(self.start_url, base),
        }
        if self.scope:
            out["scope"] = self.scope
        if self.description:
            out["description"] = self.description
        if self.theme_color:
            out["theme_color"] = self.theme_color
        if self.background_color:
            out["background_color"] = self.background_color
        if self.icon:
            unique = PWAIcon(
                self.icon,
                _ANY_SIZE,
                purpose="maskable" if self.maskable else None,
            )
            out["icons"] = [unique.as_dict()]
        elif self.icons:
            out["icons"] = [icon.as_dict() for icon in self.icons]
        for icon in out.get("icons", ()):
            icon["src"] = with_base(icon["src"], base)
        return out

    def as_json(self, base: str = "") -> str:
        # ``ensure_ascii=False``: an accented app name must arrive
        # as-is, the manifest being served as UTF-8.
        return json.dumps(self.as_manifest(base), ensure_ascii=False)
