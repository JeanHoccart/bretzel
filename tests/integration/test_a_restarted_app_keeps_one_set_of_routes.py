"""Une app qui redémarre garde UN jeu de routes, pas un par démarrage.

La même app démarre chaque fois qu'un client de test s'ouvre après que le
précédent s'est fermé : chaque test ``Visitor``, et la page ``/testing`` de
la vitrine, qui en lance un à chaque clic. Le démarrage enregistrait ses
routes sans retirer celles du précédent : 15, 30, 45… la table grossissait
tant que le processus vivait (mesuré le 2026-12-10).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from bretzel import Bretzel, page, ui


@page("/")
def accueil() -> None:
    ui.text("ok")


def test_three_starts_leave_the_routes_of_one() -> None:
    app = Bretzel(secret_key="restart-bench-secret-0123456789abcdef", css="browser",
                  api_docs=True)
    app.include(accueil)

    @app.fastapi.get("/own")
    def own() -> dict:
        return {}

    counts = []
    for _ in range(3):
        with TestClient(app) as client:
            assert client.get("/").status_code == 200
            assert client.get("/own").status_code == 200
        counts.append(len(app.fastapi.routes))
    assert counts[0] == counts[1] == counts[2], counts
    assert sum(getattr(r, "path", "") == "/own" for r in app.fastapi.routes) == 1
