"""L'onglet qui écrit ne se rediffuse pas à lui-même.

Une zone ``@refreshable`` reçoit son HTML DANS la
réponse de l'action qui a muté ``Etat``. Le signal temps réel part
ensuite vers les autres clients — et partait aussi vers celui qui venait
d'écrire, qui redemandait donc chacune de ses zones pour obtenir
exactement ce qu'il affichait déjà.

Mesuré sur ``examples/kanban`` avant l'exclusion : cocher une sous-tâche
coûtait **cinq requêtes et 354 Ko** — l'action à 177 Ko, plus quatre
re-lectures qui renvoyaient la même chose. Après : **une requête**.

Depuis le 2026-12-07, les onglets d'un navigateur partagent UN flux
(``index.js``, ``ensureSse`` : six onglets tenaient les six connexions
HTTP/1.1 d'un hôte, et plus rien ne passait). Le courtier ne peut donc
plus sauter la connexion de l'émetteur : il MARQUE le signal de l'id de
l'onglet, ``"<état> <onglet>"``, et c'est l'onglet qui jette son écho
(``tests/runtime_js/test_tabs_share_one_live_stream.py``).

Les versants
-------------
- le flux de la session émettrice porte la marque ;
- le flux d'une AUTRE session ne la porte pas : un id d'onglet lu
  ailleurs se forgerait dans un ``X-Bretzel-Tab``, et les onglets de la
  victime jetteraient les changements du faussaire comme leur écho ;
- un émetteur muet (sans onglet) laisse le signal nu : tout le monde
  relit, c'est plus cher et c'est correct.

⚠️ Ce dépôt n'a **aucun** test ``async def`` et pas de ``pytest-asyncio``
(cf. ``pyproject.toml``). Chaque scénario tourne donc dans son propre
``asyncio.run`` : le flux est un générateur asynchrone dont le ``finally``
retire la connexion, il doit vivre et mourir dans la même boucle que les
assertions.
"""

from __future__ import annotations

import asyncio
from typing import Any

from bretzel.server.sse import MemoryBroker

_ETAT = "app.features.donnees::Tableau"


def _recus(**publie: str) -> dict[str, list[str]]:
    """Deux navigateurs, s1 et s2, abonnés ; publie ; rend les données
    reçues par session."""

    async def tour() -> dict[str, list[str]]:
        broker = MemoryBroker()
        flux = {s: broker.connect(s) for s in ("s1", "s2")}
        for f in flux.values():
            assert (await f.__anext__()).startswith(":")  # le bonjour
        broker.subscribe("s1", _ETAT)
        broker.subscribe("s2", _ETAT)
        broker.publish(_ETAT, **publie)
        recus: dict[str, list[str]] = {}
        for session, f in flux.items():
            try:
                chunk: Any = await asyncio.wait_for(f.__anext__(), timeout=0.05)
            except TimeoutError:
                chunk = ""
            recus[session] = [line[len("data: "):] for line in chunk.split("\n")
                              if line.startswith("data: ")]
            await f.aclose()
        return recus

    return asyncio.run(tour())


def test_the_bench_really_delivers() -> None:
    """Plancher : sans livraison, les versants ne mesurent rien."""
    assert _recus() == {"s1": [_ETAT], "s2": [_ETAT]}


def test_the_writers_session_gets_the_marked_signal() -> None:
    recus = _recus(except_tab="onglet-a", writer_session="s1")
    assert recus["s1"] == [f"{_ETAT} onglet-a"], recus


def test_another_session_never_reads_the_writers_tab() -> None:
    """Le versant de sécurité : l'id ne sort pas de la session."""
    recus = _recus(except_tab="onglet-a", writer_session="s1")
    assert recus["s2"] == [_ETAT], recus


def test_a_silent_writer_leaves_the_signal_bare() -> None:
    """Sans session émettrice, rien à marquer : tout le monde relit."""
    assert _recus(except_tab="onglet-a") == {"s1": [_ETAT], "s2": [_ETAT]}
