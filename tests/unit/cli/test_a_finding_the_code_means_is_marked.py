"""Un constat voulu se marque à sa ligne : ``# bretzel: allow <règle> — <raison>``.

Avant le 2026-11-28, un constat voulu (le banc de ``ui.html``, un
``hx-include`` démontré à la main) ne s'excusait que dans une liste gardée
par les tests du dépôt. Le hook du plugin, qui tourne dans toute app, ne la
lisait pas : il le réaffichait à chaque fichier touché.

Les deux versants : le marqueur excuse SON constat, sur SON instruction
(en fin de ligne, ou seul sur la ligne du dessus) ; il n'excuse ni une
autre règle, ni le corps d'un bloc, et un marqueur sans raison, sans
règle connue ou qui n'excuse plus rien est un constat lui-même.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

from bretzel.lint import run

RULE = "non-literal-html"


def findings(tmp_path: Path, source: str, *, rules: tuple[str, ...] | None = (RULE,)):
    (tmp_path / "app.py").write_text(textwrap.dedent(source), encoding="utf-8")
    return [(f.rule, f.line) for f in run([tmp_path], rules=rules).findings]


def test_unmarked_the_finding_stands(tmp_path: Path) -> None:
    assert findings(tmp_path, """
        from bretzel import ui
        def page(s):
            ui.html(s)
    """) == [(RULE, 4)]


def test_a_marker_at_the_end_of_the_line_excuses_it(tmp_path: Path) -> None:
    assert findings(tmp_path, """
        from bretzel import ui
        def page(s):
            ui.html(s)  # bretzel: allow non-literal-html — the page's own markdown
    """) == []


def test_a_marker_on_the_line_above_excuses_the_statement(tmp_path: Path) -> None:
    assert findings(tmp_path, """
        from bretzel import ui
        def page(s):
            # bretzel: allow non-literal-html — the page's own markdown
            ui.html(
                s,
            )
    """) == []


def test_a_marker_for_another_rule_excuses_nothing(tmp_path: Path) -> None:
    found = findings(tmp_path, """
        from bretzel import ui
        def page(s):
            ui.html(s)  # bretzel: allow mixed-sizes — wrong rule
    """, rules=None)
    assert (RULE, 4) in found


def test_a_marker_on_a_block_header_does_not_cover_its_body(tmp_path: Path) -> None:
    found = findings(tmp_path, """
        from bretzel import ui
        def page(s):
            # bretzel: allow non-literal-html — the header only
            with ui.vstack():
                ui.html(s)
    """)
    assert (RULE, 6) in found
    assert ("allow-marker", 4) in found      # and it excuses nothing: stale


def test_a_marker_without_a_reason_is_a_finding_and_excuses_nothing(tmp_path: Path) -> None:
    found = findings(tmp_path, """
        from bretzel import ui
        def page(s):
            ui.html(s)  # bretzel: allow non-literal-html
    """)
    assert (RULE, 4) in found and ("allow-marker", 4) in found


def test_a_marker_naming_no_rule_is_a_finding(tmp_path: Path) -> None:
    assert ("allow-marker", 3) in findings(tmp_path, """
        from bretzel import ui
        x = 1  # bretzel: allow no-such-rule — typo
    """)


def test_a_stale_marker_is_judged_only_when_its_rule_ran(tmp_path: Path) -> None:
    source = """
        from bretzel import ui
        x = 1  # bretzel: allow non-literal-html — the html went away
    """
    assert findings(tmp_path, source) == [("allow-marker", 3)]
    assert findings(tmp_path, source, rules=("mixed-sizes",)) == []
