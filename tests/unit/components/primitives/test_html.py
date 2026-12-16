"""``Html`` — le balisage sort tel quel, moins ce qui s'exécuterait.

Le contrat, pas la chaîne : on n'épingle pas la classe marqueur ailleurs
que là où elle EST le contrat (le sélecteur d'ancrage de l'audit).
"""

from __future__ import annotations

import pytest

from bretzel.components.base import ComponentUsageError
from bretzel.components.base.testing import render_isolated
from bretzel.components.primitives.html.html import Html
from bretzel.core.serialize import serialize
from bretzel.state import ClientState, field
from bretzel.state.scopes.client import rendering_scope


class HtmlState(ClientState, persist="memory"):
    """Un état client, pour fabriquer une vraie ``ClientBinding``."""

    source: str = field(default="<b>x</b>")


def render(*args, **kwargs) -> str:
    with render_isolated():
        return serialize(Html(*args, **kwargs).render())


class TestVerbatim:
    def test_markup_is_not_escaped(self) -> None:
        """La raison d'être du composant. Si ça casse, il ne sert plus."""
        out = render("<b>gras</b>")
        assert "<b>gras</b>" in out
        assert "&lt;b&gt;" not in out

    def test_a_script_tag_is_dropped_whole(self) -> None:
        """Un texte venu des données ne fait pas planter la page : le
        ``<script>`` part avec son contenu (``bretzel.core.sanitize``) ; le
        corpus hostile est dans ``test_no_script_survives_the_page``."""
        out = render("<p>a</p><script>x=1</script>")
        assert "<p>a</p>" in out and "script" not in out and "x=1" not in out

    def test_attributes_inside_the_content_survive(self) -> None:
        out = render("<iframe title='Carte' srcdoc='<p>hi</p>'></iframe>")
        assert 'title="Carte" srcdoc="&lt;p&gt;hi&lt;/p&gt;"' in out

    def test_empty_content_still_renders_the_wrapper(self) -> None:
        """Les kwargs universels ont besoin d'un porteur, même sans
        contenu — sinon ``id=`` / ``classes=`` tomberaient dans le vide."""
        out = render("", id="mine")
        assert 'id="mine"' in out

    def test_none_content_is_treated_as_empty(self) -> None:
        assert render() == render("")


class TestWrapper:
    def test_default_tag_is_a_div(self) -> None:
        assert render("<b>x</b>").startswith("<div ")

    def test_tag_kwarg_changes_the_wrapper(self) -> None:
        assert render("<b>x</b>", tag="span").startswith("<span ")

    def test_marker_class_is_present(self) -> None:
        """``bz-html`` est le contrat : c'est la prise CSS de l'app ET le
        sélecteur d'ancrage de l'audit navigateur (`checklist.py`)."""
        assert "bz-html" in render("<b>x</b>")

    def test_user_classes_join_the_marker(self) -> None:
        out = render("<b>x</b>", classes="text-sm")
        assert "bz-html" in out and "text-sm" in out


class TestConstructorRefusals:
    def test_client_binding_raises(self) -> None:
        """Décision de SÉCURITÉ : un binding ferait écrire du balisage au
        runtime depuis l'état client."""
        with render_isolated(), rendering_scope():
            state = HtmlState()
            with pytest.raises(ComponentUsageError, match="ClientBinding"):
                Html(state.source)

    def test_component_raises(self) -> None:
        """``content`` est une string de balisage, pas un slot — un
        Component y serait stringifié en son repr Python."""
        from bretzel.components.primitives.text import Text

        with render_isolated(), pytest.raises(ComponentUsageError,
                                             match="Component"):
            Html(Text("salut"))

    def test_the_refusal_names_the_alternative(self) -> None:
        """Un message qui dit « non » sans dire « fais plutôt ceci »
        oblige à relire la source du framework."""
        with render_isolated(), rendering_scope():
            state = HtmlState()
            with pytest.raises(ComponentUsageError) as exc:
                Html(state.source)
        assert "PageState" in str(exc.value)
