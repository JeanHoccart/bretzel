"""The look the public Bretzel sites share: the knot, the inks, the picture.

The website (bretzel-py.dev) is static and holds its own copy of these
values (``assets/site.css``); the docs, the gallery and the Kanban read them
here. What the docs and the gallery draw with them, the tablecloth and the
deep menu, is ``frame.py``.
"""

from pathlib import Path

from bretzel import ui
from bretzel.theme import Theme

#: ``static_dir=`` of an app that shows the knot. Absolute: a relative
#: folder is looked up from where the app is launched.
STATIC = str(Path(__file__).resolve().parent / "static")


def knot() -> ui.image:
    """The pretzel of a sidebar's title, on a crumb of the cloth's white: its
    brown would sink into the deep menu."""
    return ui.image("/static/bretzel-knot.png", alt="",
                    classes="w-9 rounded-selector bg-[#fdfcf8] p-1")


#: The picture a shared link shows (Slack, LinkedIn, X). Absolute, because
#: a crawler reads it outside any page; served by the website.
SHARE_IMAGE = "https://bretzel-py.dev/assets/share-card-nappe.png"


def share_tags(site_name: str, description: str) -> None:
    """What a crawler and a shared link read, the same on every page of a site."""
    ui.meta_tag(name="robots", content="index,follow,max-image-preview:large")
    ui.meta_tag(property="og:type", content="website")
    ui.meta_tag(property="og:site_name", content=site_name)
    ui.meta_tag(property="og:description", content=description)
    ui.meta_tag(property="og:image", content=SHARE_IMAGE)
    ui.meta_tag(name="twitter:card", content="summary_large_image")
    ui.meta_tag(name="twitter:image", content=SHARE_IMAGE)


#: The website's colours, for the docs: its blue, its ink, its white page. The
#: gallery keeps the shipped theme: it shows the components as they come.
INKS = Theme(
    semantic={"primary": "#264ca0", "background": "#ffffff", "surface": "#ffffff",
              "interface": "#f1f4fb", "text": "#1c2440", "muted": "#56607d"},
    semantic_dark={"primary": "#7da0ec", "background": "#0f1528", "surface": "#182039",
                   "interface": "#222c4a", "text": "#e9edf8", "muted": "#a5b0ce"},
)
