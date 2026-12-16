"""Unit tests for :class:`bretzel.components.primitives.mark.Mark`."""

from __future__ import annotations

import pytest

from bretzel.components.base import ComponentUsageError
from bretzel.components.base.testing import render_isolated
from bretzel.components.primitives.mark import Mark
from bretzel.core.serialize import serialize
from bretzel.state import ClientState, field
from bretzel.state.scopes.client import rendering_scope


class _SearchState(ClientState, persist="memory"):
    query: str = field(default="Dupont")


class TestRender:
    def test_renders_a_mark_element(self) -> None:
        with render_isolated():
            m = Mark("Dupont")
        out = serialize(m.render())
        assert out.startswith("<mark ")
        assert ">Dupont</mark>" in out

    def test_the_highlight_is_a_theme_step_and_the_ink_is_inherited(self) -> None:
        with render_isolated():
            m = Mark("Dupont")
        cls = m.render().attrs["class"]
        assert "bg-warning-mark" in cls
        assert "text-inherit" in cls

    def test_text_is_escaped(self) -> None:
        with render_isolated():
            m = Mark("<script>")
        out = serialize(m.render())
        assert "<script>" not in out
        assert "&lt;script&gt;" in out

    def test_empty_mark_has_no_children(self) -> None:
        with render_isolated():
            m = Mark()
        assert m.render().children == ()


class TestBinding:
    def test_a_binding_follows_the_client_state(self) -> None:
        with render_isolated(), rendering_scope():
            m = Mark(_SearchState().query)
        out = serialize(m.render())
        assert 'bz-text="$bz.state._SearchState.default.query"' in out
        assert ">Dupont<" not in out


class TestLeaf:
    def test_with_block_raises(self) -> None:
        with render_isolated():
            m = Mark("x")
            with pytest.raises(ComponentUsageError, match="leaf"), m:
                pass

    def test_component_content_renders_inside(self) -> None:
        from bretzel.components.primitives.icon import Icon

        with render_isolated():
            m = Mark(Icon("star"))
        out = serialize(m.render())
        assert out.startswith("<mark ") and "iconify-icon" in out
