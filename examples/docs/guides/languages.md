# Languages

Declare the languages your app speaks. Bretzel's own words follow on their
own; yours go through `t()`, with one table per language.

## Declaring them

```python
from bretzel import Bretzel

app = Bretzel(
    title="Equipment",
    lang="en",
    languages=("en", "fr"),
)
```

Each request gets a language: the one the person picked if they did,
otherwise the first one their browser asks for that you declared,
otherwise `lang`.

Bretzel's own sentences, like a table's row count or a file field's size
limit, come in English and French. Date and number fields show values the
way the language writes them: `16/10/2026` in French, `10/16/2026` in
American English. Your function receives the same `date` either way.

## Your sentences

Write each sentence in the app's main language and wrap it in `t()`. Give
the other languages in a table, keyed by the sentence itself:

```python
from bretzel import Bretzel, t, ui

app = Bretzel(
    lang="en",
    languages=("en", "fr"),
    translations={"fr": {
        "Save": "Enregistrer",
        "Hello {name}": "Bonjour {name}",
    }},
)

ui.button(t("Save"), color="primary")
ui.text(t("Hello {name}", name="Ana"))
```

The code reads like the screen, and a sentence nobody translated yet
still shows, in the main language. `t()` looks at the current request, so
call it while a page is drawn or an action runs, never in a constant at
the top of a module.

## Plurals

```python
from bretzel import t, ui

count = 3
ui.text(t("{n} task", n=count, plural="{n} tasks"))
```

In the table, give each form the language needs:

```python
translations = {"fr": {
    "{n} task": {"one": "{n} tâche", "other": "{n} tâches"},
}}
```

Each language has its own rule for which form to use, so this also works
for languages with three or four forms.

## What's missing

```
bretzel translations main:app
```

lists, for each language, the sentences that have no translation yet, with
where they're used, and the entries no code uses anymore.

## Letting people choose

The browser's language comes from the computer's settings, which isn't
always what the person wants to read. Give them buttons:

```python
from functools import partial

from bretzel import Language, ui

ui.button("English", on_click=partial(Language.set, "en"))
ui.button("Français", on_click=partial(Language.set, "fr"))
```

`Language.set` runs on the server and reloads the page in the new
language. Write it with `partial`: `Language.set("fr")` would run while
the page is drawn, not when the button is clicked.

Right-to-left languages aren't supported yet.
