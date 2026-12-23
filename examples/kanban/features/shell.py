"""kanban/shell — the banner, and the frozen frame carrying the board.

``ui.viewport``: the document never scrolls, the columns do, each its
own. It is mandatory for a board — a full column pushing the page down
would take the other three along and the banner with them.

**One row**, read left to right as a sentence: which board, which cards,
what I can do. The project and its sprint, then the filters, then the
history, who I am, and the one creative action. What one sets once —
the theme, the language, the API key — waits behind one button
(:func:`reglages`): beside the filters, it weighed as much as they do and
pushed the bar to three rows on a laptop. Below 1280 px the filters take
a second row.

**The filter controls live HERE, outside any ``@refreshable`` zone.** A
zone containing the search field would re-render it at every debounced
keystroke, and the cursor would go back to the start of the word. The
banner is therefore rendered once; only what depends on a mutable state
(the undo history, who I am) is a zone.

**No ``ui.sidebar``, like the mail client and for the same reason**: the
app has one screen. A kanban's navigation is its columns.
"""

from __future__ import annotations

from functools import partial

from bretzel import (
    Feature,
    Language,
    LiveConnection,
    auth,
    copy,
    layout,
    refreshable,
    t,
    ui,
)
from bretzel.render import current_context
from bretzel.theme import ColorScheme
from examples.kanban.features.donnees import (
    COULEURS,
    ETIQUETTES,
    INITIALES,
    MEMBRES,
    Tableau,
    colonnes,
)
from examples.kanban.features.logic import (
    GROUPE,
    ZONE_ARCHIVE,
    annuler,
    archiver,
    creer,
    devenir,
    filtrer,
    refaire,
)
from examples.kanban.features.state import Filtres, Moi, Nouvelle
from examples.shared.brand import SHARE_IMAGE
from examples.shared.sites import HOME


@refreshable
def identite() -> None:
    """"You are…" — the session identity, changeable in one click.

    Two windows of the same browser share the cookie, hence the same
    identity. To be somebody else you need a private window — or this
    menu, which is enough to see a journal signed by two hands.

    ⚠️ **It is a ZONE.** The shell is rendered ONCE: anything reading a
    mutable state there without being a zone is frozen for the life of
    the page, and the trigger would keep showing the previous person.

    It reads ``Moi``, a ``SessionState``: who I am concerns only my windows.
    """
    moi = Moi().membre
    with ui.dropdown(
        trigger=ui.icon_button(
            ui.avatar(variant="solid", initials=INITIALES[moi], size="sm",
                      color=COULEURS[moi]),
            variant="ghost", size="md",
            tooltip=t("Who you are on this board"),
        ),
        align="end",
    ):
        for cle, nom, initiales, couleur in MEMBRES:
            ui.dropdown_item(
                label=nom,
                icon_left=ui.avatar(variant="solid", initials=initiales, size="xs",
                                    color=couleur),
                checked=cle == moi,
                on_click=partial(devenir, cle),
            )


def connexion() -> None:
    """The real-time stream's state, bound — so with no zone to refresh.

    Making it a ``@refreshable`` zone would add HTML to every one of the
    responses it claims to describe.
    """
    live = LiveConnection()
    ui.icon("radio", color="success", size="sm", visible=live.connected,
            tooltip=t("Live — your other windows follow"))
    ui.icon("radio", color="muted", size="sm", visible=~live.connected,
            tooltip=t("Stream interrupted"))


def reglages() -> None:
    """What one sets once: the theme, the language, the board's API.

    **The theme is three ticked rows**: the choice lives in the browser,
    and ``checked=`` follows it there, with no request.

    **The languages are two ticked rows**: ``Language.set`` is the
    framework's door, it writes a year-long cookie and reloads the page in
    that language. What the app owns is its own sentences
    (:mod:`examples.kanban.core.i18n`); what Bretzel owns is the
    resolution and the transport.

    ⚠️ **What is STORED does not follow the switch**, and it is not a
    gap to fill. The seeded cards and the activity feed are data: they
    were written in the language of the moment, and rewriting them would
    mean throwing away whatever the visitor has typed since. A log
    records what was said, not what one would say today — and a fresh
    session (a private window) seeds its board in the language it opens
    in. Every real app meets the same boundary.
    """
    code = Language().code
    api = dialogue_api()
    with ui.dropdown(
        trigger=ui.icon_button("settings", tooltip=t("Settings")),
        align="end",
    ):
        for mode, libelle, icone in (("light", t("Light"), "sun"),
                                     ("dark", t("Dark"), "moon"),
                                     ("system", t("System"), "monitor")):
            ui.dropdown_item(label=libelle, icon_left=icone,
                             checked=ColorScheme().mode == mode,
                             on_click=ColorScheme.set(mode))
        ui.divider()
        for cle, libelle in (("en", "English"), ("fr", "Français")):
            ui.dropdown_item(
                label=libelle, icon_left="languages",
                checked=code.startswith(cle),
                on_click=partial(Language.set, cle),
            )
        ui.divider()
        ui.dropdown_item(label=t("This board's API"), icon_left="code",
                         on_click=api.open())


