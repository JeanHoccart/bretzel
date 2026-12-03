"""Le drain ne rend que les zones que le navigateur a sous les yeux.

Une zone suit les CLASSES d'état qu'elle lit, pas une page. Une classe
partagée par plusieurs écrans atteint donc toutes leurs zones, et
``enqueue_readers`` les enfilait toutes : le serveur rendait celles des
autres pages, les sérialisait, les envoyait, et le navigateur les jetait
faute de cible. Rien ne lève, rien ne s'affiche de travers — c'est du
temps serveur brûlé, invisible.

Mesuré le 2026-09-05 sur ``examples/mad`` : une action depuis
``/patients`` rendait aussi la zone du tableau de bord, **8,4 ms** contre
9,6 ms pour la zone utile — près de la moitié du drain.

⚠️ Le test le plus important de ce fichier est
:func:`test_without_the_header_nothing_is_rendered`. Un en-tête absent,
vide ou non prouvé ne rend AUCUNE zone : sinon un client pourrait nommer
(ou omettre de nommer) les zones d'une page qu'il n'a pas le droit
d'ouvrir et les recevoir rendues. Chaque zone servie porte une preuve
(``id~preuve``, ``data-bz-zp``), liée à l'utilisateur ou à la session.
"""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from bretzel import Bretzel, page, refreshable, ui
from bretzel.runtime.protocol import HEADER_ZONES
from bretzel.server.handlers import encode_action_id, sign_action
from bretzel.state import SessionState, field
from tests._session import proven, session_of, zones_header

_SECRET = "x" * 32

_app = Bretzel(secret_key=_SECRET, mode="dev")


class Compteur(SessionState):
    n: int = field(default=0)


#: Deux zones sur LA MÊME classe, une par page — la configuration qui
#: produit le gaspillage. Chacune écrit un marqueur reconnaissable pour
#: qu'on puisse dire laquelle a été rendue.
@refreshable
def zone_accueil() -> None:
    ui.text(f"ACCUEIL={Compteur().n}")


@refreshable
def zone_ailleurs() -> None:
    ui.text(f"AILLEURS={Compteur().n}")


def incrementer() -> None:
    Compteur().n += 1


@page("/")
def accueil() -> None:
    zone_accueil()


@page("/ailleurs")
def ailleurs() -> None:
    zone_ailleurs()


_app.include(accueil)
_app.include(ailleurs)


def _agir(client: TestClient, entetes: dict[str, str], *, brut: bool = False) -> str:
    """Déclencher l'action et rendre le corps de la réponse.

    ``entetes`` s'écrit à l'ancienne (``id``, ``id:empreinte:lectures``) ;
    sauf ``brut``, chaque id reçoit la preuve que le serveur aurait posée.
    """
    if not brut and HEADER_ZONES in entetes:
        entetes = {**entetes, HEADER_ZONES: proven(client, entetes[HEADER_ZONES])}
    action_id = encode_action_id(incrementer)
    sig = sign_action(_app.config._action_key, action_id, "", session_id=session_of(client))
    reponse = client.post(
        f"/_bretzel/action/{action_id}",
        headers={"X-Bz-Sig": sig, **entetes},
        data={"_args": ""},
    )
    # 204 quand il n'y a RIEN à renvoyer — le chemin que ``drain_refresh_queue``
    # prend déjà quand la file est vide. C'est le cas légitime d'un filtre
    # qui a tout écarté, pas une erreur.
    assert reponse.status_code in (200, 204), reponse.text[:200]
    return reponse.text


@pytest.fixture
def client():
    with TestClient(_app) as c:
        yield c


def test_both_zones_read_the_same_class(client) -> None:
    """Plancher. Sans DEUX zones sur la classe, il n'y a rien à filtrer
    et tout le fichier passerait sur un montage vide."""
    client.get("/")
    client.get("/ailleurs")
    zones = [z for z in (zone_accueil, zone_ailleurs) if Compteur in (z.reads or ())]
    assert len(zones) == 2, (
        f"{len(zones)} zone(s) lisent Compteur — le montage ne "
        f"reproduit pas la configuration qui gaspille."
    )


def test_only_the_zone_the_browser_has_is_rendered(client) -> None:
    """L'interdiction : la zone de l'AUTRE page n'est pas rendue."""
    client.get("/")
    zone_id = zone_accueil.id
    corps = _agir(client, {HEADER_ZONES: zone_id})
    assert "ACCUEIL=" in corps, (
        "la zone de la page courante n'a pas été rendue — le filtre est "
        "trop large et casse le rafraîchissement."
    )
    assert "AILLEURS=" not in corps, (
        "la zone de l'autre page a été rendue et envoyée : le navigateur "
        "va la jeter, et le serveur a payé son rendu pour rien."
    )


