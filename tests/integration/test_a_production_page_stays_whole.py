"""Gate : les pages du playground, servies en PRODUCTION, deux fois de suite.

Toutes les autres suites servent en ``mode="dev"``, où le framework
revérifie ce qu'il garde en mémoire. La production ne revérifie rien : deux
colonnes d'un tableau y partageaient leurs ids, et une page rendue depuis
la mémoire perdait son calendrier (audit du 2026-12-21), sans qu'aucun test
rougisse.

Ce qui est jugé, au premier rendu puis à celui qui sort de la mémoire :
la page répond 200, aucun ``id`` n'y est écrit deux fois, et chaque pièce
partagée qu'un élément nomme est dans la page.
"""

from __future__ import annotations

import re
from collections import Counter

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel
from tests._playground_pages import PLAYGROUND_PATHS

#: Une page dont le contenu est inerte (``<template>``) ou montré en texte.
_INERT = re.compile(r"<template\b.*?</template>|<!--.*?-->|<script\b.*?</script>", re.S)
_ID = re.compile(r'<[a-zA-Z][^<>]*?\sid="([^"]+)"')
_NAMED_PART = re.compile(r'data-bz-part="([^"]+)"')


@pytest.fixture(scope="module")
def client():
    from examples.playground import main as playground

    app = Bretzel(secret_key="p" * 32, mode="prod")
    app.include(playground.routes.PAGES)
    with TestClient(app, raise_server_exceptions=False) as served:
        yield served


def wrongs(html: str) -> list[str]:
    live = _INERT.sub("", html)
    twice = [name for name, n in Counter(_ID.findall(live)).items() if n > 1]
    parts = {name for name in _NAMED_PART.findall(live) if html.count(name) < 2}
    return [f"id {name!r} écrit deux fois" for name in twice] + [
        f"pièce partagée {name!r} absente" for name in parts]


def test_the_sweep_is_not_vacuous() -> None:
    assert len(PLAYGROUND_PATHS) >= 80


@pytest.mark.parametrize("path", PLAYGROUND_PATHS)
def test_a_page_is_whole_the_first_time_and_from_memory(client, path: str) -> None:
    for turn in ("premier rendu", "rendu depuis la mémoire"):
        response = client.get(path)
        assert response.status_code == 200, f"{path}, {turn} : {response.status_code}"
        assert wrongs(response.text) == [], f"{path}, {turn}"


def test_the_gate_bites() -> None:
    assert wrongs('<b id="a"></b><i id="a"></i>') == ["id 'a' écrit deux fois"]
    assert wrongs('<i data-bz-part="k1"></i>') == ["pièce partagée 'k1' absente"]
    assert wrongs('<b id="a"></b><template><i id="a"></i></template>') == []
