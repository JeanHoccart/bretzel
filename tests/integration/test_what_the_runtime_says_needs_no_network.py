"""Ce que le runtime dit seul, serveur coupé, la page l'a déjà.

Quand une action n'atteint pas le serveur, le runtime affiche un toast
d'erreur (``bridge.js``, ``requestFailed``). Son icône et la croix de
fermeture étaient demandées au réseau à ce moment-là — quand il n'y en a
justement pas : la place de l'icône restait vide (vu le 2026-12-09). Une
page complète porte donc leurs glyphes dans son bloc de données
(``render/icons.py``, ``#bz-icons``), qu'un toast les dessine ou non.

Et un refus du serveur (signature périmée, page restée inactive) se dit
dans la langue de la page : ``request.refused`` voyage dans l'enveloppe
avec les autres textes du runtime.
"""

from __future__ import annotations

import json
import re

from bretzel import Bretzel, page, ui
from bretzel.components.feedback.notification.notification import RUNTIME_GLYPHS
from bretzel.render.languages.fr import TEXTS as FR
from bretzel.runtime.protocol import ICONS_DATA_ID
from tests.integration.test_the_app_language_reaches_the_document import document_of


@page("/")
def accueil() -> None:
    ui.text("Une page sans icône")


app = Bretzel(title="hors-ligne", secret_key="no-network-bench-secret-0123456789", lang="fr")
app.include(accueil)


def preloaded_icons(html: str) -> set[str]:
    block = re.search(rf'<script type="application/json" id="{ICONS_DATA_ID}">(.*?)</script>',
                      html, re.S)
    assert block, "la page ne porte aucun bloc de glyphes"
    return {f"{s['prefix']}:{name}" for s in json.loads(block.group(1)) for name in s["icons"]}


def test_the_error_toast_glyphs_ride_every_full_page() -> None:
    html = document_of(app)
    needed = set(RUNTIME_GLYPHS)
    assert len(needed) == 2, needed
    missing = needed - preloaded_icons(html)
    assert not missing, f"glyphes du toast d'erreur absents de la page : {missing}"


def test_a_server_refusal_is_said_in_the_page_language() -> None:
    html = document_of(app)
    assert FR["request.refused"] in html, "le refus n'arrive pas en français dans l'enveloppe"
