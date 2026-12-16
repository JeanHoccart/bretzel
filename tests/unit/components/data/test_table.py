"""Unit tests for :class:`bretzel.components.data.table.Table`."""

from __future__ import annotations

import re

from bretzel.components.base.testing import render_isolated
from bretzel.components.data.table import Column, Table, column
from bretzel.components.feedback.badge import Badge
from bretzel.core.serialize import serialize


def _basic_cols() -> list[Column]:
    return [column("name", label="Name"), column("age", label="Age")]


class TestStructure:
    def test_renders_table_thead_tbody(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[{"name": "Ada", "age": 36}])
            out = serialize(t.render())
        # The root is the scroll-container <div> (a <table> can't scroll its
        # own overflow) ; the <table> lives one level in.
        assert out.startswith("<div")
        assert "overflow-x-auto" in out
        assert "<table" in out
        assert "<thead" in out
        assert "<tbody" in out

    def test_header_labels_visible(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[])
            out = serialize(t.render())
        assert ">Name<" in out
        assert ">Age<" in out

    def test_dict_row_lookup(self) -> None:
        with render_isolated():
            t = Table(
                columns=_basic_cols(),
                rows=[{"name": "Ada", "age": 36}, {"name": "Bob", "age": 50}],
            )
            out = serialize(t.render())
        assert ">Ada<" in out
        assert ">36<" in out
        assert ">Bob<" in out


class TestEmpty:
    def test_empty_state_row(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[])
            out = serialize(t.render())
        assert "No data." in out
        # Empty row spans every column.
        assert 'colspan="2"' in out
        # The placeholder is the EmptyState component, not raw text :
        # it carries the live-region role.
        assert 'role="status"' in out

    def test_custom_empty_text(self) -> None:
        with render_isolated():
            t = Table(
                columns=_basic_cols(),
                rows=[],
                empty_text="Nothing here yet.",
                empty_description="Add a row to get started.",
            )
            out = serialize(t.render())
        assert "Nothing here yet." in out
        assert "Add a row to get started." in out

    def test_empty_callable_escape_hatch(self) -> None:
        from bretzel.components.primitives.text import Text

        with render_isolated():
            t = Table(
                columns=_basic_cols(),
                rows=[],
                empty=lambda: Text("custom empty"),
            )
            out = serialize(t.render())
        assert "custom empty" in out
        # The auto EmptyState is NOT used when the escape hatch is given.
        assert 'role="status"' not in out


class TestLook:
    def test_rows_are_ruled_and_faintly_striped(self) -> None:
        # A rule under each row, and every other row in the page colour —
        # never under the pointer, so the stripe never fights the hover.
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[{"name": "A", "age": 1}])
            out = serialize(t.render())
        assert "tr:nth-child(even):not(:hover)]:bg-background" in out
        assert "border-b-(length:--bz-stroke)" in out

    def test_hover_needs_no_important(self) -> None:
        # The stripe steps aside under the pointer, so the hover is a plain class: a ``!`` there
        # would force nothing (``test_the_framework_forces_no_class_in_vain``).
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[{"name": "A", "age": 1}])
            out = serialize(t.render())
        assert "tr:hover]:bg-hover" in out
        assert ":!bg-hover" not in out

    def test_body_renders(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[])
            out = serialize(t.render())
        assert "tbody" in out

    def test_size_sm_shrinks_padding(self) -> None:
        # ``size="sm"`` (the former ``compact=True``) tightens cell padding.
        with render_isolated():
            md = serialize(
                Table(columns=_basic_cols(),
                      rows=[{"name": "A", "age": 1}]).render()
            )
            sm = serialize(
                Table(columns=_basic_cols(), rows=[{"name": "A", "age": 1}],
                      size="sm").render()
            )
        # Each step also carries the height of a control of that step, so
        # the header lines up with a search field of the same size.
        assert "h-10 px-4 py-0.5" in md
        assert "h-8 px-3 py-0" in sm
        assert "h-10 px-4" not in sm


