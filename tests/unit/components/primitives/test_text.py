"""Unit tests for :class:`bretzel.components.primitives.text.Text`."""

from __future__ import annotations

import re

import pytest

from bretzel.components.base.testing import render_isolated
from bretzel.components.primitives.text import Text
from bretzel.core.serialize import serialize

# ───────────────────────────────────────────────────────────────────────────
# Construction + content
# ───────────────────────────────────────────────────────────────────────────


class TestContent:
    def test_positional_content(self) -> None:
        with render_isolated():
            t = Text("Hello")
        out = serialize(t.render())
        assert ">Hello<" in out

    def test_default_tag_span(self) -> None:
        with render_isolated():
            t = Text("Hi")
        out = serialize(t.render())
        assert "<span" in out

    def test_custom_tag(self) -> None:
        with render_isolated():
            t = Text("Hi", tag="p")
        out = serialize(t.render())
        assert "<p" in out

    def test_html_content_escaped(self) -> None:
        with render_isolated():
            t = Text("<script>")
        out = serialize(t.render())
        assert "<script>" not in out
        assert "&lt;script&gt;" in out


# ───────────────────────────────────────────────────────────────────────────
# Children — a line composed of inline runs
# ───────────────────────────────────────────────────────────────────────────


class TestChildren:
    def test_children_render_inline_in_the_span(self) -> None:
        from bretzel.components.primitives.mark import Mark

        with render_isolated(), Text(size="sm") as t:
            Text("Invoice for ")
            Mark("Dupont")
        out = serialize(t.render())
        assert out.startswith('<span class="leading-normal text-sm">')
        assert '<span class="leading-normal">Invoice for </span><mark' in out
        assert ">Dupont</mark></span>" in out
        assert "<div" not in out

    def test_modifiers_apply_to_the_whole_line(self) -> None:
        with render_isolated(), Text(color="muted", weight="semibold") as t:
            Text("a")
        root = t.render()
        assert "font-semibold" in root.attrs["class"]
        assert "text-(--bz-text)" in root.attrs["class"]

    def test_text_and_a_with_block_is_refused(self) -> None:
        from bretzel.components.base import ComponentUsageError

        with render_isolated():
            t = Text("Hi")
            with pytest.raises(ComponentUsageError, match="one or the other"), t:
                pass

    def test_an_empty_text_and_a_with_block_is_refused(self) -> None:
        from bretzel.components.base import ComponentUsageError

        with render_isolated():
            t = Text("")
            with pytest.raises(ComponentUsageError, match="one or the other"), t:
                pass

    def test_a_block_child_is_refused(self) -> None:
        from bretzel.components.base import ComponentUsageError
        from bretzel.components.layout.stack import VStack

        with render_isolated(), Text() as t:
            VStack()
        with pytest.raises(ComponentUsageError, match=r"ui\.vstack\(\) renders a <div>"):
            t.render()

    def test_a_paragraph_child_is_refused(self) -> None:
        from bretzel.components.base import ComponentUsageError

        with render_isolated(), Text(tag="p") as t:
            Text("inner", tag="p")
        with pytest.raises(ComponentUsageError, match="renders a <p>"):
            t.render()

    def test_inline_children_pass(self) -> None:
        from bretzel.components.actions.link import Link
        from bretzel.components.feedback.badge import Badge
        from bretzel.components.primitives.icon import Icon

        with render_isolated(), Text(tag="p") as t:
            Icon("star")
            Text("word", tooltip="its anchor is not the word")
            Link("docs", href="/docs")
            Badge("New")
        out = serialize(t.render())
        assert "iconify-icon" in out and "<a " in out
        # The word's tooltip anchor is inline: a <div> would break the <p>.
        assert "<div" not in out
        assert re.search(r"<span [^>]*data-bz-tip-root", out)

    def test_a_hidden_child_adds_nothing_to_judge(self) -> None:
        from bretzel.components.layout.stack import VStack

        with render_isolated(), Text() as t:
            VStack(visible=False)
            Text("shown")
        assert ">shown<" in serialize(t.render())

    def test_a_composed_line_is_a_button_label(self) -> None:
        from bretzel.components.actions.button import Button
        from bretzel.components.layout.stack import VStack
        from bretzel.components.primitives.mark import Mark

        with render_isolated():
            with VStack() as stack:
                with Text() as label:
                    Text("Open ")
                    Mark("INV-2041")
                Button(label)
            assert len(stack._children) == 1
        out = serialize(stack.render())
        assert "<button" in out and "<mark" in out
        assert out.count("INV-2041") == 1

    def test_a_composed_line_is_a_table_cell(self) -> None:
        from bretzel.components.data.table import Table, column
        from bretzel.components.primitives.mark import Mark

        def cell(value, row):
            with Text() as line:
                Text("Client ")
                Mark(value)
            return line

        with render_isolated():
            table = Table(columns=[column("name", render=cell)],
                          rows=[{"name": "Dupont"}])
            out = serialize(table.render())
        assert "<td" in out and ">Dupont</mark>" in out


