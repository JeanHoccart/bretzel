"""Inter, the default ``sans``, and the light island.

Two things the theme gives every app without a line of its own: the font
the page is set in, served by the framework, and a subtree that stays
light in a dark page. Each is checked where it can break: the generated
sheet, the files on disk, the route that serves them.
"""

from __future__ import annotations

import re

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel
from bretzel.render.shell import _PYGMENTS_STYLE
from bretzel.runtime import ROUTE_FONTS
from bretzel.server.routing.static import _FONT_DIR, _FONT_FILES
from bretzel.theme import OUTSIDE_LIGHT_ISLAND, Theme
from bretzel.theme.palette import DEFAULT_SEMANTIC_LIGHT, Palette
from bretzel.theme.tailwind import DEFAULT_FONTS, generate_theme_css


@pytest.fixture(scope="module")
def sheet() -> str:
    return Theme().generate_css()


# ── the font ───────────────────────────────────────────────────────────────

def test_a_theme_without_fonts_is_set_in_inter(sheet: str) -> None:
    assert f"--font-sans: {DEFAULT_FONTS['sans']};" in sheet
    assert DEFAULT_FONTS["sans"].startswith("Inter, ")


def test_a_theme_that_names_its_sans_keeps_it() -> None:
    css = Theme(fonts={"sans": "Georgia, serif"}).generate_css()
    assert "--font-sans: Georgia, serif;" in css
    assert f"--font-sans: {DEFAULT_FONTS['sans']};" not in css


def test_serif_and_mono_keep_tailwinds_stacks(sheet: str) -> None:
    assert "--font-serif:" not in sheet
    assert "--font-mono:" not in sheet


def test_every_face_points_at_a_file_the_route_serves(sheet: str) -> None:
    urls = re.findall(r'url\("([^"]+\.woff2)"\)', sheet)
    assert len(urls) == len(_FONT_FILES)
    for url in urls:
        assert url.startswith(f"{ROUTE_FONTS}/")
        assert url.removeprefix(f"{ROUTE_FONTS}/") in _FONT_FILES


def test_the_font_files_ship_inside_the_package_with_their_licence() -> None:
    assert _FONT_DIR.parent.parent.name == "bretzel"  # inside the package: in the wheel
    for name in _FONT_FILES:
        assert (_FONT_DIR / name).stat().st_size > 10_000, name
    assert "SIL OPEN FONT LICENSE" in (_FONT_DIR / "OFL.txt").read_text(encoding="utf-8")


def test_the_route_serves_the_fonts_and_nothing_else() -> None:
    app = Bretzel(secret_key="test-only-" + "x" * 40)
    with TestClient(app.fastapi) as client:
        for name in _FONT_FILES:
            response = client.get(f"{ROUTE_FONTS}/{name}")
            assert response.status_code == 200, name
            assert response.headers["content-type"] == "font/woff2"
            assert response.content == (_FONT_DIR / name).read_bytes()
        for stranger in ("OFL.txt", "..%2Fstatic.py", "inter.ttf"):
            assert client.get(f"{ROUTE_FONTS}/{stranger}").status_code == 404, stranger


# ── the light island ───────────────────────────────────────────────────────

_DECLARED = re.compile(r"(--[\w-]+): ([^;]+);")


def _block(css: str, selector: str) -> dict[str, str]:
    body = css.split(f"\n{selector} {{", 1)[1].split("\n}", 1)[0]
    return dict(_DECLARED.findall(body))


def test_the_island_gives_back_the_light_value_of_every_dark_change() -> None:
    css = generate_theme_css(Palette(DEFAULT_SEMANTIC_LIGHT))
    light, dark, island = (_block(css, s) for s in ("@theme", ".dark", ".light"))
    assert dark
    assert set(island) == set(dark)
    assert all(island[name] == light[name] for name in island)
    assert css.index("\n.light {") > css.index("\n.dark {")


def test_the_dark_variant_doses_and_code_step_aside_in_the_island(sheet: str) -> None:
    assert f"@custom-variant dark (&:where(.dark, .dark *){OUTSIDE_LIGHT_ISLAND});" in sheet
    dark_rules = re.findall(r"\.dark \.bz-c-[\w-]+[^{]*\{", sheet)
    assert dark_rules
    assert all(OUTSIDE_LIGHT_ISLAND in rule for rule in dark_rules)
    assert f"html.dark .bz-code{OUTSIDE_LIGHT_ISLAND} " in _PYGMENTS_STYLE


def test_the_island_takes_the_light_scheme_and_text(sheet: str) -> None:
    rule = re.search(r"\.light \{\s*color-scheme: light;\s*color: var\(--color-text\);", sheet)
    assert rule