def dialogue_api() -> ui.dialog:
    """This board's API: a ready command, and the reference.

    Returns the dialog, closed: the settings menu opens it.

    The routes, and why the key reaches THIS board:
    :mod:`examples.kanban.features.api`.

    Two shells, because a ``curl`` written for bash does not survive
    Windows PowerShell: there ``curl`` is another command, and its quoting
    eats the JSON. The PowerShell one is a table of parameters handed to
    ``Invoke-RestMethod``: short lines, no continuation character, so it
    pastes as it reads. The tab shown first follows the visitor's system.
    """
    requete = current_context().request
    origine = str(requete.base_url).rstrip("/")
    cle = auth.session_key()
    commandes = {
        "bash": f"""curl -X POST {origine}/api/cartes \\
  -H "Authorization: Bearer {cle}" \\
  -H "Content-Type: application/json" \\
  -d '{{"titre": "Hello from curl"}}'""",
        "powershell": f"""$request = @{{
  Method      = "Post"
  Uri         = "{origine}/api/cartes"
  Headers     = @{{ Authorization = "Bearer {cle}" }}
  ContentType = "application/json"
  Body        = '{{"titre": "Hello from PowerShell"}}'
}}
Invoke-RestMethod @request""",
    }
    windows = "Windows" in requete.headers.get("user-agent", "")
    boite = ui.dialog(title=t("This board's API"),
                      width="lg")
    with boite, ui.vstack(gap="md"):
        ui.text(t("Run this command in a terminal: the card lands on THIS "
                   "board, and the windows you have open follow, live."), tag="p")
        with ui.tabs(value="powershell" if windows else "bash",
                     name="shell_api", size="sm"):
            ui.tab("bash", label="bash")
            ui.tab("powershell", label="PowerShell")
            for langage, commande in commandes.items():
                with ui.tab_panel(langage), ui.vstack(gap="sm",
                                                      classes="pt-3"):
                    ui.code(commande, lang=langage)
                    with ui.hstack(justify="end"):
                        ui.button(t("Copy the command"),
                                  icon_left="copy", variant="soft",
                                  on_click=copy(commande))
        ui.link(t("Every route, to try in the browser"),
                href="/docs", external=True)
        ui.text(t("The key opens your session: your board, nobody else's. "
                   "Keep it to yourself."),
                size="sm", color="muted", tag="p")
    return boite


def dialogue_nouvelle() -> None:
    """The creation dialog. Opened by the banner's button."""
    nouvelle = Nouvelle()
    boite = ui.dialog(title=t("New card"),
                      width="sm")
    with boite, ui.form(on_submit=[creer, boite.close()]), ui.vstack(gap="md"):
        with ui.form_field(label=t("Title"), required=True):
            ui.input(value=nouvelle.titre, maxlength=120,
                     placeholder=t("What there is to do"))
        with ui.form_field(label=t("Column")):
            ui.select(value=nouvelle.colonne,
                      options=[(cle, lib) for cle, lib, _ in colonnes()])
        with ui.hstack(justify="end", gap="sm"):
            ui.button(t("Cancel"), variant="ghost",
                      on_click=boite.close())
            ui.button(t("Create"), type="submit",
                      color="primary", icon_left="plus")
    # On a phone only the plus shows; the words stay for a screen reader.
    ui.button(ui.text(t("New card"), classes="max-sm:sr-only"),
              icon_left="plus", on_click=boite.open(), classes="max-sm:px-3")


def bande_archive() -> None:
    """The board's exit: a strip over the banner, shown while dragging.

    This is a terminal action, not a fifth column: the runtime reports a
    drop to this zone without inserting a card into it. The floating
    preview stays visible until release.

    **It covers the banner, whatever its height, and takes no room.**
    Nobody filters with a card in hand, so the place is free at that
    moment; a strip under the columns kept 60 px empty all the rest of the
    time, and one laid over their foot would archive the card one meant to
    put last.

    At rest it is transparent and lets clicks through; the drag engine
    marks every zone that would accept the card in flight with
    ``data-bz-drop-ok``, and that mark is what makes it appear.
    """
    with ui.dropzone(
        name=ZONE_ARCHIVE, accepts=[GROUPE], locked=True,
        terminal=True, on_move=archiver,
        color="error",
        classes="absolute inset-x-3 inset-y-2 z-10 flex items-center "
                "justify-center gap-2 opacity-0 pointer-events-none "
                "transition-opacity duration-150 "
                "data-[bz-drop-ok=true]:opacity-100 "
                "data-[bz-drop-ok=true]:pointer-events-auto",
    ):
        ui.icon("archive", size="sm", color="error")
        ui.text(t("Drop here to archive"), size="sm", color="error")


