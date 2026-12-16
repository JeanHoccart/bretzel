"""The visitor's page: what it selects, what it counts as shown.

Two readings carry every gesture and every check:

- the selectors htmx reads in ``hx-include`` — the framework writes
  ``:not(:has(…))`` and attribute tests, and a selector read wrong would
  leave a carrier's value out of the POST in silence;
- the shown text — what ``innerText`` keeps: no hidden element, no
  template, no closed ``<details>`` body, a line break where a flex or
  grid child starts, ``hidden`` with its desktop breakpoints.
"""

from __future__ import annotations

import pytest

from bretzel.testing._dom import SelectorError, parse, select, visible_text


def ids(html: str, selector: str) -> list[str]:
    return [el.id for el in select(parse(html), selector)]


def test_the_selectors_the_framework_writes_are_read() -> None:
    html = ('<div id="r"><input id="a" type="hidden" name="x"/><input id="b" type="file"/>'
            '<span><input id="c" data-bz-radio-value=""/></span></div><div id="s"></div>')
    assert ids(html, "#r input:not([type=file])") == ["a", "c"]
    assert ids(html, "#r input[data-bz-radio-value]") == ["c"]
    assert ids(html, "#r:not(:has(input[type=file]))") == []
    assert ids(html, "#s:not(:has(input[type=file]))") == ["s"]
    assert ids(html, "#r > input") == ["a", "b"]
    assert ids(html, "#r input[type=hidden], #r span input") == ["a", "c"]


def test_a_selector_it_cannot_read_is_refused_not_guessed() -> None:
    with pytest.raises(SelectorError):
        select(parse("<p></p>"), "p ~ p")


@pytest.mark.parametrize("html", [
    '<p hidden>secret</p>',
    '<p style="display: none">secret</p>',
    '<template><p>secret</p></template>',
    '<p class="hidden">secret</p>',
    '<p class="lg:hidden">secret</p>',
    '<details><summary>open me</summary><p>secret</p></details>',
    '<input type="hidden" value="secret"/>',
    '<script>secret</script>',
])
def test_what_is_hidden_is_not_shown(html: str) -> None:
    assert "secret" not in visible_text(parse(f"<body>{html}</body>"))


@pytest.mark.parametrize("html", [
    '<p>shown</p>',
    '<p class="hidden md:block">shown</p>',
    '<p aria-hidden="true">shown</p>',
    '<details open><summary>s</summary><p>shown</p></details>',
])
def test_what_is_on_screen_is_shown(html: str) -> None:
    assert "shown" in visible_text(parse(f"<body>{html}</body>"))


def test_a_flex_child_starts_its_own_line() -> None:
    text = visible_text(parse('<div class="flex flex-col"><span>one</span><span>two</span></div>'))
    assert text.splitlines() == ["one", "two"]
    inline = visible_text(parse("<p><span>one</span><b>two</b></p>"))
    assert inline == "onetwo"


def test_table_cells_are_read_apart() -> None:
    text = visible_text(parse("<table><tr><td>Name</td><td>Age</td></tr></table>"))
    assert text.split() == ["Name", "Age"]