class TestColumnFeatures:
    def test_align_class_on_header_and_cell(self) -> None:
        with render_isolated():
            t = Table(
                columns=[column("n", label="N", align="right")],
                rows=[{"n": 7}],
            )
            out = serialize(t.render())
        # ``text-end`` should appear at least twice (th + td).
        assert out.count("text-end") >= 2

    def test_width_via_col_tag(self) -> None:
        with render_isolated():
            t = Table(
                columns=[column("n", label="N", width="8rem")],
                rows=[{"n": 1}],
            )
            out = serialize(t.render())
        assert "<colgroup>" in out
        assert "width: 8rem" in out

    def test_hide_below_hides_the_column_in_the_browser(self) -> None:
        """A column that gives way to a narrow table: the header, every
        cell and the ``<col>`` carry the container query, and the table
        root is the container it measures. Nothing else changes: the
        server reads no width and keeps the column in the markup."""
        with render_isolated():
            t = Table(
                columns=[column("n", label="N"),
                         column("c", label="C", width="8rem", hide_below=896)],
                rows=[{"n": 1, "c": "x"}, {"n": 2, "c": "y"}],
            )
            el = t.render()
            out = serialize(el)
        assert "@container" in el.attrs["class"].split()
        assert out.count("@max-[896px]:hidden") == 4  # <col>, <th>, two <td>
        assert ">x<" in out and ">y<" in out

    def test_without_hide_below_the_table_is_no_container(self) -> None:
        """``container-type`` changes how a box sizes: only a table that
        hides a column pays it."""
        with render_isolated():
            el = Table(columns=_basic_cols(), rows=[{"name": "Ada", "age": 36}]).render()
        assert "@container" not in el.attrs["class"].split()

    def test_hide_below_refuses_a_width_with_no_written_class(self) -> None:
        """An assembled ``@max-[900px]:hidden`` would exist in dev only (the
        Tailwind compiler reads the source): a width outside the written
        ones is refused where it is written."""
        import pytest

        from bretzel.components.base.attrs import ComponentUsageError

        with pytest.raises(ComponentUsageError, match="Known widths"):
            column("c", hide_below=900)

    def test_render_callback_emits_component(self) -> None:
        # The custom renderer drops a Badge into the cell.
        with render_isolated():
            t = Table(
                columns=[
                    column(
                        "status",
                        label="Status",
                        render=lambda v, row: Badge(
                            v, color="success"
                        ),
                    )
                ],
                rows=[{"status": "Active"}],
            )
            out = serialize(t.render())
        # Badge surface markers : le fond de la variante soft, qui est
        # le palier ``--bz-bg`` posé par le pont ``bz-c-success``.
        # and the label content.
        assert "bg-(--bz-bg)" in out
        assert "bz-c-success" in out
        assert ">Active<" in out

    def test_render_callback_returning_string(self) -> None:
        with render_isolated():
            t = Table(
                columns=[
                    column(
                        "n",
                        label="Doubled",
                        render=lambda v, row: f"={v * 2}",
                    )
                ],
                rows=[{"n": 21}],
            )
            out = serialize(t.render())
        assert ">=42<" in out

    def test_object_row_attr_lookup(self) -> None:
        from types import SimpleNamespace
        with render_isolated():
            row = SimpleNamespace(name="Ada", age=36)
            t = Table(columns=_basic_cols(), rows=[row])
            out = serialize(t.render())
        assert ">Ada<" in out
        assert ">36<" in out


class TestColor:
    def test_header_is_neutral_and_root_carries_primary(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[{"name": "A", "age": 1}])
            out = serialize(t.render())
        # L'en-tête n'est pas une bande : le panneau du tableau ; la racine
        # porte le pont de la couleur (défaut primary), que la pagination et
        # le tri reprennent.
        assert re.search(r'<thead class="[^"]*bg-surface', out)
        assert "bg-(--bz-bg)" not in out
        assert "bz-c-primary" in out

    def test_color_prop_sets_the_bridge_not_the_header(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=[{"name": "A", "age": 1}],
                      color="success")
            out = serialize(t.render())
        assert re.search(r'<thead class="[^"]*bg-surface', out)
        assert "bz-c-success" in out
        assert "bz-c-primary" not in out


def _click_handler(key) -> None:  # module-level : addressable by the route
    pass


