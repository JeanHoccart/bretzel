"""``ui.icon_button(href=…)`` is a link, as ``ui.button(href=…)`` is one."""

from __future__ import annotations


def archive() -> None:
    """A server action, at module level as every handler must be."""


class TestAnIconButtonCanBeALink:
    """``href=`` makes it an ``<a>``, as it makes ``ui.button`` one — it
    used to land on a ``<button>``, where it did nothing."""

    def test_href_renders_an_anchor(self) -> None:
        from bretzel.components.actions.icon_button import IconButton
        from bretzel.components.base.testing import render_isolated
        from bretzel.core.serialize import serialize

        with render_isolated():
            html = serialize(IconButton("github", href="https://x.dev",
                                        external=True, aria_label="Source").render())
        assert html.startswith("<a ") and 'href="https://x.dev"' in html
        assert 'target="_blank"' in html and 'rel="noopener noreferrer"' in html
        assert 'type="button"' not in html

    def test_href_and_on_click_make_a_link_that_acts(self) -> None:
        """Both together: a real link that also posts its action (the plain
        click acts, a modified click opens the address — ``bridge.js``)."""
        from bretzel.components.actions.icon_button import IconButton
        from bretzel.components.base.testing import render_isolated
        from bretzel.core.serialize import serialize

        with render_isolated():
            html = serialize(IconButton("archive", href="/t/3", on_click=archive,
                                        aria_label="Archive").render())
        assert html.startswith("<a ") and 'href="/t/3"' in html and "hx-post=" in html
