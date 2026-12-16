"""INTERNAL layer — server-driven HTML rendering implementation."""

from __future__ import annotations

from bretzel.render.context import (
    RenderContext,
    current_context,
    maybe_current_context,
    use_context,
)
from bretzel.render.decorators import (
    DownloadMeta,
    ErrorMeta,
    LayoutMeta,
    PageMeta,
    RefreshableHandle,
    ZoneRegistry,
    download,
    error_page,
    layout,
    page,
    refresh,
    refreshable,
    state_qualname,
    zones_reachable_from,
)
from bretzel.render.fusion import FusionConflict, fuse_or_wrap
from bretzel.render.iteration import current_iteration_key
from bretzel.render.lang import (
    Language,
    LanguageTables,
    negotiate_language,
    resolve_language,
)
from bretzel.render.parallel_zones import ZoneNesting
from bretzel.render.partials import (
    RenderResult,
    drain_refresh_queue,
    render_partial,
)
from bretzel.render.pipeline import render_page
from bretzel.render.row_memo import RowMemo
from bretzel.render.serialize import serialize_html
from bretzel.render.shell import (
    DEFAULT_HTMX_URL,
    default_shell,
    shell_sources,
)
from bretzel.render.texts import (
    DEFAULT_TEXTS,
    TextsError,
    plural,
    resolve_texts,
    template,
    text,
)
from bretzel.render.third_party import (
    ROUTE_ICONS,
    ROUTE_THIRD_PARTY,
    ThirdPartyAsset,
    cached_name,
    downloadable_assets,
    ensure_third_party,
    icon_payload,
    prosemirror_asset,
    route_for,
    served_assets,
    third_party_is_local,
    third_party_local_path,
    third_party_scripts,
)
from bretzel.render.types import BretzelApp
from bretzel.render.zone_diff import ZoneMaps

__all__ = [
    # Context
    "RenderContext",
    "current_context",
    "maybe_current_context",
    "use_context",
    # Pipeline entry points
    "render_page",
    "render_partial",
    "drain_refresh_queue",
    "RenderResult",
    "ZoneMaps",
    "RowMemo",
    "ZoneNesting",
    # Document assembly
    "default_shell",
    "shell_sources",
    "DEFAULT_TEXTS",
    "TextsError",
    "plural",
    "LanguageTables",
    "Language",
    "negotiate_language",
    "resolve_language",
    "resolve_texts",
    "template",
    "text",
    "DEFAULT_HTMX_URL",
    # Third-party scripts brought in-house (``.bretzel/third-party/``) — the
    # server layer serves them, so it comes through here and not through
    # the submodule.
    "ROUTE_ICONS",
    "ROUTE_THIRD_PARTY",
    "ThirdPartyAsset",
    "cached_name",
    "downloadable_assets",
    "prosemirror_asset",
    "route_for",
    "served_assets",
    "ensure_third_party",
    "icon_payload",
    "third_party_scripts",
    "third_party_is_local",
    "third_party_local_path",
    # Inspection helper
    "serialize_html",
    # No-div-soup fusion
    "fuse_or_wrap",
    "FusionConflict",
    # Keyed iteration key context
    "current_iteration_key",
    # Decorators (internal; re-exported from bretzel)
    "download",
    "page",
    "PageMeta",
    "layout",
    "LayoutMeta",
    "refresh",
    "refreshable",
    "RefreshableHandle",
    "ZoneRegistry",
    "zones_reachable_from",
    "state_qualname",
    "error_page",
    "ErrorMeta",
    # Protocols
    "BretzelApp",
]