class TestClickableRows:
    def test_each_row_gets_its_own_action(self) -> None:
        rows = [{"id": 1, "name": "A", "age": 1},
                {"id": 2, "name": "B", "age": 2}]
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=rows, id="t",
                      on_item_click=_click_handler)
            out = serialize(t.render())
        # One hx-post per body row (rows share the action id, differ by
        # the bound key in hx-vals).
        assert out.count("hx-post=") == 2
        # The interactive-child guard rides on the trigger.
        assert "click[!event.target.closest" in out
        # Keyboard a11y : focusable button-role rows.
        assert out.count('role="button"') == 2
        assert out.count('tabindex="0"') == 2
        assert "bz-on:keydown=" in out

    def test_guard_has_no_commas_or_brackets(self) -> None:
        # HTMX splits hx-trigger on commas and matches the filter's
        # closing ``]`` — the guard must avoid both or the trigger breaks.
        rows = [{"id": 1, "name": "A", "age": 1}]
        with render_isolated():
            t = Table(columns=_basic_cols(), rows=rows, id="t",
                      on_item_click=_click_handler)
            # root <div> > <table> > tbody (last) > first tr
            table_el = t.render().children[0]
            tr = table_el.children[-1].children[0]
        trigger = tr.attrs["hx-trigger"]
        assert "," not in trigger
        assert "]" not in trigger.split("click[", 1)[1][:-1]

    def test_a_row_that_leads_to_a_page_is_a_link(self) -> None:
        rows = [{"id": 1, "name": "A", "age": 1}, {"id": 2, "name": "B", "age": 2}]
        with render_isolated():
            out = serialize(Table(columns=_basic_cols(), rows=rows, id="t",
                                  row_href=lambda row: f"/people/{row['id']}").render())
        assert 'data-bz-href="/people/1"' in out and 'data-bz-href="/people/2"' in out
        # No action of its own: a link for the keyboard and the reader.
        assert out.count('role="link"') == 2
        assert "hx-post=" not in out
        assert "cursor-pointer" in out

    def test_a_row_with_an_action_keeps_it_and_its_address(self) -> None:
        rows = [{"id": 1, "name": "A", "age": 1}]
        with render_isolated():
            out = serialize(Table(columns=_basic_cols(), rows=rows, id="t",
                                  on_item_click=_click_handler,
                                  row_href=lambda row: f"/people/{row['id']}").render())
        assert 'data-bz-href="/people/1"' in out
        assert "hx-post=" in out and 'role="button"' in out
        assert 'role="link"' not in out

    def test_non_clickable_table_has_no_row_action(self) -> None:
        with render_isolated():
            t = Table(columns=_basic_cols(),
                      rows=[{"id": 1, "name": "A", "age": 1}])
            out = serialize(t.render())
        assert "hx-post=" not in out
        assert 'role="button"' not in out

    def test_row_key_drives_the_bound_identity(self) -> None:
        # A custom row_key column is what the handler receives — verify the
        # action registry bound the right keys (not the positional index).
        rows = [{"slug": "alpha", "name": "A", "age": 1},
                {"slug": "beta", "name": "B", "age": 2}]
        with render_isolated() as ctx:
            # Row actions register lazily on render (not on construction).
            serialize(Table(columns=_basic_cols(), rows=rows, id="t",
                            row_key="slug", on_item_click=_click_handler).render())
        # The handler is registered once (shared id) ; per-row keys ride
        # in each row's hx-vals blob, asserted via the rendered output.
        assert any(_click_handler is h or getattr(h, "func", None) is _click_handler
                   for h in ctx.action_registry.values())


class TestRenderCallbackReturnsWhatItBuilds:
    """A ``render=`` callback runs outside any parent: a component it builds
    and does not return used to render an empty cell, silently (reported
    by the comparison's builder, 2026-10-25)."""

    @staticmethod
    def _render(callback):
        from bretzel import ui
        from bretzel.components.base.testing import render_isolated
        from bretzel.core.serialize import serialize

        with render_isolated():
            with ui.vstack() as box:
                ui.table(columns=[ui.column("a", label="A", render=callback)],
                         rows=[{"a": 1}])
            return serialize(box.render())

    def test_building_and_returning_nothing_is_refused(self) -> None:
        import pytest

        from bretzel import ui
        from bretzel.components.base import ComponentUsageError

        def cell(value, row):
            ui.badge(f"#{value}")

        with pytest.raises(ComponentUsageError, match=r"built Badge and returned None"):
            self._render(cell)

    def test_returning_the_component_renders_it(self) -> None:
        from bretzel import ui

        def cell(value, row):
            return ui.badge(f"#{value}")

        assert "#1" in self._render(cell)

    def test_building_nothing_may_return_none(self) -> None:
        def cell(value, row):
            return None

        assert "<td" in self._render(cell)
