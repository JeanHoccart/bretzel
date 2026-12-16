"""The public Bretzel sites, in the order every menu shows them.

The website (bretzel-py.dev) is where each brand or "home" link leads; the
five entries are the shared menu. The static pages of the website cannot
import this list: `tests/consistency/test_every_site_shares_one_menu.py`
reads their menus against it, and each app's rendered page too.
"""

#: Where the brand of every site leads.
HOME = "https://bretzel-py.dev/"

#: (label, icon, address) — the shared menu, in its order.
SITES: tuple[tuple[str, str, str], ...] = (
    ("Docs", "book-open", "https://docs.bretzel-py.dev"),
    ("Components", "shapes", "https://ui.bretzel-py.dev"),
    ("Demos", "monitor-play", "https://bretzel-py.dev/demos/"),
    ("Blog", "newspaper", "https://blog.bretzel-py.dev"),
    ("GitHub", "github", "https://github.com/JeanHoccart/bretzel"),
)

#: The sites are one site to a reader: a menu entry opens in the same tab,
#: where a link to another host would otherwise get a new one.
SAME_TAB = {"target": "_self"}
