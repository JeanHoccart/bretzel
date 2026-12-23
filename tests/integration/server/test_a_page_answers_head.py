"""A page answers ``HEAD`` as it answers ``GET``, with no body.

Link checkers, uptime monitors and crawlers ask ``HEAD`` first. FastAPI
adds it to no route, so every Bretzel page answered 405 to them and
looked broken from outside.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from bretzel import Bretzel, page, ui

app = Bretzel(secret_key="x" * 32, mode="dev")


@page("/")
def home() -> None:
    ui.text("home")


@page("/form", methods=["POST"])
def form() -> None:
    ui.text("posted")


app.include(home, form)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_a_page_answers_head(client) -> None:
    got, head = client.get("/"), client.head("/")
    assert head.status_code == got.status_code == 200
    assert head.headers["content-type"] == got.headers["content-type"]
    assert head.content == b""


def test_a_page_that_only_takes_post_still_refuses_head(client) -> None:
    assert client.head("/form").status_code == 405