class TestComponentContent:
    """Text.content accepts a Component (universal contract). The
    inner component must render properly inside the <span> AND must
    NOT remain in the parent's _children (double-render risk)."""

    def test_component_content_renders_inner(self) -> None:
        from bretzel.components.primitives.icon import Icon

        with render_isolated():
            t = Text(Icon("save"))
        out = serialize(t.render())
        # The inner Icon renders as an <iconify-icon>.
        assert "iconify-icon" in out
        # No leaked Python repr.
        assert "object at 0x" not in out

    def test_component_content_detached_from_parent(self) -> None:
        from bretzel.components.layout.stack import VStack
        from bretzel.components.primitives.icon import Icon

        with render_isolated():
            with VStack() as stack:
                Text(Icon("save"))
            # Only the Text remains in the stack — the Icon was
            # adopted into the Text and detached.
            assert len(stack._children) == 1
            assert isinstance(stack._children[0], Text)


# ───────────────────────────────────────────────────────────────────────────
# Theme classes — modifiers compose
# ───────────────────────────────────────────────────────────────────────────


class TestModifiers:
    def test_root_class_emitted(self) -> None:
        with render_isolated():
            t = Text("Hi")
        out = serialize(t.render())
        assert 'class="leading-normal"' in out

    @pytest.mark.parametrize(
        ("size", "expected"),
        [
            ("xs", "text-xs"),
            ("sm", "text-sm"),
            ("md", "text-base"),
            ("lg", "text-lg"),
            ("xl", "text-xl"),
        ],
    )
    def test_size(self, size: str, expected: str) -> None:
        with render_isolated():
            t = Text("Hi", size=size)
        assert expected in serialize(t.render())

    @pytest.mark.parametrize(
        ("weight", "expected"),
        [
            ("normal", "font-normal"),
            ("medium", "font-medium"),
            ("semibold", "font-semibold"),
            ("bold", "font-bold"),
        ],
    )
    def test_weight(self, weight: str, expected: str) -> None:
        with render_isolated():
            t = Text("Hi", weight=weight)
        assert expected in serialize(t.render())

    def test_align_left(self) -> None:
        with render_isolated():
            t = Text("Hi", align="left")
        assert "text-left" in serialize(t.render())

    def test_italic(self) -> None:
        with render_isolated():
            t = Text("Hi", italic=True)
        assert "italic" in serialize(t.render())

    def test_truncate(self) -> None:
        with render_isolated():
            t = Text("Hi", truncate=True)
        assert "truncate" in serialize(t.render())

    def test_decoration_underline(self) -> None:
        with render_isolated():
            t = Text("Hi", decoration="underline")
        out = serialize(t.render())
        assert "underline" in out

    def test_color_falls_back_to_template(self) -> None:
        # No theme palette wired → template falls back to verbatim
        # color name (semantic colors render fine that way).
        with render_isolated():
            t = Text("Hi", color="primary")
        assert "text-(--bz-text)" in serialize(t.render())
        assert "bz-c-primary" in serialize(t.render())

    def test_user_classes_appended(self) -> None:
        with render_isolated():
            t = Text("Hi", classes="custom-class")
        assert "custom-class" in serialize(t.render())


# ───────────────────────────────────────────────────────────────────────────
# Composition with siblings
# ───────────────────────────────────────────────────────────────────────────


class TestComposition:
    def test_two_texts_distinct_ids(self) -> None:
        with render_isolated() as ctx:
            a = Text("A")
            b = Text("B")
        assert a.id != b.id
        assert a in ctx.root_children
        assert b in ctx.root_children
