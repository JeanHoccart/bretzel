"""``p.login()`` signe une fenêtre, ``p.state(…, of=)`` lit ses états.

Le probe ne savait lire qu'un ``AppState`` : une session se désigne par un
cookie signé, et rien ne le lisait. Un scénario derrière une connexion ne
pouvait ni s'ouvrir (il fallait remplir le formulaire de l'app) ni se
mesurer. Ici, sans navigateur : une « fenêtre » ne prête au probe que ses
cookies, ceux que ``login()`` lui pose et que le serveur lui renvoie.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel
from bretzel.probe import Probe, ScopeNotReadableError
from bretzel.server import auth
from bretzel.server.auth import COOKIE_AUTH, COOKIE_SESSION, identity_cookies
from bretzel.state import AppState, PageState, SessionState, UserState, field

SECRET = "k" * 32
API = {"Authorization": "Bearer programme"}


class Panier(SessionState):
    lignes: int = field(default=0)


class Preferences(UserState):
    visites: int = field(default=0)


class Compteur(AppState):
    n: int = field(default=0)


class Filtre(PageState):
    texte: str = field(default="")


def make_app() -> Bretzel:
    app = Bretzel(secret_key=SECRET)

    @app.fastapi.post("/api/plus")
    def plus() -> dict:
        Panier().lignes += 1
        if auth.user_id():
            Preferences().visites += 1
        return {"user": auth.user_id()}

    return app


class _Context:
    """Ce que le probe lit d'un contexte Playwright : ses cookies, et ceux
    qu'on lui pose."""

    def __init__(self, client: TestClient) -> None:
        self._client = client

    def cookies(self, url: str) -> list[dict[str, str]]:
        return [{"name": k, "value": v} for k, v in self._client.cookies.items()]

    def add_cookies(self, cookies: list[dict[str, str]]) -> None:
        for c in cookies:
            self._client.cookies.set(c["name"], c["value"])


def window(name: str, client: TestClient) -> SimpleNamespace:
    return SimpleNamespace(name=name, page=SimpleNamespace(context=_Context(client)))


def test_a_signed_in_window_reads_its_session_and_its_user(tmp_path: Path) -> None:
    app = make_app()
    with TestClient(app) as signed, TestClient(app) as anonymous:
        a, b = window("f1", signed), window("f2", anonymous)
        p = Probe("http://testserver", (a, b), size=(1280, 700), out=tmp_path, app=app)

        p.login("u-1", window=a)
        assert signed.post("/api/plus", headers=API).json() == {"user": "u-1"}
        assert anonymous.post("/api/plus", headers=API).json() == {"user": None}

        assert p.state(Panier, of=a).lignes == 1
        assert p.state(Preferences, of=a).visites == 1
        assert p.state(Panier, of=b).lignes == 1
        with pytest.raises(ScopeNotReadableError, match="not signed in"):
            p.state(Preferences, of=b)
        # Deux sessions : ce que l'une écrit, l'autre ne le lit pas.
        signed.post("/api/plus", headers=API)
        assert (p.state(Panier, of=a).lignes, p.state(Panier, of=b).lignes) == (2, 1)
        assert p.state(Compteur).n == 0


def test_what_cannot_be_read_says_why(tmp_path: Path) -> None:
    app = make_app()
    with TestClient(app) as client:
        a = window("f1", client)
        p = Probe("http://testserver", (a,), size=(1280, 700), out=tmp_path, app=app)
        with pytest.raises(ScopeNotReadableError, match="no session yet"):
            p.state(Panier, of=a)
        with pytest.raises(ScopeNotReadableError, match="say whose"):
            p.state(Panier)
        with pytest.raises(ScopeNotReadableError, match="PageState"):
            p.state(Filtre, of=a)
        away = Probe("http://testserver", (a,), size=(1280, 700), out=tmp_path, app=None)
        with pytest.raises(ScopeNotReadableError, match="thread mode"):
            away.login("u-1")


def test_a_cookie_signed_for_another_session_names_nobody() -> None:
    """Le cookie d'identité est lié à sa session : recollé sur une autre,
    il n'ouvre rien — comme dans l'app."""
    config = make_app().config
    first, second = identity_cookies(config, "u-1"), identity_cookies(config, "u-2")
    assert auth.identity_of_cookies(config, first)[1] == "u-1"
    mixed = {COOKIE_SESSION: second[COOKIE_SESSION], COOKIE_AUTH: first[COOKIE_AUTH]}
    session, user = auth.identity_of_cookies(config, mixed)
    assert session is not None and user is None