def test_without_the_header_nothing_is_rendered(client) -> None:
    """Le versant qui compte le plus.

    En-tête absent = aucune zone prouvée = aucune zone rendue. Un client
    ne reçoit que les zones dont il prouve qu'on les lui a dessinées.
    """
    client.get("/")
    client.get("/ailleurs")
    corps = _agir(client, {})
    assert "ACCUEIL=" not in corps and "AILLEURS=" not in corps, (
        "un client qui n'envoie pas l'en-tête reçoit des zones : il "
        "pourrait lire celles d'une page qu'il n'a jamais ouverte."
    )


def test_an_empty_header_renders_no_zone(client) -> None:
    """Une valeur vide ou blanche n'est pas « toutes les zones » : elle ne
    prouve rien, donc rien n'est rendu."""
    client.get("/")
    for valeur in ("", "   ", ",,"):
        corps = _agir(client, {HEADER_ZONES: valeur}, brut=True)
        assert "ACCUEIL=" not in corps and "AILLEURS=" not in corps, (
            f"en-tête {valeur!r} traité comme « toutes les zones »."
        )


def test_a_zone_without_a_valid_proof_is_not_rendered(client) -> None:
    """Un id sans preuve, ou avec la preuve d'un autre id, est écarté."""
    client.get("/")
    nue = _agir(client, {HEADER_ZONES: zone_accueil.id}, brut=True)
    assert "ACCUEIL=" not in nue, "une zone sans preuve a été rendue"
    fausse = proven(client, zone_ailleurs.id).split("~", 1)[1]
    volee = _agir(client, {HEADER_ZONES: f"{zone_accueil.id}~{fausse}"}, brut=True)
    assert "ACCUEIL=" not in volee, "la preuve d'une autre zone a été acceptée"


def test_the_header_the_runtime_builds_from_the_page_renders_its_zone(client) -> None:
    """Le chemin réel : l'en-tête est lu dans le HTML servi."""
    html = client.get("/").text
    corps = _agir(client, zones_header(html), brut=True)
    assert "ACCUEIL=" in corps and "AILLEURS=" not in corps


def test_an_unknown_zone_id_filters_everything_out(client) -> None:
    """Le pendant : un identifiant qui ne correspond à rien filtre bien.

    Sans ce versant, le filtre pourrait ne jamais mordre (rendre toujours
    tout) et les deux tests au-dessus passeraient quand même.
    """
    client.get("/")
    corps = _agir(client, {HEADER_ZONES: "refresh_nexistepas"})
    assert "ACCUEIL=" not in corps and "AILLEURS=" not in corps, (
        "le filtre ne mord pas : il rend des zones que le client dit ne "
        "pas avoir."
    )
    # Et le drain sait déjà ne rien renvoyer plutôt qu'un corps vide :
    # c'est le 204 que ``drain_refresh_queue`` produit quand la file est
    # vide, atteint ici par le filtre au lieu d'un état non lu.
    assert corps == ""


def test_the_zone_marker_is_in_the_page(client) -> None:
    """Le client ne peut déclarer que ce qu'il sait reconnaître.

    Le marqueur est ce qui lui permet d'énumérer les zones sans deviner
    le préfixe ``refresh_``. S'il disparaît du HTML, le runtime n'envoie
    plus rien, le filtre s'éteint en silence, et on revient au
    gaspillage sans qu'aucun test ne rougisse — sauf celui-ci.
    """
    html = client.get("/").text
    assert "data-bz-zone" in html, (
        "aucune zone ne porte data-bz-zone : le runtime ne peut plus les "
        "énumérer et le filtre est mort sans bruit."
    )
    assert zone_accueil.id in html


def test_the_browser_s_version_says_what_the_zone_read(client) -> None:
    """``id:fingerprint:reads`` — what THIS browser's version of the zone
    read decides, not what the server learned elsewhere."""
    from bretzel.render.decorators.refreshable import field_id

    client.get("/")
    rien = _agir(client, {HEADER_ZONES: f"{zone_accueil.id}::"})
    assert "ACCUEIL=" not in rien, (
        "une version de zone qui n'a rien lu a été redessinée"
    )
    lu = _agir(client, {HEADER_ZONES: f"{zone_accueil.id}::{field_id(Compteur, 'n')}"})
    assert "ACCUEIL=" in lu, (
        "la version du navigateur lit Compteur.n, qui vient de changer, "
        "et la zone n'a pas été redessinée"
    )