@refreshable
def commandes() -> None:
    """Undo and redo. Their tooltips say WHAT they would undo.

    A zone because they describe the board: the number of possible undos
    changes with every write.

    Archiving has no button here: it acts on ONE card, so it lives with
    the card — the strip that appears while one drags
    (:func:`bande_archive`), and the drawer's button.
    """
    tableau = Tableau()
    with ui.hstack(align="center", gap="none", classes="shrink-0"):
        ui.icon_button(
            "undo-2", variant="ghost", size="md", on_click=annuler,
            disabled=tableau.curseur == 0,
            tooltip=(
                t("Undo: ")
                + tableau.journal[tableau.curseur - 1]["texte"]
                if tableau.curseur
                else t("Nothing to undo")
            ),
        )
        ui.icon_button(
            "redo-2", variant="ghost", size="md", on_click=refaire,
            disabled=tableau.curseur >= len(tableau.journal),
            tooltip=(
                t("Redo: ")
                + tableau.journal[tableau.curseur]["texte"]
                if tableau.curseur < len(tableau.journal)
                else t("Nothing to redo")
            ),
        )


def filtres_du_bandeau() -> None:
    """Search, label, assignee — the three server-side filters, then undo.

    The assignee is a row of avatars and not a list: on a board one
    recognises a face before a name, and the current filter stays in
    sight instead of folded into a closed select.
    """
    filtres = Filtres()
    # ``debounce`` on the field: one request per typing pause, not one
    # per character. The filtering is SERVER side here — cf.
    # ``state.Filtres``, which says why the mail client's client-side
    # filter would be a bug on a board whose cards get dragged.
    ui.input(
        value=filtres.q, on_input=filtrer, debounce=350,
        placeholder=t("Search"),
        icon_left="search", size="md", clearable=True,
        # The field gives way first: the faces and the label keep their size.
        classes="flex-1 min-w-[9rem] max-w-[15rem]",
    )
    ui.select(
        value=filtres.etiquette, on_change=filtrer, size="md",
        classes="w-[10.5rem]", attrs={"aria-label": t("Labels")},
        options=[("toutes", t("All labels")),
                 *[(cle, lib) for cle, lib, _ in ETIQUETTES]],
    )
    # One block: on a phone the faces and the two arrows share a row, and the
    # faces scroll rather than push the arrows to a row of their own.
    with ui.hstack(gap="sm", classes="min-w-0 max-sm:w-full"):
        with ui.toggle_group(value=filtres.qui, on_change=filtrer, size="md",
                             color="primary"):
            ui.toggle_button(value="tous", label=t("All"),
                             tooltip=t("The whole team"))
            for cle, nom, initiales, couleur in MEMBRES:
                ui.toggle_button(
                    value=cle,
                    icon=ui.avatar(variant="solid", initials=initiales, size="xs", color=couleur),
                    tooltip=t("{nom}'s cards", nom=nom),
                )
        commandes()


#: The demo's head, in English like the default language: this is the
#: link people share, so it names the framework and says what to try.
TITLE = "Live Kanban demo — Bretzel, full-stack Python web framework"
DESCRIPTION = (
    "A shared Kanban board written in Python only with Bretzel: drag cards, "
    "undo, and watch a second browser window follow — no JavaScript to write."
)


@layout
def shell() -> None:
    ui.meta_tag(name="robots", content="index,follow,max-image-preview:large")
    ui.meta_tag(property="og:type", content="website")
    ui.meta_tag(property="og:site_name", content="Bretzel")
    ui.meta_tag(property="og:title", content=TITLE)
    ui.meta_tag(property="og:description", content=DESCRIPTION)
    ui.meta_tag(property="og:url", content="https://demo.bretzel-py.dev/")
    ui.meta_tag(property="og:image", content=SHARE_IMAGE)
    ui.meta_tag(name="twitter:card", content="summary_large_image")
    ui.meta_tag(name="twitter:image", content=SHARE_IMAGE)
    with ui.viewport(direction="col"):
        with ui.hstack(tag="header", justify="between", gap="md", wrap=True,
                       classes="relative shrink-0 px-5 py-3 border-b "
                               "border-text/10"):
            with ui.hstack(gap="sm", classes="shrink-0"):
                # The way back to the site this demo is shown from: a
                # visitor who landed here straight from a link gets home in
                # one click.
                ui.icon_button("arrow-left",
                               href=HOME,
                               tooltip=t("Bretzel website"))
                with ui.vstack(gap="none"):
                    ui.heading(t("Client portal rework"),
                               level=1, size="sm", weight="semibold")
                    with ui.hstack(gap="xs"):
                        ui.text("Sprint 24", size="xs", color="muted")
                        connexion()
            # Under 1280 px the filters are the second row, whole, rather
            # than split between two rows.
            with ui.hstack(gap="sm", wrap=True,
                           classes="min-w-0 max-xl:order-last "
                                   "max-xl:w-full xl:flex-1 "
                                   "xl:justify-center"):
                filtres_du_bandeau()
            with ui.hstack(gap="xs", classes="shrink-0"):
                reglages()
                identite()
                dialogue_nouvelle()
            bande_archive()

        ui.outlet(classes="flex-1 min-h-0 flex")


feature = Feature(
    name="shell", kind="shell",
    provides=[shell, identite, connexion, reglages,
              dialogue_api, dialogue_nouvelle, bande_archive, commandes,
              filtres_du_bandeau,
              DESCRIPTION, TITLE],
    uses=["donnees", "state", "logic"],
)
