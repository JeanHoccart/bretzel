# Changelog

All notable changes to Bretzel are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[SemVer](https://semver.org/spec/v2.0.0.html). Bretzel is in alpha: APIs may
change between alpha releases.

## [Unreleased]

## [0.1.0a12] - 2026-12-23

### Added

- An app can write its own component: `from bretzel import Component,
  reactive_prop`, and `bretzel describe Component` shows a whole one.
  `Theme(components={…})` restyles it like the others, and a theme key already
  taken by a component of Bretzel is refused, with a free one suggested.

### Changed

- `bretzel check` reports a handler that is called instead of handed over
  (`on_click=delete_all()`), and a Tailwind class assembled with `+` or
  `.format()`. It leaves alone the `ui` of another library
  (`from nicegui import ui`).
- `bretzel check` (`fill-color-as-text`): a text written in a fill colour
  (`text-warning`, `text-(--bz-solid)`, `color: var(--color-error)`) is
  reported. It does not read; the colour's readable step is `color=` on a
  `ui.text`, or `bz-c-warning text-(--bz-text)`.
- `bretzel check` is about twice as fast on a large app, with the same findings.
- `Visitor` turns the pages of a `ui.datatable`, adds an option in a list that
  takes several, keeps to `maxlength`, `min` and `max`, refuses a button a
  `ClientState` keeps disabled, and works with `secure_cookies=True`.
- An error your app raises while a `bretzel` command loads it is shown with
  its file and line.
- The `bretzel-tools` hook tells a finding once, and leaves to another session
  the files that session wrote.

### Fixed

- `ui.filter_each(empty=…)` inside a `ui.grid`: the empty state spans every
  column. It sat in the first cell, off to the left.
- On a phone, the foot of a `ui.sidebar`, of a full-height `ui.drawer` and of a
  tall `ui.dialog` no longer goes under the browser's address bar.
- A closed `ui.sidebar(collapsible="overlay")` no longer leaves its shadow along
  the left edge of the page.
- The subtitle and the time of a `ui.scheduler` event read on its card: they were
  dimmed to a contrast of 2.7.
- The tooltip of a button placed by `classes="fixed …"` or `absolute` shows
  beside the button; it showed where the button would have been without them,
  often at the other end of the page. Same for a `ui.popover` or a
  `ui.dropdown` whose trigger has a tooltip and is `fixed`.
- The title, the icon and the action of a `ui.notification` read on it: they
  take the toast's colour at its readable step. The action was written in the
  app's `primary` (a contrast of 2.8 on a dark toast), a warning's title in the
  raw yellow (1.8 on a light one).
- Words written in a colour read on their ground, in both modes: `ui.banner`,
  a coloured `ui.dropdown_item` or `ui.sidebar_footer_item`, the error and the
  asterisk of `ui.form_field`, "Not sent" under a `ui.message`, a refused tag
  of `ui.tags_input`, a failed `ui.step`, a refused file of `ui.attachments`,
  "Clear" in a list, the dictation of `ui.message_input`, the links of
  `ui.editor`. They were in the fill colour, 1.8 to 3.8 of contrast; they take
  the colour's readable step, 4.5 at least.
- **What is picked is what your state holds.** `ui.select`, `ui.combobox`,
  `ui.radio`, `ui.toggle_group`, `ui.accordion`, `ui.tree` and `ui.tabs` send
  a value the field reads back: an `Enum`, an `IntEnum`, `0`, `False` and
  `None` survive the click. They were refused, or saved as something else.
- A control bound to a server state sends its value even when another event
  has a handler (`ui.combobox(value=state.owner, on_search=…)`).
- A control born `disabled=` by a `ClientState` works once the browser lifts
  it: a menu entry has its action, a switch can say « no », and the form it is
  in takes its field.
- A request cut before its end no longer runs its handler on the piece that
  arrived.
- `Move.item_key` is the key you gave (`ui.each(key=…)`, `ui.drag_each`), not
  a piece of the page's ids.
- `ui.table`: two columns holding the same component no longer share their
  ids in production, and a row served from memory brings its calendar and its
  client fields. A Pydantic row with `exclude=True` or private attributes, and
  a `render=` with a keyword-only default, no longer show an old value.
- A date field reads back what it shows in every language: « 05. 08. 2027 »
  was read as 8 May, Thai, Persian and Arabic dates were lost, and « 3/11 »
  went to 2001. A date typed without its year is this year's.
- `ui.attachments`: a file added while the form is on its way stays in the
  list; a refused file no longer throws away the one already picked.
- `ui.html` and `ui.markdown` answer whatever the text: `<![foo]>`, thousands
  of `<a ` and nested `srcdoc` took the page down.
- `ui.slider(range=True)`: two handles brought to the same end of the track
  can be parted again with the mouse. `max=0` is `0`, no longer `100`.
- A malformed cookie set by another app on the same host no longer resets
  the session. `auth.logout()` closes the old session before the answer
  leaves, even if a background task fails afterwards.
- `on_click=partial(f, "x")`, in a form with a field named like the filled
  parameter, no longer answers 500.
- `redirect()`, `push_url()` and boosted links accept any Unicode path.
- An OAuth provider that is down sends the visitor back to the sign-in page
  instead of a 500. The headers of an `HTTPException` (`WWW-Authenticate`,
  `Retry-After`) reach the browser with the error page.
- A `@computed` follows a list or a dict changed in place, and a validator
  that reads one sees the value being written. Read from a `ClientState` in a
  handler, it no longer freezes the page.
- `client.field.set(state.flag)` writes `true` / `false`, not Python's `True`.
- Addressable fields (`URL = {…}`) read and write booleans, enums, dates and
  `None`; a value the field refuses is ignored.
- After a refused input, every zone showing that field keeps following it.
- What a handler wrote before `MyState.lock()` is kept and saved; a `lock()`
  taken inside its own block says so when it times out. Two concurrent
  `await MyState.load()` give the same instance.
- An additive `float` field no longer fails on Redis when a whole number is
  added; the memory store refuses what JSON cannot hold in the words of
  SQLite and Redis.
- CSV exports also neutralise a formula placed after a `;`, and a large one no
  longer blocks the other requests.
- `trusted_hosts` is read the same way for `Host` and `Origin`:
  `*.example.com` covers `example.com` too, and IPv6 hosts work.
- Items `-1` and `-2` of a loop get distinct ids. Two `@error_page` on one
  function are refused; the first was lost silently.
- `ui.calendar` and the date pickers are walked with the keyboard: one tab
  stop, the arrows, Home / End, PageUp / PageDown (Shift for a year), and the
  focus stays on the day after Enter. `on_focus` / `on_blur` fire when the
  calendar is entered or left, no longer at each day. `ui.month_picker` opens
  on the year of its value.
- A menu, a popover or a picker closed from the keyboard gives the focus back
  to the button that opened it. Escape, while a word is being composed with an
  input method, no longer closes the dialog around the field.
- A page works when the browser refuses its storage or has none left:
  `persist=` fields live in memory.
- A toast's action that fails once the toast is gone says so.
- After a sign-in or a sign-out, tabs keep following each other's changes
  while an older tab stays open.
- `AnyWidget`: a trait set while a save is on its way is not overwritten by
  its answer.
- A drag cancelled after a live refresh removed the next card no longer blocks
  the drags that follow.
- Back from an `#anchor` link keeps what was typed in the page.
- `ui.number_input` reads the thousands marks of the page's language:
  `1.234,5` in German is 1234.5.
- `ui.combobox`: « Select all » under a query keeps the picks the query hides,
  and stays offered while one it shows is not picked. `ui.tags_input`: a tag
  named `constructor` shows its own name.
- A client effect that keeps waking itself is stopped and reported, instead of
  freezing the page.
- A control born disabled by a client value works fully once unlocked: link
  buttons, menu entries, several-choice selects, combobox, slider, file
  upload, time picker, an input's clear button. A `ui.radio(disabled=True)`
  stays locked inside a group bound to a client value.
- `ui.form_field` finds the error of a control placed inside a row.
- `.set()` on a select, a combobox or a radio group, and `state.field == …`,
  take an `Enum` member, as `value=` does; an option written
  `{"value": Status.DONE}` shows its value.
- A `ClientState` field may hold a `date`, a `Decimal` or an `Enum`: the page
  answered 500.
- `ui.number_input` reads a number written with the digits and marks of
  Persian or Arabic.
- `ui.time_picker` reads `min="9:00"` as 09:00, date pickers read a `datetime`
  as its day, `ui.textarea` shows a number and keeps a leading blank line,
  a read-only `ui.input` has no clear button, and `ui.color_picker` writes
  only a hex colour into `style`.
- `aria_label=` on `ui.dialog` and `ui.drawer` names the dialog itself;
  `ui.progress` announces the figures it draws; `ui.datatable` says which
  column is sorted.
- `ui.markdown` keeps the start number of an ordered list.
- `ui.diagram` keeps both directions of a round trip and every parallel edge.
- Charts tell small values apart (0.001, 0.002), draw dates before 1970,
  accept `Decimal` and refuse a `nan` bound; `ui.histogram` puts a value on a
  border in the right range.
- `ui.scheduler(on_item_click=)` fires on all-day events.
- `ui.tabs` whose names hold no Latin letter, or differ by a sign (`C+`,
  `C#`), have distinct ids.
- A menu entry whose address has a query (`/a?tab=1`) lights up there;
  `/go?next=https://…` is an internal link.
- `ui.dropzone(accepts="task")` is one group; `ui.carousel` gives each child
  of a `ui.fragment` its slide.
- `ui.grid(cols=3.0)`, `ui.interval(seconds=0)` and a handler list holding
  something that cannot run are refused with a message that says why.
- `Theme` refuses unusable colour names, a `palette_dark` colour without its
  light value and misshapen overrides; an `@import` in `css=` applies.
- Solid buttons keep a 4.5:1 contrast on hover: a few colours now hover the
  other way. An app class such as `transition-discrete` no longer erases
  unrelated theme classes.
- The production CSS is compiled again when a class changes in a template or
  a text file (`.jinja`, `.svg`, `.txt`, `.ts`…).
- `bretzel probe` speaks English throughout, no message points to a file that
  is not published, and the README of `bretzel new` activates the environment
  it creates.
- Windows: `css="build"` keeps the accents of your theme and of your paths.

- Tab no longer walks into a closed `ui.accordion` item: its buttons and
  fields took the focus without being seen. The browser's find-in-page
  (Ctrl+F) still reads a closed item, and now opens the one it finds. Same
  for a `ui.resizable` panel put away (its content also leaves
  find-in-page), and a dialog that ends with a closed item keeps Tab inside.
  An `autofocus=` or a `keyshortcuts=` on something folded no longer acts: the
  next marked field takes its turn.
- A component given as the `label=` of a `ui.accordion_item` wraps instead of
  being cut at the edge of the header. A text label still ends with « … ».
- A button's label stays on one line: in a narrow table column,
  `ui.button("Give back", size="sm")` broke into « Give / back » and the
  second line spilled out of the button. Same for a `ui.toggle_group` item,
  the separator of `ui.date_range_picker` and the avatar of the sidebar
  footer.
- In development, an action that redraws for nothing a zone reading two topics
  no longer answers 500: the warning that names them could not sort them.
- The warning about logouts kept in memory (no `state_url`) is said at the
  first signed-in request, once, and no longer at the startup of every app
  in production: an app that signs nobody in has no logout to keep.
- Under `base_path`, the default font (Inter) is asked for under the prefix:
  an app alone behind a path got a 404 and showed the system font. Same for a
  `url("/static/…")` in `Theme(css=…)`: write it from the app's own root, as
  an `href`. One that already spells the prefix out must drop it. « Back to
  home », on the default error page, stays in the app too.
- Under `base_path`, an address the app writes in a `style=`, a `srcset`, a
  `ui.markdown`, a `ui.html` or an `srcdoc` gets the prefix, as an `href=`
  does. One that already spells it out must drop it.
- Under `base_path`, a sign-in door (`OIDC`, `OAuth2`) gives its provider a
  callback inside the app, and `/docs` reads the app's schema and calls the
  app's routes.
- Under `base_path`, an address the browser writes stays in the app too: a
  link or a button whose `href=` or `disabled=` follows a `ClientState`, a
  bound avatar, a bound `style=`, `share("/…")`, a link in `ui.editor` (its
  Markdown keeps the app's own address). So do
  `ui.attachments(upload_url=…)`, whose files went to the root of the site,
  and a `ui.meta_tag` refresh.

## [0.1.0a11] - 2026-12-16

### Added

- `bretzel check` notes (`personal-view-in-app-state`) an `AppState` field
  that reads like what one person looks at (`current`, `selected`, `open`…):
  shared, it changes on everybody's screen. A note, it fails nothing.
- `ui.scheduler(resources=[(id, label), …])` in the `day` view: one column
  per person, room or van. An item names its column (`resource=`), and
  dragging it to another one arrives as `Reschedule.resource`.
- `@page(paper="A4")`: a page made to be printed, without the browser's own
  margins and with its backgrounds kept (`A3`, `A4`, `A5`, `letter`, `legal`).
- `bretzel check` (`sideways-import`): inside `features/`, a module imports
  from its own folder, above or below, never from a cousin folder; the
  message says where to move the shared piece.

- `ui.message_input(echo=True)`: the message shows in the page's
  `ui.message_list` as it is sent, before the server answers; a failed
  send takes it back.
- `ui.message_input(voice=True)` says where the dictation stands: the
  button lights up, the bar reads « Listening… 0:07 », a refused
  microphone is said. « Stop » reads as pressed at once.
- `ui.message(writing="Reading the report…")`: what is being done, beside
  the spinner.
- In a `ui.message_list`, the text of a `writing` message is uncovered
  letter by letter between two refreshes, and the list glides to its new
  bottom. Nothing under "reduce motion".

- The showcase has a `/testing` page: a small app, its `Visitor` test, and
  a button that runs that test on the server, gesture by gesture — then a
  test with a wrong name, to show what Visitor answers.
- A phone's first visit loads once: with no `bz_screen` cookie yet,
  `Sec-CH-UA-Mobile: ?1` (sent unasked by Chrome, Edge, Samsung Internet)
  makes `Screen` draw the phone layout and sets the cookie, so the boot
  script no longer reloads to correct a desktop paint. Safari and Firefox
  send no hint and keep the one corrective reload.

- `ui.column(hide_below=896)`: a table column that hides itself when the
  table has less room than that width — a list beside an open panel, a
  phone. Decided in the browser by a container query: no state is read
  for it, and no request redraws the table. The widths are those of
  `base/container.HIDDEN_BELOW` (240 … 1536 px); another is refused.
- In `debug`, an action that re-renders a zone for nothing — a field it
  read moved, what it shows did not — raises a `RuntimeWarning` naming
  the zone, the field and the line of the app that read it.
- `bretzel.testing.Visitor`: test an app without a browser. `open`,
  `click`, `fill`, `check`, `select`, `should_see`, `should_not_see`
  find elements by visible text, label or `aria-label` (`within=` to
  narrow) and replay what `bridge.js` sends and applies, in-process on
  Starlette's `TestClient`. Toasts are readable; two visitors share
  `AppState` and the second one gets the first one's redraws. A refusal
  lists what the page offers, the `within=` that disambiguates, or says
  the gesture only runs browser code (`NoMatchError`,
  `AmbiguousMatchError`, `ClientOnlyGestureError`). Needs `httpx`:
  `pip install 'bretzel[testing]'`, a new extra.
- App JavaScript libraries without npm: `py -m bretzel vendor add leaflet`
  downloads a library once from the npm registry, checks its SHA-256 and
  writes it under the app's `vendor/` with a manifest
  (`bretzel-vendor.toml`); `list`, `remove`, `verify`. A known library
  (`leaflet` 1.9.4, `katex` 0.19.1) carries its pinned fingerprint; any
  other needs `--sha256`. A library that imports another is refused.
- An AnyWidget module imports a vendored library by name
  (`import * as L from "leaflet"`): every page carries one import map,
  hashed into `script-src`; the library's stylesheet is linked before the
  widget's; `/_bretzel/lib/` serves only the files the manifest lists.
- `bretzel check` (`anywidget-module`) names the `vendor add` command for a
  missing library and refuses a `vendor/` that differs from its manifest;
  the app refuses to start on such a folder.
- Playground: `/leaflet` (a map whose clicked marker reaches Python) and
  `/katex` (a formula bound to a `ClientState` field).
- `AnyWidget`: Bretzel hosts anywidget front-end modules (AFM). Traits are
  class annotations and take a value, a server state field (written back by
  `save_changes()`, signed at render) or a `ClientState` field;
  `on_message=` receives `model.send(...)`; `.send(...)` is a client action
  that fires `msg:custom`. Modules, stylesheets and their relative imports
  are served under `/_bretzel/module/`, CSP-compatible.
- `bretzel describe module:Class` describes an app's widget; new lint rule
  `anywidget-module`.
- Playground: `/anywidget`, a counter widget whose traits are bound to
  server and client state.
- `ui.text` with no text takes inline children in a `with` block: its
  modifiers apply to the whole line, and a block child is refused. A
  composed line works as a button or link label and as a table cell.
- `ui.mark(text)`: the HTML `<mark>`, highlighted with the theme's warning
  wash, keeping the line's ink; bindable like `ui.text`.
- `on_visible=` on every component: an event (server function, client
  expression or list) when the element comes on screen, again each time it
  comes back, without looping. `ui.button("Load more", on_click=load_more,
  on_visible=load_more)` replaces a hand-written `hx-trigger="intersect"`.
- `keyshortcuts=` in the `aria-keyshortcuts` format (`"Control+K Meta+K"`,
  `"Escape"`): the key focuses a field or clicks the element; nothing while
  typing elsewhere, on a hidden or disabled element, or when an open dialog
  or list takes Escape. A wrong format is refused at construction.
- `ui.sidebar_trigger(label=…)`: an accessible name per button; the default
  stays `texts["sidebar.toggle"]`.
- Two `bretzel check` rules: `unnamed-control` refuses a control with no
  accessible name (no `label=`, `placeholder=`, `aria-label`, nor a
  `ui.form_field` around it); `unknown-color` refuses a colour the theme
  does not have.
- `bretzel probe --login USER --port N`; `p.login()` and
  `p.state(…, of=window)` read the session or user state of a window.
- `bretzel describe` of a state says how long it is kept (`Kept`) and which
  tabs receive its changes (`Changes`).

- `ui.mark` highlights with a generated step, `bg-<color>-mark`, dosed per
  mode by the ink (text 7:1, muted text 4.5:1): it reads on dark pages.
- Dev mode warns when a shell wraps its `ui.outlet()` inside a `ui.pane`
  while a page asks for the remaining height with `flex-1`, and says what
  to write.
- `bretzel check` refuses a hand-written `hx-trigger` of `intersect` /
  `revealed` (use `on_visible=`) or a key listened `from:` elsewhere (use
  `keyshortcuts=`).
- `on_visible=` fires when a closed dialog or drawer opens, and on each
  reopening.

- Python string and list methods on a `ClientState` field, evaluated in
  the browser with Python's semantics: `strip`, `lower`, `upper`,
  `startswith`, `endswith`, `replace`, indexing (`x[-1]`, `x["key"]`),
  slicing (`x[a:b]`), `lookup(table, default)`, and `format(spec)`
  (`[+][,][.N](f|d|%)`, separators in the page's language; other specs are
  refused at construction).
- List writes on a client field: `append(x)`, `remove(x)` (first
  occurrence, no error when absent), `toggle(x)`; `set()` accepts an
  expression.
- An offline indicator on every page: a small sign at the foot of the
  screen while the browser is offline, or while a live stream that was open
  stays down for more than 5 s; it goes when the link comes back. It shows
  `LiveConnection().offline`, a new field; `Bretzel(offline_indicator=False)`
  turns it off, for an app that binds its own sign to that field.

### Changed

- **A page under a top bar is now as high as the room left, when its root is
  `flex-1`.** In a `ui.viewport` + `ui.pane` shell it used to grow with its
  content and scroll the pane. A tall table with `overflow-x-auto` in such a
  page now scrolls inside itself; give it `shrink-0` to let the pane scroll
  as before.
- **Lighter defaults.** Fields sit on the surface with a visible line instead
  of a grey fill; the solid button and the current page of a pager lose their
  shadow; a segmented choice is a pill edged in the colour; the active entry
  of a sidebar is tinted, no longer solid; anchored panels, chart grids,
  alerts, banners and skeletons weigh less. An app that styles these parts in
  its theme keeps its look.
- The dark theme starts from a dark grey, no longer from near black.
- `ui.avatar` is `variant="soft"`, `color="muted"` by default (was `solid` /
  `primary`), and `ui.diagram` is `color="muted"` (was `primary`).
- One live stream (SSE) per browser, no longer one per tab: a sixth tab on
  HTTP/1.1 used to block the whole app.
- The render caches keep one copy of what they held many times: 78 -> 61 MB
  of traced memory on the comparison's Helpdesk with 20 users.

- A table cell is now kept once for every session when all it read is the
  same for everyone: the row, the language, the column, fields of an
  `AppState`. A cell that read a session's, a user's or a page's state, or
  asked who or where it renders for (`auth.user_id()`, `Screen()`, a form
  token), stays kept for its own session. A session's first list no
  longer rebuilds every cell: 149-159 ms -> 66-68 on the comparison's
  Helpdesk (50 rows, in process), and the memo no longer keeps one copy per
  user of the same rows.
- The framework's own copied scripts are "third-party":
  `bretzel/render/third_party.py`, cache `.bretzel/third-party/`, route
  `/_bretzel/third-party`. `bretzel vendor --force` is removed; use
  `python -m bretzel.render.third_party --force`.
- `interpolated-handler-script` is now `handler-script`: it reports any
  string an app writes into an `on_*`, any `ClientAction(...)` an app
  builds, and a `<script>` given to `ui.html`.
- Imperative methods and client field actions return `ClientAction`;
  several actions are given as a list.
- The `server-choice-without-action` rule is removed: a value bound to a
  server state now sends itself (below), no empty handler needed.
- `href=` / `target=` / `download=` / `rel=` on a component that does not
  render an `<a>` raise a `ComponentUsageError` at construction, no longer
  at render.

- Every control bound to a server state with no `on_change=` writes its
  value into the state on `change` — text fields when left or on Enter,
  `slider`, `number_input`, date pickers, `pagination`, `checkbox` /
  `switch` (`checked`) and the choices. Inside a form nothing is sent
  before the submit, even in a zone redrawn under the form. Not sent:
  `editor` (its change fires per keystroke), `diagram`, `message_input`.
- Components that draw their own element (`input`, `heading`, `checkbox`,
  `radio`, `switch`, `sidebar_trigger`, the bar tools, and the children
  their parent draws: `tab`, `tab_panel`, `step`, `step_panel`,
  `accordion_item`, `tree_node`, `scheduler_item`, `toggle_button`,
  `breadcrumb_item`) refuse `tag=` at construction; `bretzel describe`
  lists it under "Refused".
- `href=` turns a component into an `<a>` through one framework rule; an
  explicit `tag=` that cannot carry a link is refused instead of silently
  dropping the link.
- A tooltip on an inline element is anchored by a `<span>`, so a sentence
  with tooltips stays valid HTML.
- Escape goes to whatever takes it: open overlays, a select's list, a
  drag, a scheduler gesture and a chart's keyboard walk call
  `preventDefault()`, and `keyshortcuts="Escape"` no longer fires on the
  same press. A list open inside a dialog now closes alone.

- `%`, `round`, `length()` and `contains()` on client fields follow
  Python: `-7 % 3` is 2, `round(2.5)` is 2, a length counts characters,
  `contains` compares by value.

### Removed

- Raw JavaScript strings in `on_*` handlers (refused at construction) and
  `<script>` in `ui.html`: an app's own JavaScript lives in an AnyWidget
  module.
- `push()` on a client field: write `append()`.
- `to_fixed()`: write `format(".2f")`.
- `ClientExpression` from the public exports: compose from a `ClientState`
  field; `bretzel check` refuses the import in an app.

### Security

- An app no longer writes script through `attrs=` or `**kwargs`: an attribute
  the page runs (`on…`, a `bz-*` directive, `hx-on*`, `hx-vars`, a `js:`
  `hx-vals`/`hx-headers`, an `hx-trigger` filter) given as a string is
  refused at construction, with what to write instead; `tag="script"` too.
- `ui.html` and `ui.markdown` clean their markup on a whitelist (standard
  library parser, no dependency): inline handlers, `javascript:` and
  document `data:` URLs, `<script>`, `<object>`, `<embed>`, external SVG
  `<use>` are dropped, a `srcdoc` is cleaned as a document. A `<script>`
  in `ui.html` is now removed rather than refused; `bretzel check`
  (`handler-script`) reports markup written in the code that the cleaning
  would cut.
- A `data:` URL holding a document (`data:text/html,…`) is treated as a
  script URL, on the server and in the runtime.

### Fixed

- A double click never acts on the next item: when the first click redraws the
  zone under the pointer, the second one sends nothing.
- `redirect()` from an action no longer loses what the action did: the
  notification, the client state it wrote and the zones it redrew reach a page
  that stays (a file download, a dialog that closes).
- An error page drawn after `abort()` starts from a blank page: the half-drawn
  shell no longer comes twice.
- `ui.code` and the code blocks of `ui.markdown` take the theme's surface and
  line height, no longer Pygments' grey box.
- A truncated text with a tooltip stays truncated.

- **The default primary stays visible on every dark plane.** When the dark
  planes rose a step, the brown fell to 2.96:1 on the field grey: a chosen
  `ui.toggle_group` pill, edged in it, no longer stood out from its rail
  (WCAG 1.4.11 asks 3:1). It is lifted by a hair, `#9e5e34` → `#a05f35`.

- A zone refreshed over the live stream is patched again in a page with a
  layout. Its request inherited the target of boosted links, so the runtime
  announced the shell's zones in place of the zone asked for: the server
  shipped it whole every time, and the whole outlet was wired again. One
  status change in the comparison's Helpdesk (four zones refreshed) cost
  320 KB of HTML and 83 ms of JavaScript; 6 KB and 19 ms now.
- Inserting an element no longer makes the browser restyle everything
  around it. The editor spaced its blocks with `[&>*+*]`, and a sibling
  combinator between two `*` gives Chromium nothing to key on: it
  recalculated the whole parent of every element inserted anywhere, in
  every app (the rule is in every sheet, editor on the page or not).
  Measured on the comparison's Helpdesk, a panel opening beside a
  50-row table: 23 ms of style recalculation per open, 9 ms now. The
  editor looks the same (`:where(:not(:first-child))`).

- An app that starts again — a test client opened after the last one
  closed, each `Visitor` test — no longer adds a second copy of its routes:
  a start takes out the routes of the previous one. The table grew by one
  full copy per start for as long as the process lived.
- `form.errors.get("x")` and `form.errors["x"]` are a read of the field
  `x`, no longer of the whole state; reading them all (`if form.errors`,
  a loop) still follows every field. `ui.form_field` read its message
  that way, so a list holding a field bound to a view state was redrawn
  by each change of that state. Measured on the bench Helpdesk: opening a ticket
  42 → 21 ms server side, closing it 38 → 6 ms.
- An action that cannot reach the server is no longer silent: a refused
  connection, a network cut or a timeout shows an error toast like a
  4xx/5xx does ("Server unreachable: nothing was saved."), and what was
  typed stays on screen. The failure texts, "Request failed (500)"
  included, come from the framework's text table (`request.failed`,
  `request.unreachable`, `request.timeout`) and follow `lang=` and
  `translations=`.
- A choice whose request fails goes back: a toggle group, a checkbox, a
  select bound to a server state returns to the last value the server
  took, instead of showing a filter the toast says was not applied.
  Text typed in a field still stays on screen.
- The error toast draws its icon with the server cut off: every full page
  carries the glyph data of that toast and of its close button (about
  1 kB), where it used to ask the network for them, just when there was
  none, and showed an empty box.
- A request the server refuses (a stale signature, a page idle too long)
  is said in the page's language ("The server refused the request: please
  reload the page.", text `request.refused`); the server's own words, for
  the developer, go to the console.
- Client expressions follow Python's truth and equality on lists and
  dicts: an empty list is false for `~`, `&`, `|`, `.then_else` and
  `visible=`, and `==` / `!=` compare two lists or dicts by value.
- A page under the top bar of a `ui.viewport` + `ui.pane` shell fills the
  remaining room with `flex-1 min-h-0` on its root, with no height copied
  from the shell.
- An `input` bound to a `Decimal` or `UUID` field no longer fails to
  render once it carries an action.
- A draft being typed in a server-bound field survives another tab's
  redraw of its zone unless the server's value for that field changed.
- A `form_field` nested in another one is no longer labelled by the outer
  field.
- A child drawn by its parent (tab, step, tree node) keeps the carriers of
  its extra server handlers.
- CRM example: the management account no longer crashes `/accounts`.
- A page no longer pays htmx's history snapshot on every request that
  pushes or replaces the URL: htmx cloned and serialized the whole
  `<body>` even with its history cache at 0 (~40 ms of main thread on a
  page of a few thousand elements).
- Past a posted form's body, the request's `receive` asks the server
  whether the client left instead of answering that it did: a streamed
  response to a form post was cut at its first byte.

## [0.1.0a10] - 2026-12-03

### Added

- Inter is the default `sans`. The font ships with the package (SIL OFL 1.1)
  and is served at `/_bretzel/fonts/`, split into a latin and an extended
  latin file by `unicode-range`; a theme that names its own `sans` keeps it
  and downloads nothing more.
- `classes="light"` keeps a subtree light in a dark page — the preview of a
  CV, an invoice, a mail as printed. Every colour, dose and the `dark:`
  variant switch back to the light theme inside it.
- `bretzel check --deep` lists the pages that open with nothing lit in
  their navigation: a page under a layout with a `ui.sidebar` / `ui.navbar`
  whose path no entry covers (`/offre/12` with entries `/fil`,
  `/candidatures`; `/` lights only `/`). The fix it gives is the address —
  one URL per section. It starts the app in memory to render one page per
  layout; a layout none of whose pages renders without parameters or a
  sign-in is named as not checked.
- `ui.spacer()` takes the room its siblings leave in a stack, so what
  follows goes to the end of the line (or the bottom of a column) — the
  word every layout library has.
- Three `bretzel check` rules for faults that only showed on the first
  click or render: `unfilled-handler-parameter` (`def set_tab(value: str)`
  on `ui.tabs(value=view.tab)` — a parameter is filled by NAME, and the tabs
  send `tab`), `server-choice-without-action` (a choice bound to a server
  state with no `on_change=`, while a zone reads the field: the screen shows
  the new choice, the zone the old one) and `link-attribute-off-a-link`
  (`ui.badge(href=…)`, a `<span>` the render refuses). `bretzel describe`
  of a choice says, on an « On server » line, that a server state learns
  the value with the next action.
- `ui.notification(..., on_action=partial(restore, item_id))` puts one
  button in the toast — « Archived · Undo ». It takes what any `on_click`
  takes — a server handler, signed the same way, a client expression, or a
  list of both — then the toast goes. `action_label=` is its word (« Undo »
  by default, in the page's language). A toast with an action stays 8 s by
  default instead of 4.
- `ui.tags_input` folds out of focus: tags that would take more than one
  line show as one line of names — « Sophie Martin, Laura Petit and 5
  more » — and come back when the field takes the focus. A field with an
  invalid tag stays open.
- `bretzel check` reads the framework methods of a state: `Todos.lock("todos")`
  or `Todos().load("x")` are reported before they run — both take their key
  by name. A method the app's class defines itself is not judged.
- `bretzel describe ui.form` says what the `on_submit` handler receives: a
  state typed in its signature, a field by its name, `partial` arguments.
- A `bretzel check` finding the code is FOR (a demo of the very thing the
  rule refuses) is marked at its line, with its reason:
  `# bretzel: allow <rule> — <why>`.
- A recipe also answers at the address its title gives
  (`/recipes/add-screens-to-a-fastapi-app.md`), and an unknown recipe address
  lists the real ones instead of a bare 404.

### Changed

- `ui.message_input` reads as a chat box: one line high to start, body-size
  text, and a solid « Stop » button where the solid « Send » was — the
  pale one read as switched off.
- **Breaking:** `grow=` is retired from `ui.flex` / `hstack` / `vstack` /
  `pane` / `viewport`. It sized the CHILDREN, while everyone reads « grow »
  as « this box grows »: `vstack(grow=True)` left the column at its
  content's width. It raises with the three forms that replace it: a box
  that takes the free room is `classes="flex-1"` (on the child), fields
  that share a line and wrap are `ui.grid(min_col="16rem")`, pushing to
  the end is `ui.spacer()`.
- `ui.button` and `ui.icon_button` take `href=` and `on_click=` together:
  a link that acts, as a table row with `row_href=`. A plain click runs the
  action and the page stays; Ctrl/⌘/Shift+click or a middle click open the
  address in a new tab and run nothing — neither the action nor a client
  expression. The pair used to be refused.
- The zones an action redraws render side by side when they are known
  apart (none inside another, as earlier responses showed): a zone
  waiting on its database no longer holds the others back. The response
  is the one the zones gave rendered in turn — each renders in its own
  context, handed over in document order. Measured on a helpdesk with a
  database 1 ms away: the four zones of a status change take 137 ms
  instead of 184.
- Less memory per open page: a live stream no longer holds a gzip
  compressor (Starlette built one, ~400 KB, for every request before
  knowing the stream would go uncompressed), and the table row memo keeps
  at most 1 024 rows for the whole app instead of 4 096.
- The backdrop of a dialog, a drawer and the mobile sidebar dims the page
  without blurring it: a blur is redrawn on every frame of the fade, and
  without a GPU (a virtual machine, a remote desktop) the 150 ms exit took
  close to 400.
- A disabled control wrapped in a tooltip (`tooltip=` or
  `with ui.tooltip(…)`) can be reached by the keyboard: the tooltip takes
  the focus and says why, and the control stays disabled. With a
  `disabled` bound to a state, that tab stop goes when the control is
  enabled again; a `tabindex` the app sets on the tooltip is kept.
- The framework's default icon (`favicon.svg`, `apple-touch-icon.png`)
  wears the brand's brown.

### Fixed

- `bretzel describe` cards say how a call is written: a `*` line where the
  keyword-only parameters begin, `async` before a coroutine
  (`async load(*, key='default')`), and a state class lists what it
  inherits (`lock`, `load`, `to_dict` on `SessionState`). The JSON schema
  is 3.1: `is_async` on callables and methods.
- `describe capabilities` shows calls that run: `filter_each` and
  `paginate_each` are iterated with `for`, `column` takes `label=` by name,
  `ui.dropdown_item`, and `t()` for the app's own sentences. `--theme` on a
  helper says it has no theme, and `ui.notification` no longer promises
  colours a theme cannot add.
- `bretzel check` judges `ui.*` however the module names it:
  `from bretzel import ui as u`, `bretzel.ui.html(…)`, `import bretzel as
  bz` were silent for every component rule, the injection rule included.
  `bretzel.lint.run()` accepts paths as `str`.

- An exception no route handled answers with the app's `@error_page(500)`
  and the security headers — a page, an action or a route of `app.fastapi`.
  It used to reach Starlette's outermost catch-all, where no render context
  was bound: the generic page went out without `X-Frame-Options` or
  `nosniff`. With `expose_errors`, the page shows the exception's type and
  message.
- `refresh(zone)` inside a `@background` task warns that no screen can
  receive it (its response has left), as it does outside a request. Write
  the state the zone reads, or ring a Topic.
- Under `base_path`, three addresses kept the prefix off: a boosted link
  into a page outside the current layout, `push_url()`, and
  `ui.table(row_href=…)`.
- The order of `app.include()` no longer decides which page serves a URL:
  `/items/new` is mounted before `/items/{item_id}` whatever the order, and
  two pages one URL could reach either way (the same path twice, two
  overlapping patterns) stop the app at startup, naming both.
  `app.include()`, `@app.middleware` and `@app.startup` after the app
  started raise instead of being accepted and ignored.
- `Bretzel(mode="prod", debug=True)` no longer refuses to start on a
  Feature contract drift — it prints it; `mode="dev", debug=False` checks
  it.

- `@idempotent` no longer swallows a retry: a run that fails or is refused
  (an exception, an answer of 400 or more) gives its key back, so clicking
  the same button again after a gateway timeout runs the handler. The key
  also covers the posted fields — the same button sent with other text is
  another operation.
- An origin listed in `cors_origins` can no longer drive the actions of a
  signed-in visitor: `/_bretzel/action/*` keeps the Origin check every
  other write has (it skips the session token only, its signature standing
  for it). Writing from such an origin takes `trusted_hosts`, as elsewhere.
- An attribute name that is not one (`attrs={f"data-{col}": v}` over a CSV
  header such as `x=1 onmouseover=… y`) is refused with a `ValueError`
  instead of writing a live event handler.
- In production, an app whose state lives in memory says at startup that
  its logouts are forgotten on restart: a cookie copied before a logout
  opens the account again. A `state_url` keeps them.

- `bretzel check <file>` judges the file within its app: the rules that
  read other files (a topic's readers, a theme's variants, the components
  the app uses) see every module of the folder holding `main.py`, and
  only the given file is reported on. Both editing hooks check one file,
  so they condemned correct code — « add `@reads` » to a topic read in
  another feature, « declare it » for a variant `core/theme.py` declares.
- The state rules (`unknown-kwarg` on `Todos.lock(…)`,
  `state-built-on-the-loop`, `undeclared-shared-counter`,
  `server-choice-without-action`) follow a state class imported from
  another file of the app (`state.py` / `logic.py`), and
  `undeclared-shared-counter` sees `scope="app"` and `self.views += 1`.
  Two features each declaring `CHANGES = Topic(…)` have two topics: one
  feature's writer no longer covers the other's missing one.
- `interpolated-handler-script` judges a value where it lands: inside a
  JS string `json.dumps` does not protect (an apostrophe closes the
  string) and `escape_js` does; outside, the reverse. A `%` format, a
  name bound to a built script and a helper returning one are judged too.
- The server stops while a tab holds its live stream. `app.run()` gives
  uvicorn `timeout_graceful_shutdown=5` (`bretzel dev` one second); a bare
  `uvicorn main:app` takes `--timeout-graceful-shutdown 5` (the demo's
  Dockerfile does). Ctrl+C and `docker stop` waited on the open stream for
  good, and the `@app.shutdown` hooks never ran.
- Every `@app.shutdown` hook runs, and the SSE broker and the state backend
  are closed, even when a hook raises; the failures are raised together at
  the end. One raising hook skipped the others and left the database open.
- The Redis SSE relay survives a dropped connection (a Redis restart, a
  failover): it logs it, subscribes again with a backoff, and tells every
  followed zone to refetch. It died at the first drop, without a log, and
  no tab heard the other workers again.
- `Bretzel(workers=N).run()` starts N workers: it hands uvicorn the import
  string it requires beyond one process. uvicorn refused the instance and
  the process exited.
- Reading a `@computed` no longer leaks: the dependency tracker drops a
  state instance's observers when the instance dies. Each read left them
  in a process-wide map for good, and each request got slower.
- Boxes that share a `name` (`ui.checkbox(name="ids", value=…)`) bring
  every ticked one: a `list` state field, a `list[int]` parameter and
  `form_value(name, cast=list)` get them all, in their item type. Only the
  last one arrived. A `ClientState` list arrives whole too.
- A double click on an `@idempotent` button that its own action redraws
  runs the action once: the signature is taken at the click, not read
  back from the redrawn button.
- `with MyState.lock()` writes what the block changed in place
  (`tasks.append(…)`) before it releases, and a block that raises writes
  nothing and puts the state back as it read it.
- A table row whose `repr` shows only its key (a Tortoise or Django
  model) is no longer served stale by the row memo: rows are recognised
  by their content, and an object with none to read is rebuilt.
- `disabled=0`, `checked=0`, `required=0` or `numpy.False_` leave the
  attribute off, and `visible=0` hides, as `False` does.
- Open modals share one stack. The page scrolls again after a link
  followed from an open dialog or drawer, after a zone re-rendered
  without its open dialog, and after two dialogs closed in either order.
  The last one opened is painted above the others and closes first on
  Escape, wherever it is declared in the page: a confirm declared before
  the dialog that opens it opened underneath it.
- `disabled=` reaches everything a component draws: the hidden input a
  select, a combobox, a date or time picker, a slider, a tags input or a
  toggle group posts its value with, a tag's ×, a held file's ×. A
  disabled field is no longer posted, and the form no longer accepts it:
  a forged post cannot write a field the page showed disabled.
- A control bound to a state field whose value is `None`, an `Enum`, a
  `time`, a `Decimal` or a `UUID` (`due: date | None = None` at its
  default) is named after its field and written by the form. It rendered
  with no `name`, and the handler received the old value.
- `ui.dialog` / `ui.drawer` / an anchored overlay whose `open=` is a
  server state field and that the person can close is refused without
  `on_close=`: Escape and × closed it in the browser only, the field kept
  `True`, and setting it to `True` again never reopened it.

- What a `@background` task writes is saved and reaches the open tabs. It
  ran after its request had committed and wrote into that registry: a
  `@writes(TOPIC)` or a state field changed there was lost without a word,
  and a chat stayed on « thinking… » until a reload. The task now runs in
  a fresh registry; its writes are diffed, committed, then broadcast to
  every tab, the one that scheduled it included. A `@writes` goes out as
  soon as it returns, during the task — a streamed answer shows as it goes.
- `bretzel check --deep` no longer counts a page whose body is only a
  `redirect()`: it never shows its layout.
- A retired framework name says what replaced it: `bretzel describe
  follow` and `bretzel check` on `from bretzel.state import follow` now
  point at `Topic` / `@reads` / `@writes`, where they promised a
  replacement `describe` did not know.
- `bretzel probe` no longer reports two false faults: the « latest » pill
  of a `ui.message_list` (`sticky bottom-3`, a gap the component writes)
  as content leaking past a stuck element, and a focus ring at the bottom
  of a `ui.pane` as cut by the `ui.viewport` around it, when the pane
  already scrolls on past that edge.
- A handler parameter nothing fills answers with what the submission sent
  and the shapes that work (`def set_tab(tab: str)`, `def set_tab(view:
  View)`, a `partial`, a default) instead of Python's bare
  `missing 1 required positional argument`.
- A `ClientState` value the browser kept from an older deploy
  (`persist="local"`) that its field now refuses no longer answers 500 to
  every action of that visitor: the default stays, the log says it, and
  the response writes the default back over the browser's value. A value
  a decoder refuses in its own words (`Decimal("12,50")`, a `date` or a
  `UUID` of the wrong type) is refused like any other — the default stays —
  instead of escaping as a 500.
- A `NaN` — the missing value of pandas and numpy — is a hole in a line
  chart, as `None` is, and an infinity a said error everywhere: they went
  into the drawing as `nan` (a broken curve, an error at each hover), or
  answered 500 for the whole page when the `NaN` came first. `ui.stat`
  takes a `NaN` value as no value.
- A `NaN` or an infinity in a `ClientState` no longer breaks the page in
  the browser: it was written as `NaN` / `Infinity`, which is not JSON, so
  the whole envelope failed to parse (no client state for any state of the
  page, no CSRF token, no live updates) and a patch carrying one was
  dropped. Such a number now reaches the browser as `null`, and a form
  field typed `float` refuses "nan", "inf" and "1e999".
- A chart whose values differ only by a float rounding (`0.1 + 0.2` and
  `0.3`) no longer hangs its worker.
- `ui.viewport(direction="row")` with a `ui.sidebar()` and a `ui.outlet()`:
  the outlet takes the room the frame leaves it. It was as wide as its
  page, and the page jumped when its widest element went.
- An element alone in a `@refreshable` zone keeps its own `id=`: the
  zone's id was written over it, and `#total` left the page.
- `attrs=` reaches the DOM on the children a parent draws (`ui.tab`,
  `ui.step`, `ui.tree_node`, `ui.toggle_button`, `ui.breadcrumb_item`…):
  it was dropped in silence.
- Tab leaves an open `ui.combobox` or `ui.select` for the next control
  instead of landing on its first option.
- A breadcrumb segment or a step hidden on the client (`visible=` bound)
  takes its chevron, or the line to it, with it.
- The sidebar's rail hides a child it cannot fold (a toggle group, a
  picker) instead of cutting it at 64 px.
- The grab zone of a `ui.resizable` handle no longer covers the
  scrollbar of the pane before it.
- `ui.scheduler` names the days in the page's own abbreviation (« Mi »,
  « mer. ») instead of cutting the full name to three letters.
- While a dialog or a drawer locks the page's scroll, the scrollbar's
  width is published as `--bz-scrollbar-gap`, for an app's fixed
  elements to keep their place.
- Without the zone order a browser sends, a zone inside another one no
  longer renders alone first (its notification went out twice).
- `bretzel check` no longer reports `interpolated-handler-script` on a
  variable whose every assignment is safe, or on `a if c else b` with two
  safe branches.
- The feature check counts `from features import mail` as a dependency
  on `mail`.
- Claude Code plugin 0.1.2: the check hook judges each session on the
  files it wrote. With two sessions in one folder, it judged every Bretzel
  file changed since the session began, by date — a session was told to
  fix another's work, in files that session was still writing — and a
  shell command against a stamp all sessions shared. A session now keeps
  the list of what its Write, Edit and shell commands wrote, a command
  being judged on the files changed since it started.
- Claude Code plugin 0.1.3: the skill says a file is judged with the rest of
  its app, and how a finding the code is for is marked at its line.

### Security

- The memory store, the default one, keeps JSON text, as SQLite and Redis
  do. It kept the objects a request handed over: a nested edit of an
  action that raised was kept, and a value read during a render (holding
  the state instance that read it) could reach another session as that
  object. What JSON cannot hold is now refused there too, as elsewhere.
- The address of an `addressable=True` table reads only what the table
  shows: `?sort=` keeps a column declared `sortable` (a sort on a hidden
  field ranked it — the salaries), and `?size=` has a ceiling,
  `Datatable.MAX_PER_PAGE` (200, or the state's default when larger).
- A logout revokes the session for an app that guards its pages with an
  `@app.middleware` calling `auth.user_id(request)`, as the docs show: a
  copy of the cookies taken before the logout opened the account again.
  App middlewares now run just inside the session layer, so they see a
  session already checked.
- JSON a client sends (a `list` or `dict` field, an event payload) is
  refused when it holds a lone surrogate (`\ud800`): ten ASCII characters
  posted to a shared `AppState` made every visitor's page answer 500.
- A client could no longer skip an access check by describing its screen.
  A partial navigation (`HX-Target: outlet_<layout>`) now still runs the
  layouts it does not redraw, so an `abort(403)` or `redirect()` written in
  a `@layout` holds on every way in. And after an action or a partial
  navigation the server redraws only the zones the client proves it was
  drawn: each zone carries `data-bz-zp`, a signature of its id for the
  person, presented back in `X-Bretzel-Zones` as `id~proof`. Before, a
  client could name any zone, or omit the header, and receive a zone of a
  page it may not open. A hand-written client (a test POSTing an action)
  now gets no zone unless it sends that header.
- A `javascript:` URL given as a URL object (pydantic `AnyUrl`,
  `httpx.URL`) or through `ui.table(row_href=)` is no longer written in the
  page; an `id=` is escaped in the JavaScript of `.open()`, `.focus()` and
  `.blur()`; a signature, CSRF token or OAuth `state` holding a non-ASCII
  character is refused (403) instead of answering 500.

## [0.1.0a9] - 2026-11-19

### Added

- `ui.table(row_href=…)` and `ui.datatable(row_href=…)`: where a row leads.
  A click goes there; Ctrl/⌘+click, Shift+click or a middle click open it
  in a new tab and the list stays. With `on_item_click` too, a plain click
  runs the action and the modified clicks still open the address.
- `bretzel describe --all`: the index followed by the module API, the
  keyword-argument routing and the bindable matrix.
- Six recipes, one complete app each, in Markdown: an edit dialog, a list
  shared live, a password login, pages with a navbar, a JSON route, and
  screens added to an existing FastAPI app. The docs serve them raw at
  `/recipes/<slug>.md` and as pages, and list them first in `llms.txt`.

### Changed

- `ui.number_input(wheel=…)` is off by default: a focused field changed
  its value, in silence, under a wheel meant to scroll the page. Pass
  `wheel=True` to keep it.

- A page arrives in two writes: what is seen first, then what is hidden —
  a closed dialog or drawer, a closed menu or popover — at the end of the
  body, in the same response. Nothing to change in the app. Measured on a
  real app: the page is ready 344 → 297 ms locally, 356 → 313 ms on a slow
  network. The response carries `X-Accel-Buffering: no`, so nginx passes
  each write on. The hidden part is then wired in short slices instead of
  one block, and the first click, key or focus wires what is left before
  the page's handlers see it: the load ends 40 to 140 ms sooner on the
  two apps measured.
- `ui.table` (and `ui.datatable`) does not rebuild a keyed row whose value,
  columns and state read have not changed: 393 → 297 ms of server time to
  change one status in a helpdesk list. When every row changes (new
  columns, a new page of results), the memo costs next to nothing: the
  state values the rows read are read once per table. In `mode="dev"` the
  row is rebuilt
  and compared instead, and `RowMismatchError` names the row whose
  `render=` reads something else (the time, a query, a global).

- `bretzel describe` without a name prints the component index and the
  module names — about a third of the former output. The rest moved to
  `describe --all`.
- Without `secret_key` nor `BRETZEL_SECRET_KEY`, an app generates its own
  key on the first start and keeps it in `.bretzel/secret_key` (readable
  by its owner only): it starts in production without a key in the code,
  and sessions survive a restart. `bretzel new` no longer writes key
  handling in `app/main.py`.
- `bretzel probe` names both installs it needs when one is missing:
  `pip install "bretzel[probe]"` and `playwright install chromium`.
- Claude Code plugin 0.1.1: `bretzel check` also runs on the files a shell
  command wrote, and on what the session changed before the agent hands
  back.

### Fixed

- A drag across the text of a clickable card or table row selects it and
  sends nothing; the second click of a double click neither. The text of
  a clickable row is selectable again: an address is copied from a list.
- `ui.tags_input` and `ui.combobox` leave the keys of an IME composition
  (Japanese, Chinese…) to the IME: the Enter that confirms the characters
  no longer makes a tag or picks an option.

- An existing FastAPI app keeps its API once Bretzel is added to it: a
  request without any cookie (a program calling the API) no longer needs
  the CSRF token — the Origin check stays — and an HTTP error answers
  FastAPI's `{"detail": …}` JSON to a caller that does not ask for HTML.
  A browser still gets the error page. A program that keeps cookies (a
  `requests.Session` that fetched a page first) still needs the token, as
  in Django or Rails, but the 403 now tells it why in JSON and names its
  three ways through: no cookie, a bearer token, or the token echoed from
  a page. A route of the app on `/docs`,
  including in an included router, is refused at start-up when
  `api_docs=True`.
- A refreshable inside another one: a change redrawn alone in the inner
  one is no longer lost when the outer one redraws next (a reply that
  stayed open after Send).

## [0.1.0a8] - 2026-11-15

### Added

- The docs serve `/llms-full.txt`: the map of `llms.txt` followed by every
  component's page, one file for an assistant to read whole.

### Changed

- `ui.message_input`: with nothing to send (no text, no file), the send
  button dims, stops reacting and says `aria-disabled`; it lights up again
  as soon as something is typed or attached.
- Every shade between the eleven chosen colours is now computed, never
  dosed by hand. A tinted background, a hover, a pressed state, a border or
  a focus ring starts at the dose it had and only grows when it does not
  read — against the page, a panel and a field's grey, in each mode. A soft
  badge, a sent message, a pressed toolbar button and an active tab now
  show on every theme, including the pale ones (Candy, Brutal).
- Components write named steps instead of opacities: `border-line`,
  `bg-hover`, `bg-pressed`, `bg-tint`, `text-placeholder`, `text-faint`,
  `bg-backdrop`, `bg-glass`… and, for each vivid colour, `bg-error-wash`,
  `-wash-hover`, `-edge`, `-ring`. A theme that writes its own classes can
  use them too; `bg-text/5` still compiles but is no longer measured.

## [0.1.0a7] - 2026-11-15

### Added

- `bretzel check` counts the positional arguments of a `ui.*` call:
  `ui.card("Title")` is refused before it runs, and a container is told
  where its content goes (`with ui.card(): ui.text(…)`).

- `Bretzel(state_url="sqlite:///state.db")`: the server states — page,
  session, user, app — live in one SQLite file and survive a restart
  (`bretzel dev`'s reload included). Standard library, nothing to install;
  about 0.4 ms more per request than memory, which stays the default.

- `ui.divider(gap=...)`: the space on each side of the line, on the scale of
  every other `gap=` (`none`, `xs`, `sm`, `md`, `lg`, `xl`). `sm`, the default,
  is the spacing it had; `gap="none"` is a line with no margin, the rule
  between the lines of a form. A vertical divider takes it left and right.
- `variant="ghost"` on the field family — `ui.input`, `ui.textarea`,
  `ui.select`, `ui.combobox`, `ui.tags_input` (and `ui.editor`): no background,
  no frame, the container structures the screen (the lines of a mail). A
  click puts the caret in; the focus ring shows for a keyboard user only,
  marked by `data-bz-keyboard` on `<html>` (set by Tab, cleared by a
  pointer). `"surface"`, the default, is the framed field.
- `ui.tags_input`: free values typed as tags inside the field — the recipients
  of a mail, the labels of a task. Enter, Tab, `;` and `,` turn what is typed
  into a tag, a paste of several values makes several, Backspace selects then
  removes the last one, a double click puts a tag back into text. Suggestions
  (`options=`, drawn by `render=`) show on focus and filter while typing;
  `on_search=` lets the server replace them. `pattern=` marks an invalid value
  in red, the reason in its tooltip. Past about four lines the field scrolls
  inside.
- `ui.editor`: a text field that formats — bold, italic, bulleted and
  numbered lists, links — whose value is Markdown, bound both ways. One
  format: Enter goes to the line, Enter on an empty line starts a
  paragraph, 3/4 of a line below; Ctrl+B, Ctrl+I, Ctrl+K; `- ` or `1. ` starts a list; a paste
  from Word, Outlook or a web page keeps the format and drops fonts, sizes
  and colours. The formatting bar sits above the text, and
  `ui.editor_tool` adds buttons of one's own to it. `variant="ghost"`
  drops the background and the frame. Commands: `.set()`, `.clear()`,
  `.insert(markdown)`, `.focus()`, `.blur()`. Built on ProseMirror, shipped
  in the wheel (92 KB compressed) and loaded only by a page that has an
  editor.
- `ScrollbarConfig(show=…)`: `"hover"` (the default) hides the scrollbar at
  rest and shows it while the pointer is over the region that scrolls and
  while that region scrolls, as the new Outlook, Gmail, Slack or VS Code do;
  `"always"` keeps it drawn. Either way it has no arrow buttons.
- `ui.toggle_group(orientation="vertical")` stacks its items in a column — a
  rail of icons: square icon-only items, labelled ones as full-width rows,
  the group as tall as its content, and the items' tooltips open to the
  right of the column. The same word as `ui.resizable` and `ui.stepper`.
- `ui.toggle_group(variant="ghost")`: no background, border or inset around
  the items — a rail sitting on its column. `"surface"`, the default, keeps
  the frame. The chosen item's pill is the same in both; the same words as
  `ui.button`.
- `bretzel probe` reports "the controls of a row share one height" when a
  flex row holds buttons, fields, selects or toggle groups of different
  heights — an `md` button beside an `sm` icon button. Each control is
  measured on its frame; a textarea, a lone control, a control laid over a
  field and a size ladder shown on purpose are left alone.
- `bretzel probe` reports "every control has a name" when a rendered
  button, link, tab, toggle or field has no accessible name (no text,
  `aria-label`, label, placeholder or title).
- `bretzel probe` scrolls every region that holds a sticky element and
  reports "nothing scrolls into view past a stuck element" when content
  shows between the element and the edge it sticks to: `sticky top-0` sticks
  inside the region's padding, so rows passing under a search reappeared in
  the band above it.
- `bretzel probe` measures each focused element's focus ring during its Tab
  pass and reports "no focus ring is clipped" when an ancestor that clips
  its overflow cuts it — a field flush against the edge of a pane loses the
  4 px of its ring there. Neither `bretzel check` nor "nothing is clipped
  without recourse" could see it: a ring is a shadow, and only exists while
  the element has focus.

### Changed

- One rule of motion for every component: one aims at a control, it
  answers in 150 ms; a state changes in 200 ms both ways; a field's list
  or a tooltip appears in 75, a menu or a popover in 150, a dialog, a
  drawer or a toast in 200; data enters once (bars and slices 500, a drawn
  line 1 100) and an update glides in 400. What one chains on (a list, a
  menu) still closes at once; `ui.dialog`, `ui.drawer`, the sidebar's
  mobile drawer and a toast now leave in 150 ms ease-in, the inverse
  gesture of their entry, letting the pointer, the focus and the
  keyboard go on the first frame (`inert`). A transition that names no
  curve is ease-out. Under "reduce motion", the carousel jumps and the
  skeleton holds still; the spinner keeps turning.

- One message everywhere: the README (so PyPI), the package summary and
  keywords, the docs' home, `llms.txt` and descriptions, the plugin's
  manifests and `BRAND.md` now say « The mockup is the app » — a Python web
  framework for building apps with an AI agent — where six taglines ran.

- **Breaking:** `redis_url=` is gone; `state_url=` says where the states
  live, and its scheme chooses: `sqlite:///…`, or `redis://…` (still the
  `bretzel[redis]` extra, still the only form that serves `workers > 1`).
  Any other scheme is refused at construction.

- The default accent is the brown of a baked pretzel's crust: `primary` is
  `#8a4a1f`, and `#9e5e34` in dark mode (white text, 3:1 on `interface`),
  instead of the plum `#682747` / `#b9467f`. An app that sets its own
  `primary` is unaffected; one that relies on the default changes colour.
- A `ghost` field has no horizontal padding: its text, the tags of
  `ui.tags_input`, the bar and the text of `ui.editor` start at the edge of the
  field, as the To and Subject lines of a mail. The vertical padding stays:
  the field keeps the height of a `surface` one.
- `ui.accordion`: the text of a header can be selected — a drag, a double or a
  triple click selects it, and only a click folds. The header is a
  `div role="button"` in the Tab order (Enter and Space fold it,
  `aria-expanded`, `aria-controls`; a disabled one carries `aria-disabled`),
  no longer a `<button>`, whose text a browser does not let one select.
- The letters of a tag inside a field (`ui.tags_input`, `ui.combobox`
  multiple) are the size of the text typed in it, at every step — 14 px
  beside 14 px of typing at `sm`, 18 px at `xl`. The tag's box keeps the
  badge's height.
- `ui.combobox(multiple=True)` keeps ONE line and its height: the picks that
  fit, then a « +N » pill for the rest (the whole list stays in the panel).
  Its pills used to wrap and the field grew — a combobox lives in toolbars
  and filters, and must not move the layout.
- The tags of `ui.combobox`, `ui.select` and `ui.tags_input` take the size of
  their field (`md` tags in an `md` field): they were one step smaller, 12 px
  of text beside 14 px of typing.
- `ui.resizable`'s line at rest follows `gap`: with a gutter, nothing is
  drawn (the space already separates the panels); with `gap="none"`, a
  one-stroke line in the framework's border tint, like a card's outline or
  `ui.divider`. Under the pointer and while held it takes the colour, as
  before. `size=` now sets the grip only, which shows under the pointer, on
  focus and while held — no longer at rest.
- An accordion section folds as smoothly as it unfolds (200 ms), and its
  chevron turns back at the same pace. It used to fold at once, which made
  everything below it jump: a section stays in the page, so it is a state
  change, animated both ways — a dialog or a menu still goes at once.

### Fixed

- `ui.tooltip(delay=0)` shows at once; the `0` fell back to the default
  225 ms. And the page itself no longer fades its colours in on every load.

- The documentation no longer shows code that fails: `ui.card(t.title)` on
  `/drag`, `ui.pagination(total=…, per_page=…)` on `/lists`,
  `ui.switch(value=…)` and an `active=` the interval never had on `/cadence`.
  The `from __future__ import annotations` trap, gone from the framework, is
  gone from `/traps` and the cheat sheet; `/state-server` says every field
  goes through `field(...)`. A gate now binds every `ui.*` call the docs, the
  landing, the READMEs and the plugin's skills show to the real signature.
- The component gallery's headers name real members (`ui.stack` and
  `ui.drag_and_drop` never existed), and its component count is read from the
  code, as are the docs' on `/tree` and `/charts`.

- A stored state whose field no longer accepts its value (the field changed
  type, a validator appeared) no longer answers 500 to every request that
  reads it: the value is dropped with a warning on the `bretzel.state`
  logger, and the field keeps its default.

- An `xs` `ui.radio` centres its circle on the first line of its label, as a
  checkbox and a switch do: the 12 px circle sat 2 px above.
- A variant row keyed by slot lands on that slot, as a size row does: a
  `ui.badge`'s own cross wore its variant's classes only inside the pickers.
- A name given with `attrs={"aria-label": …}` to a field whose root is a
  wrapper (`combobox`, `select`, `number_input`, the date pickers,
  `tags_input`, `slider`, `file_upload`) lands on the element one types in or
  operates: it stayed on the wrapper, and the field was announced unnamed.
- An icon-only control with a `tooltip=` — `ui.tab`, `ui.toggle_button`,
  any button or link — takes the tooltip's text as its accessible name
  (`aria-label`). Only `ui.icon_button` did; an icon tab was announced as
  "tab" and could not be found by its name.
- `ui.accordion` draws its headers' focus ring inside (`ring-inset`): its
  root clips to its rounding, so the first and last headers lost the edge of
  their ring.
- In Chrome and Edge 121+ the theme's scrollbar was the platform's (about
  10 px, with arrow buttons) instead of `ScrollbarConfig.width`: the
  standard `scrollbar-width` / `scrollbar-color`, meant for Firefox, switch
  the `::-webkit-scrollbar` rules off. They now apply in Firefox only.
  `ui.file_upload`'s file strip follows the theme's bar.
- A `ui.resizable` panel hidden by a `visible=` binding takes its handle and
  its gutter with it, and the panels left share the whole group. The handle
  stayed at the edge, with the `gap` beside it. With three panels and the
  middle one hidden, the handle left drags the first and the last.
- `ui.divider` draws the framework's border: `border-text/10` (the sidebar's
  edge, a card's outline) when neutral, the colour's border step otherwise,
  in the theme's stroke width. It was a 1 px box at 20 % of the muted text
  colour, about three times the contrast of the borders around it.
- A component hidden by its `classes=` (`dark:!hidden`) or by a `visible=`
  binding no longer leaves an empty box when it has a `tooltip=`: the
  tooltip's wrapper hides with it. The box took its share of the row's
  `gap`, and a light/dark pair of buttons moved by 8 px from one scheme to
  the other.

## [0.1.0a6] - 2026-11-11

### Added

- A Claude Code plugin, `claude-plugin/`, installed from the repository
  (`claude plugin marketplace add JeanHoccart/bretzel`, then
  `claude plugin install bretzel@bretzel`). Asked for a screen, Claude first
  builds a real mockup — a throwaway Bretzel page on invented data, with the
  components and theme the app will ship — shows its screenshots in light
  and dark, and turns the validated mockup into the working screen. A hook
  runs `bretzel check` on every Python file it writes.

### Changed

- `bretzel check` (`unknown-kwarg`) sees a word the framework retired before
  the code runs: a name imported from `bretzel…` that does not exist
  (`from bretzel.state import follow`), a keyword a framework callable does
  not take (`@refreshable(broadcast=…)`, `Bretzel(texts=…)`), and an unknown
  keyword to a `ui.*` helper (`ui.notification(variant=…)`). Each used to
  pass the check and fail at import, or the day the line ran.

### Fixed

- An `overlay` sidebar (the phone menu) keeps a `navigation` landmark: since
  it became a modal `dialog`, its links were found by no navigation role.
  The landmark is now inside the dialog, the usual shape of a modal drawer.

## [0.1.0a5] - 2026-11-11

### Added

- `ui.link(size=…)`, with the steps of `ui.text`. Without it a link keeps its
  parent's size, as before.
- `Topic`, `@reads` and `@writes` in `bretzel.state`: what is not a state (a
  database, a file, an API) is followed by declaring which functions read and
  write it. `refresh(topic)` redraws without a write. `bretzel features`
  shows who reads and writes each
  topic, and `bretzel check` reports one wired on a single side.


- Lint rule `unknown-theme-color`: a colour utility whose colour no theme
  has — `border-base-300`, `text-base-content` (DaisyUI's names),
  `bg-primary-500` (Bretzel's colours have no shades). Tailwind generates
  no rule for it, in dev as in production, and the property falls back to
  the text colour: a black line where a hairline was meant, with no error
  anywhere. Found in an app on 2026-10-30, written twice. The hint gives
  the theme's way (`border-text/10`).
- `t("Create")` translates an app's own sentences: the sentence as written
  in the code is the key (gettext's choice), `Bretzel(translations={"fr":
  {...}})` gives the other languages, a sentence nobody translated shows as
  written, and a counted sentence (`t("{n} task", n=n, plural="{n}
  tasks")`) takes the language's form. A table for an undeclared language
  or a renamed hole raises at startup. `bretzel translations <module:attr>`
  lists, per language, the sentences a table lacks and the entries no call
  uses any more. `examples/kanban` moved from its `tr(en, fr)` to `t()`.
- The framework's own sentences ship in French: `lang="fr"` is enough,
  `texts=` keeps only an app's real differences (three apps retyped the
  same table). A counted sentence follows the language's plural rule
  (CLDR, whole numbers): « 0 résultat » in French, Russian's `few` and
  `many`; `texts=` accepts the `_few` / `_many` forms.
- `python -m bretzel` runs the CLI where Python's `Scripts` folder is not on
  `PATH` (the `bretzel` command answered « not found » on Windows).
- `bretzel features <module:attr>` prints the map of an app's features —
  kind, first docstring line, routes, what each exposes, imports and is
  used by — then what to fix in the contracts: `uses` that differ from the
  real imports, a public symbol nothing outside its feature uses, a symbol
  taken from a feature that does not expose it (constants recognised by
  identity). `bretzel impact <module:attr> <file>…` names the features a
  change touches through the imports, their pages, and the probes that
  visit them.

- `Theme(spacing=…)` takes three families, like the radii: `field` (the
  controls — Tailwind's `--spacing`), `box` (the padding inside cards and
  panes) and `gap` (the space between blocks). A single length still sets
  all three. An app can now make its pages tighter or airier without
  resizing its buttons: `Theme(spacing={"gap": "0.1875rem"})`. The layout
  components' scales read `--bz-gap-N` / `--bz-pad-N`; the showcase studio
  has the three sliders.

- `follow(*states)` in `bretzel.state`: the zone being rendered follows these
  states without reading them. For data that is not a state — a database,
  the clock: bump a revision state on the write, and call
  `follow(ContactsRev)` in the function that reads the data; every zone
  calling it follows the writes.

- `bretzel check` reads four app idioms that break nothing and drift an app
  from the framework: a dialog opened by a server state that carries
  nothing but that boolean (`dialog-opened-by-a-server-flag` — open it with `dialog.open()`), a pill
  built by hand (`badge-built-by-hand` — `ui.badge`), a component forced
  with `!` classes and no comment saying why
  (`component-forced-with-important`), a breadcrumb drawn by hand
  (`breadcrumb-built-by-hand` — `ui.breadcrumb`).

- In debug mode, a list with no `key` that moves under a client state (an
  open menu, a ticked box) warns, naming the zone and the list: that
  state follows the rank, not the item — iterate with
  `ui.each(items, key=...)`. Only then: a `for` over a fixed list, or a
  list with no client state inside, never warns.
- `bretzel vendor [--force]` downloads the third-party scripts into
  `./.bretzel/vendor/`; the startup warning names it.
- `ui.scheduler` and `ui.scheduler_item`: events posed on a grid of time,
  to the minute — day, 3 days, week and month views; side-by-side lanes,
  all-day bars across days; drag a card, pull its bottom edge, and the
  server accepts, refuses (the card goes back) or asks first (the card
  waits). Today's number is filled — the one marked day.
  Its hours follow the page's language: « 8h », « 10h10 » in French.
  `on_create=`: a slot traced on the empty grid reaches the handler as a
  `Reschedule` with an empty `event_id`.

### Changed

- **Breaking:** Redis is an extra: `pip install 'bretzel[redis]'`. Only an app
  running several workers needs it (`redis_url`); `import bretzel` no longer
  imports it, and setting `redis_url` without it says how to install it.
- A Markdown title takes `ui.heading`'s scale: `## Why` is as large and as bold
  as `ui.heading("Why", level=2)` (it was a step smaller and lighter). The
  `markdown` theme only spaces its titles now; their size and weight follow
  the `heading` theme.
- `redirect()` called while a page renders for an ordinary navigation
  answers a real `307` instead of raising: `@page("/") def home():
  redirect("/strategies")`. Elsewhere outside htmx it still raises, naming
  `redirect_response()`.
- `refresh(zone)` redraws the zone in the acting tab only; to reach the
  other tabs, write a state they show or ring a `Topic`.
- **Breaking:** `ui.link` no longer takes a dedicated `download=` parameter. A
  link to a `@download` route now downloads from any component, with nothing to
  write; a file served by another route uses the HTML attribute,
  `attrs={"download": ""}`. Before, every component but `ui.link(download=True)`
  lost the page's content instead of downloading.
- `.set()` on the date, week, month, time and date-range pickers takes what
  `value=` takes: a `date`, a `time`, or a `(start, end)` pair. A `date` raised
  a `TypeError`.
- With several series, `on_item_click` on `ui.bar_chart` and `ui.scatter_chart`
  also receives the series name: `(label, value, series)`, `$event.detail.series`.
- `ui.notification(color=)` replaces `variant=`: elsewhere `variant` is the
  look, here it was the colour. `ui.message_input(loading=)` replaces `busy=`.
  The old names are refused with the new one.
- `ui.tabs` gains `.set()`, `ui.link(disabled=)` accepts a binding and
  `ui.scheduler` takes `week_start=`, like `ui.calendar`.
- `ui.radio_group` gains `.clear()`, which unticks every radio.
- `.deselect_all()` on a single-value `ui.select` or `ui.combobox` now refuses,
  like `.select_all()` and `ui.toggle_group`.
- `ui.sidebar(collapsible="overlay")` is a modal for the keyboard and the
  screen reader too: `role="dialog"`, `aria-modal`, and Tab stays in the panel.
- An opening dialog, drawer or overlay sidebar gives the focus to its first
  element actually displayed; a hidden one made it give up.
- A bound `disabled=` on `ui.month_picker` and `ui.week_picker` also reaches
  their calendar, as on `ui.date_picker`.
- A client `on_change=` on a picker runs once per entry, with the value. It
  also heard the visible field's own `change`: twice, the first time on the
  raw text.
- A server `on_focus=` / `on_blur=` on `ui.combobox` receives the field's
  values, like every other field.
- `Component.BINDABLE_CARRIERS` is gone: a component whose bindable prop
  acts on an inner element calls `self.forward_binding(prop, attrs)` in
  `render()`, which already covered every case the map did.
- An application owns its refreshable zones (`Bretzel.zones`). `@refreshable`
  only marks the function; the app finds its zones at startup. Two functions
  under one `name=` now stop the start with a sentence, where one of them
  silently never refreshed.
- A `ui.dropdown` (or any overlay) whose trigger is a
  `ui.message_input_tool` goes to the bar of `ui.message_input`: many tools
  behind one button.
- The colour picker's palette is shared by the page, like the calendar
  pickers' header: one `<template data-bz-part>` per distinct part, cloned
  into a panel the first time it opens (`render/shared_parts.py`,
  `$bz.parts`). Each `ui.color_picker` shipped its 31 swatches; the
  showcase's studio page (22 pickers) went from 1 085 KB to 607 KB, a
  `ui.color_picker` from 15.7 KB to 3.6 KB. A swatch reads and writes the
  picker's value through its scope (`_read` / `_write`), so a picker bound
  to a state shares the same palette. The API does not change.
- The calendar pickers of a page share ONE header. `ui.date_picker`,
  `ui.date_range_picker`, `ui.month_picker` and `ui.week_picker` each
  shipped their calendar's arrows and month / year menus — 14 KB a picker,
  each menu with its own scope and two listeners on `document`: 44 % of a
  settings page with 13 pickers. The page now carries one `<template>` per
  distinct header, with its theme, and a picker clones it the first time
  it opens; a picker never opened holds no header at all. The school's
  settings page went from 447 KB to 239 KB. The API does not change; an
  inline `ui.calendar` keeps its own header.
- One switch, `disabled` (API rule R4): `ui.tooltip(enabled=x)` is
  `ui.tooltip(disabled=…)`, and `ui.interval(active=x)` is
  `ui.interval(disabled=~x)` — a binding negates with `~`. The old names
  raise with the new one in the message. `ui.dropzone(locked=)` and
  `ui.scheduler_item(editable=)` keep theirs: they turn off a capability,
  not the component.
- One word, one meaning (API rule R1): `ui.date_range_picker(close_on_close=)`
  is `close_on_pick=`, as on the four other pickers; `weekstart=` is
  `week_start=` on `ui.calendar`, `ui.date_picker`, `ui.date_range_picker`
  and `ui.week_picker`; `ui.scheduler(on_select=)` is `on_item_click=`, as
  on `ui.table` and the charts. A component retires a name through
  `RENAMED_PROPS`, and the refusal names its successor.
- Every tooltip of a page is ONE panel, `#bz-tip`, rendered once with the
  app's merged tooltip theme and shown by the runtime (`25_tip.js`). A
  `tooltip="…"` is now a wrapper carrying `data-bz-tip*` attributes — no
  scope, no listener, no panel of its own: the kanban board went from
  328 KB to 257 KB, the grade book from 189 KB to 154 KB. The API does not
  change. The collapsed sidebar rail and the charts, which kept panels of
  their own with a COPY of the tooltip's look, show the same panel: a
  `Theme(components={"tooltip": …})` now restyles all of them. The colour
  picker's swatches and the scheduler's compact cards left the browser's
  `title` bubble for it. The panel sits at the top of the stacking scale
  (a swatch's tooltip showed under the picker's panel), and it describes
  the focusable control unless its name already says the same words.
- `ui.color_picker` shows its clear cross by default (`clearable=True`), like
  every picker: a picker empties with one click, a text field with the
  keyboard. A colour that may never be empty passes `clearable=False`.
- A fixed call order (API rule R5). A component with no identifier takes its
  text first: `ui.checkbox("I agree")`, and likewise `ui.switch`,
  `ui.form_field`, `ui.divider`, `ui.sidebar_section`, `ui.file_upload` —
  `label=` still works. A child a parent selects takes its `value` first,
  required, and its label named: `ui.accordion_item`, `ui.tree_node` and
  `ui.radio` no longer accept a missing `value` (two items sharing `""`
  opened together), and `ui.toggle_button("a", label="A")`. A field's
  value is always named: `ui.date_picker(value=…)`, and likewise
  `ui.calendar`, `ui.color_picker`, `ui.date_range_picker`,
  `ui.month_picker`, `ui.time_picker`, `ui.week_picker`.
- A feature's `kind` is now checked in `mode="dev"`, with the other
  contracts: a `data`, `logic`, `state`, `infra` or `job` feature that
  imports a `shell`, `layout`, `page` or `error` one, a page provided by a
  feature that is not a `page` (a layout by neither `shell` nor `layout`,
  an error page by no `error`), and a `page` that mounts no page stop the
  app with a `FeatureError`. None of the example apps broke either rule.
- A `@refreshable` zone directly inside a parent that draws its children
  itself — `ui.tabs`, `ui.stepper`, `ui.accordion`, `ui.tree`,
  `ui.breadcrumb`, `ui.toggle_group`, `ui.resizable`, `ui.scheduler` — is
  refused (`ComponentUsageError`). It rendered at load and lost its child
  the first time it refreshed alone, since its fragment came out without
  the parent: the tab left the bar, the step disappeared. Put the zone
  around the parent. `ui.form_field` refuses a zone too: the field goes
  inside the zone. `ui.fragment` is still traversed, and `ui.sidebar`,
  which only places its children, still takes a zone (its footer).
- `ui.tab`'s identifier is `value`, as on `ui.accordion_item` and
  `ui.tree_node`, and it is required: `ui.tab("messages", label=…)`. It
  was `tab_id`, with a default of `""`, so a tab written
  `ui.tab(label=…, id="x")` — `id` being the HTML id — had no identifier
  at all.

- In `mode="dev"`, an app whose `Feature` contracts lie no longer starts
  (`FeatureError`, every line listed): a `uses` that differs from the real
  imports, or a symbol taken from a feature whose `provides` does not hold
  it — constants included, recognised by identity. It used to be a startup
  WARN. Production never refuses to start over a contract. The example apps
  declare the 32 constants other features took from them.


- **Breaking:** `@refreshable` no longer takes `deps=`. A zone follows every
  state it obtains while it renders — `MyState()` or `await MyState.load()`,
  in its body, in any helper it calls, in a table's `rows=` — and re-renders
  when one of them changes. Nothing to declare, so nothing to declare wrong:
  a forgotten state froze the zone, a state too many re-rendered it for
  nothing. Migration: delete `deps=`; for data that is not a state, see
  `follow()`.
- A zone follows the FIELDS it read, not the whole class: an action redraws
  it only when one of those fields changed. On the comparison helpdesk,
  opening a ticket no longer redraws the status filter. A `@computed`
  makes the zone follow the fields its value was computed from. What a
  descriptor cannot see counts as the whole class: `to_dict()`, `errors`,
  `follow()`, a state obtained and handed on without a field read.
- `broadcast=` publishes only when a field its zones read changed: a
  channel stays quiet when the write touched nothing they show.
- What a zone follows is now known PER CLIENT: a zone's element carries
  what its render read (`data-bz-r`, one short id per field), and the
  runtime sends it back with the zone's fingerprint. Two clients in two
  branches each follow their own, on any worker. A runtime that does not
  send it falls back on what the process learned.
- A component's reads belong to ITS zone wherever it renders: a zone's
  tab that `ui.tabs` composes outside the zone's own render is still
  followed (and `ui.datatable` no longer works around it).
- The example apps follow their database by TABLE, in
  their SQL doors: `query()` reads the revision of every table it names,
  `execute()` bumps it. Their nine hand-written revision tokens, the
  `follow()` lines that read them and the zones that followed a dialog's
  draft in place of the table it wrote are gone.

### Removed

- **Breaking:** `Bretzel(texts=...)`. One table says every word on screen:
  `translations={"fr": {"sidebar.toggle": "Ouvrir le menu", "Save":
  "Enregistrer"}}`. A sentence Bretzel wrote is named by its key, an app's
  own by itself; a key shaped like Bretzel's that names none raises at
  startup, with the closest name. A monolingual app writes its language:
  `texts={...}` becomes `translations={"fr": {...}}`.
- **Breaking:** `@refreshable(broadcast=[...])`. A zone is now redrawn in
  every open tab showing it, as far as the scope of what it read allows: a
  `PageState` stays in its tab, a `SessionState` in its session, a
  `UserState` with its user, an `AppState` or a `Topic` reaches every tab.
  Remove the argument. The refetch route is now `/_bretzel/refetch/<zone>`.
- **Breaking:** `follow()`. Attach the functions that read the data with
  `@reads(TOPIC)`.
- **Breaking:** `refresh("name")`. Pass the zone itself, or a `Topic`. `name=`
  stays: it gives their identity to zones built in a factory.


- `refresh(zone, rows=[…])`, the `zone-rows` SSE event and the refetch
  route's `?rows=`: a second path for what the zone diff does by itself. A
  zone refreshed with `refresh(zone)` already ships only the rows that
  changed, and a row that came or left rides a list patch; a table too long
  to render on each change is a `ui.datatable`, which paginates. `rows=` now
  raises a `TypeError`. `RowReport` leaves `bretzel.render`, and a broker's
  `publish` loses `event=` and `data=`, which only that event used.
- `looks_like_client_expr`, `reads_as_client_expr` (`bretzel.components.base`)
  and `reactive_prop(never_code=…)`: the heuristic that read a string as
  client code is gone (see Security), and `never_code` only switched it
  off for one prop. An app that passed an expression as a plain string
  wraps it: `ClientExpression("count >= 10")`, or `bz-attr:` by hand.
- `zone_ids_watching` (`bretzel.render`): it read the `deps=` index, which
  no longer exists.
- The `bretzel check` rule `zone-listening-too-widely`: a zone no longer
  declares what it follows, so it can no longer declare its child's.

### Fixed

- `ui.icon(set="phosphor")` draws: Iconify knows the set as `ph`, and
  `phosphor:heart` answered 404 everywhere, so nothing was drawn. The
  everyday name becomes the prefix before it reaches the page, in the short
  form and in the full one (`"phosphor:moon"`).
- An icon nobody has gets an empty 404 from the relay, not the app's HTML
  error page (89 KB) that the icon component never finished receiving — a
  page holding one never reached network idle.
- A `redirect()` to a page of the same layout lands what the action changed
  in that layout (a sidebar counter, a banner) before htmx navigates: htmx
  never swaps an `HX-Location` response, and the next patch of such a zone
  missed (« a patch of zone … found the page changed under it »).
- An element whose `id` is legal HTML but not a CSS identifier (`"137"`,
  `"a b"`) is patched by its position: htmx selects an out-of-band element
  with an unescaped `"#" + id`, which threw and dropped the whole response.
  The rule lives once in `protocol.ADDRESSABLE_ID`, read by the server and
  the runtime.
- A loop key that is not a valid id segment (`"NOM01 Prénom01"`) becomes a
  stable digest, so a keyed row's id holds no space and its patch lands.
- A zone's fingerprint ignores its refetch URL, signed per session: two
  clients of one zone held two fingerprints of the same content.
- What someone is typing in a zone another tab redraws survives that
  redraw, unless the server changed that very field.
- A card dropped on a terminal `ui.dropzone` (an archive strip) leaves the
  board even when the pointer crossed another column on its way: it came
  back. The gesture had left it in that column, which the server never
  changed, so the zone diff (since 2026-10-23) never touched it and the
  drop was undone. A terminal or overwrite drop now puts the card back
  where it came from — and while the pointer is over the terminal zone,
  the card leaves the board: hidden, only the floating preview remains,
  until the answer removes it or shows it again on a refusal.
- A date field shows its day in the page's language, as people write it —
  `16/10/2026` in French, `10/16/2026` in American English — the month
  (« novembre 2026 ») and the week (`02/11/2026 – 08/11/2026`) too; the
  value posted stays ISO, and what the field shows reads back. It showed
  `2026-11-03` under a French calendar.
- `ui.number_input` takes the language's decimal mark: a French user types
  and reads « 2,5 », the form posts « 2.5 ». The comma was refused before
  it landed. The value now travels in a hidden input — a probe that typed
  into `input[name=…]` targets the text field beside it.
- `ui.filter_each` ignores accents: « emilie » finds « Émilie », as in a
  datatable or a combobox — it folded only the case. Four recipes folded a
  searched text (NFD, NFKD, `casefold`, an accent range); there is now one,
  `bretzel.core.text.fold`, and its browser twin `$bz.fold`, held equal.
- A card dropped on a `ui.dropzone` stays where it was dropped while the
  server asks something (a modal dialog, no redraw), and goes back only if
  the question ends without an answer that moved it — it went back at once,
  under the question. The end-of-drag click is swallowed too. Both rules
  came from `ui.scheduler`; they now live once (`$bz.gesture`) for both
  gesture engines, with the thresholds.
- The automatic busy state draws `ui.spinner`'s ring. A button waiting on
  its request turned in .7 s with its gap on the right and a fixed 2 px
  stroke, a busy field drew a pale full ring, `ui.spinner` (and so
  `loading=True`) turns in 1 s with its gap at the top and the theme's
  stroke: three looks for « waiting ». A gate holds them together.
- A `ui.sidebar_footer_item` row lights on hover like a `ui.dropdown_item`
  (4 %, it was 6 %): the same row, in the same kind of panel. A gate now
  holds every `MenuItem` row to the dropdown's theme.
- A node a swap removes is disposed. Idiomorph and htmx remove nodes
  without telling the runtime, so their effects stayed subscribed: an
  effect that read the client state (`$bz.state`) kept its node, and the
  whole previous page, alive — +7 386 DOM nodes per `/select` ⇄
  `/dropdown` round trip on the playground, after garbage collection.
  After each swap the runtime now disposes the bound nodes that left the
  document.
- A page left by a navigation gives back its listeners on `document`.
  Every overlay subscribes to Escape and to the click outside from its
  `bz-init`; nobody ever unsubscribed, and each `/select` ⇄ `/dropdown`
  round trip on the playground left 84 more, each holding the previous
  page's DOM. The running `bz-init` now owns what `$bz.helpers.escapeKey`,
  `clickOutside` and `onWindow` subscribe, and its node gives it back when
  a swap leaves it out of the document or a `bz-for` / `bz-if` disposes it.
- The pickers read a typed date with ONE reader, `$bz.dates.typed`, in the
  page language's order. Five copies had drifted: `ui.week_picker` read
  `03/11/2026` the American way (the week of March 11th on a French page),
  the month and week pickers sent every keystroke to `on_change` instead
  of the date once the field was left, and `ui.calendar`'s next / previous
  month buttons computed in UTC — west of Greenwich, « next month » stayed
  on the same month.
- A disabled option of `ui.select` can no longer be picked from the
  keyboard: the arrows skip it, Enter never picks it, and « select all »
  leaves it out. The mouse already could not; the combobox already
  skipped them.
- The child of `app.run(reload=True)` leaves when its parent dies. A
  parent killed abruptly (a terminal closed, a `timeout`, a stopped
  preview) told it nothing, and it stayed: fourteen orphans in one day,
  holding the folders they were started in.

- A server state that a request reads and does not write pushes back its
  expiration. A tab whose clicks only read lost its `PageState` an hour
  after the last write, and the next click found the defaults. A
  `Backend.merge` with nothing to write and a `ttl` now renews the
  expiration of a row that exists, and creates none.

- A boosted link into a page that does not live in the current shell — a
  page without a layout (a full-screen view), or one of another layout
  chain — loads that page whole (`HX-Redirect`). It used to be rendered
  whole and swapped into the old outlet, under the shell it meant to
  leave.

- One colour of the theme now shows as one colour. The text step of a
  colour keeps as much of it as stays readable, per colour and per mode,
  starting from the colour itself (it was always 55 % of it, mixed with
  the text): an outline's label is the colour of its border wherever the
  colour reads. A toggle group's selection and a tree's selection bar are
  the solid fill, like every other selection; an outline badge's border is
  the colour itself, like a button's; no theme lays an opacity on a step
  any more. The default palette gives `primary` and `secondary` a dark
  value that reads on a dark page (the plum measured 1.86:1); an app that
  sets an accent in light only keeps it in dark.

- A tooltip's colour paints its panel only: its root no longer carries the
  colour bridge, which reached the trigger it wraps — a selected toggle
  button with a tooltip filled in the tooltip's near-black instead of its
  group's colour.

- A panel projected under `<body>` (popover, dropdown, select, combobox,
  tooltip) now keeps what its place gave it: a link in an open popover navigates
  inside the page like any link (it reloaded the whole document — it had
  left the page container's `hx-boost`), and a `name=` field in a popover
  inside `ui.form` leaves with the form's submit (it was dropped, silently).

- A card with `on_click=` is now a button to the keyboard and to a screen
  reader: `role="button"`, a place in the Tab order, Enter and Space click
  it, and its focus shows. It used to be reachable by a mouse only.

- A change inside an open overlay's panel (a box ticked in a popover) no
  longer ships the whole overlay, nor makes its panel blink: the ids of a
  teleported panel are patch targets, and when its content does change
  the live panel is morphed in place, keeping its position. Ticking a
  calendar: 73 KB → 1.8 KB, no blink.
- A menu opened from a popover (a `ui.dropdown` in its panel) no longer
  closes the popover when one of its items is picked: a click in a panel
  projected from inside another overlay counts as inside it, at any
  depth. A click truly outside still closes both.
- A popover, tooltip, select or date picker that fits on neither its
  side nor the opposite one no longer leaves the screen: it tries the two
  other sides, and is clamped on both axes. Seen on a panel set to
  the right of a card in the last column of a narrow window.

Found by an agent that built the comparison's helpdesk from the public
docs alone:

- `@download("/attachments/{aid}")` passes the path parameters to the
  function, typed by its annotations (a value that does not convert is a
  404), and `filename=` may name them. A parameter missing on either side
  raises at decoration, not as a 500 at the first click.
- In a menu, only the most specific matching entry is lit: `/tickets` and
  `/tickets/mine` were both lit on `/tickets/mine`.
- A sidebar entry's accessible name includes its badge ("My tickets 666");
  a bound badge keeps it in step.
- A `render=` callback that builds components and returns `None` raises,
  instead of rendering an empty cell.
- `ui.dropdown_item("Sign out")` takes its label positionally, like
  `ui.button`.
- A checkbox, a switch or a radio takes the click on its real input:
  Playwright's `check()` works.
- `ui.file_upload`'s refusals ("exceeds 5 MB", "Only one file
  allowed."…) are framework texts, in the app's language.
- `bretzel check --deep` and `bretzel dev` find an app that is not
  installed (a uv virtual project), as the ASGI servers do.
- `bretzel check` no longer reports an `hx-trigger` set on a component
  that declares a handler as a hand-written request.
- `python -m bretzel.render.vendor --help` prints its help instead of
  downloading.

Found while rebuilding a teacher's calendar:

- A `key=` holding a `:` or a `.` (`"slot-10:2026-11-16"`) no longer stops
  its `@refreshable` zone from redrawing: the id it produces stays
  selectable, and two keys never merge into one id.
- A date typed by hand in `ui.date_picker` and `ui.date_range_picker` is
  read in the page's language order: on a French page "02/07/2027" is
  2 July, not 7 February, and "13/07/2027" is no longer erased.
- `ui.radio_group(direction=…)` refuses an unknown value and names the
  accepted ones, instead of rendering an empty class.
- Dialog, drawer and popover panels are painted `surface`, not
  `interface`: the fields they hold no longer blend into them.
- A dialog rendered already open (`open=True` in a zone) fades in, like
  one opened from a closed state.
- `ui.toggle_button(tooltip=…)` shows the framework's tooltip, like every
  other component, instead of the browser's `title` bubble; an icon-only
  button is named by it.
- A date or time typed in `ui.date_picker`, `ui.date_range_picker` or
  `ui.time_picker` reaches `on_change=` once, normalised (`2026-02-11`,
  `09:30`), not keystroke by keystroke as typed ("1", "11", "11/0"…).

### Security

- A logout revokes, server-side, the session it leaves, and so does the
  rotation at login. The auth cookie is signed for its session and opens
  nothing in another one; `SessionMiddleware` records a revoked session in
  the state backend for a session's lifetime and replaces it with a fresh
  one. A copy of the cookies taken before logout (a shared computer) kept
  the account and its session state open for thirty days. Existing logins
  are asked to sign in again once. A `user_id` holding a `:` now signs in:
  the cookie was cut at the first one and refused in silence. One state
  backend read per request that carries a session.
- A user-scoped broadcast with no user is not sent: it would have reached
  every session.
- A `PageState` belongs to the session that rendered the page: its rows
  and its witness are keyed by the session and the page id. Keyed by the
  page id alone, they were readable and writable by any session presenting
  that id, which sits in the page's HTML.
- `bretzel check` has a 22nd rule, `interpolated-handler-script`: an
  `on_*=` JavaScript handler built from a value (f-string, `+`,
  `.format()`) that is not a literal, `json.dumps(…)`, `int(…)`, a module
  constant, a framework path or a client-state action. `on_click="…"` stays
  JavaScript by design; pasting `eleve.nom` into it made the name code (a
  quote broke the button, a crafted name ran). The hint gives the fix:
  `f"alert('Bonjour ' + {json.dumps(eleve.nom)})"`.
- `ui.tooltip(disabled=…)` no longer takes a string as client code: it
  takes a `bool`, a binding, or a `ClientExpression` —
  `disabled=ClientExpression("window.innerWidth < 600")`. It was the last
  prop where a string was code; a string now raises with that remedy.
  `on_click="…"` keeps its JavaScript strings, by design.
- A dev-mode app answers only the names it is reached by, like Django's
  `ALLOWED_HOSTS`: with nothing declared, `localhost`, `*.localhost`,
  `127.0.0.1`, `[::1]` and `testserver`; `trusted_hosts=[…]` names others,
  in either mode. A dev server on a laptop answered a request addressed to
  any name, so a page from another site could read it (DNS rebinding). A
  refused request gets a 400 that says what to declare. In prod mode with
  nothing declared, every name is still answered (the proxy decides).
  The check is Bretzel's own `HostMiddleware`: Starlette's
  `TrustedHostMiddleware` cut `[::1]:8000` at the first colon.
- The session cookie carries its id signed: an id this server did not
  mint is replaced by a fresh one. A session minted by the request itself
  opens no SSE stream (a page always comes first). Unsigned, the cookie was
  whatever the client sent, and the eight-streams-per-session ceiling
  counted nothing: one script opened 300 streams by inventing a session on
  every request. Existing sessions are re-minted once after the upgrade.
- The zone cache answers a fingerprint for the session that was served it
  only (`ZoneMaps.scoped(session_id)`). A fingerprint is computable
  offline and the client presents it; with one cache for the whole app,
  an attacker learned whether another session's zone showed a guessed
  value (a patch came back, or the whole zone).
- A value given to a component never comes out as markup.
  `ui.calendar(weekday_names=…)` (and the date, range and week pickers
  built on it) pasted the names raw into HTML; `ui.heading(level=…)` built
  its tag from the value (`level="1><img onerror=…><h1"`), and now refuses
  anything but 1 to 6; the serializer refuses an element whose tag is not
  a name; the time picker's runtime pasted `hour_label=` / `minute_label=`
  raw into its buttons. The runtime has one escaper,
  `$bz.helpers.escapeHtml`, used by the calendar and the time picker.
- A form's token names the actions rendered under the form, and counts
  only when one of them is posted. It vouched for its fields on the whole
  page: the token of a search form holding a `role` select, joined to the
  POST of `save(form: Account)` whose form shows only `name`, wrote
  `role=admin`. A borrowed token now counts for nothing: the action
  reloads, nothing is written. `form_token` takes a required `action_id=`.
- After `auth.login()` or `auth.logout()`, the rest of the request reads
  and writes the NEW identity's state. The state registry kept the
  identity the request arrived with: a `SessionState` written in the login
  handler landed in the pre-login session (the one an attacker who planted
  a session cookie chose, so the rotation protected nothing), and a
  `UserState` raised `AuthRequiredError`.
- A `ClientState` key must be a name (letters, digits, `_`, not starting
  with a digit); any other is refused at construction. The key is written
  into the browser's code (`$bz.state.<Class>.<key>.<field>`): a dash or a
  leading digit broke the path silently, and a key built from a user's
  words (`Notes(key=folder)`) ran them. Build keys from ids:
  `Notes(key=f"task_{task_id}")`.
- A `javascript:` or `vbscript:` URL is never written where the browser
  follows or loads one (`href`, `src`, `action`, `formaction`…):
  `serialize_attrs` leaves the attribute out, and `bz-attr:` removes it
  when a client state sets one. `ui.link("Site", href=website)` with a
  website a user typed ran it on click, as did `ui.button(href=)`,
  `ui.icon_button(href=)` and `ui.card(href=)`. The scheme is read as the
  browser reads it (blanks and case dropped); `data:` and every other
  scheme are untouched.
- A urlencoded form holds at most 1 000 fields, the ceiling Starlette
  already puts on a multipart one. A single anonymous 32 MiB body of
  `a&a&…` was parsed on the event loop before any check: 25 s with the
  worker frozen, 1.3 GB at peak.
- A file part declared `filename=""` is held to its field's limits. It
  was taken out of every check (`accept`, `max_bytes`, `max_files`) and
  reached the handler: 20 MiB of `.exe` in an image field. The empty part
  a browser sends for "no file chosen" is still ignored; a non-empty part
  without a name is refused.
- The default error page escapes its title and message. `abort(404,
  f"No customer {cid}")` pasted the detail raw, so a request for
  `/customers/<img src=x onerror=…>` ran its script.
- A string passed to a component is data, never client code. A heuristic
  sent any string that "looked like" JS (`f(`, `||`, `==`, `$el`…) out as
  `bz-attr:<prop>`, compiled by the runtime: `ui.avatar(name="0||alert(1)")`,
  an image's `alt`, a select's `value`, a placeholder or a dialog's title
  ran a user's script in every browser that showed it. Client code is a
  `ClientBinding` / `ClientExpression`, or a `bz-attr:<prop>` written by
  hand (`**{"bz-attr:placeholder": "a && b"}`). `Dropdown` and `Popover`
  also pasted `position` / `align` between quotes of their `bz-effect`
  unescaped.
- The JSON inside `<bz-envelope>` and `<bz-patch>` writes `<`, `>` and `&`
  as JSON escapes. Both are ordinary elements, so a `ClientState` field or
  a notification holding `<img src=x onerror=…>` opened a real tag and ran
  its script; an `&amp;` also came back as `&`. Only `</` was defused.
- `/_bretzel/icons` answers only the icon component's request,
  `/<prefix>.json?icons=a,b`, each word in Iconify's grammar; anything else
  is a 404. The public route relayed any path and query: its prefix,
  joined as it came, read any `.json` of the disk (`..%2F`, `..\`, `C:/`)
  and, on Windows, opened an SMB connection to the host a `\\host\share`
  named; each invented query left a file in the cache; and its upstream
  call ran on the event loop, so one slow answer froze the worker. The
  call now runs on a thread, and the cache keeps icons, one file per set
  (`.bretzel/vendor/icons/<prefix>.json`): the old per-request files are
  no longer read and can be deleted.
- An action's signature is bound to the session it was rendered for, and so
  is the datatable's "Export CSV" link. A captured request, or an export
  link pasted into a ticket, no longer works in any other session — the
  export route does not pass through the page's access control. A login or
  logout rotates the session, so a page rendered before it reloads on its
  next action, as it already did for its CSRF token. The form token that
  lists a form's writable fields is bound the same way. `sign_action`,
  `verify_action`, `fields_token`, `form_token` and `idempotency_key` take a
  required `session_id=`.
- A real-time signal crossing Redis carries its filters as a JSON array.
  They were joined by tab characters, and two of them come from the client
  (the `X-Bretzel-Tab` header, the session cookie): a forged tab id shifted
  the fields on the other side, dropping the session filter and choosing
  the event. Workers of the previous release read the new filtered signals
  as unknown names until they are replaced — a rolling deployment misses
  a few refreshes, nothing else.
- An action that raises a `BretzelError` answers its message only with
  `expose_errors` — the rule a page already followed. In production the
  client reads "The action failed." and the message goes to the log.
- An OIDC door fills `OAuthProfile.email` only when the provider vouches
  for it (`email_verified`). A door that admits a domain no longer admits
  whoever typed that address at a provider that does not check. The claim
  stays in `profile.raw`.
- A `UserState` broadcast reaches only the tabs of its own user, on any of
  their devices: every SSE stream is opened in the name of its user. Until
  now every subscribed visitor learned WHEN another user acted.
- A weak `secret_key` in production — a `change-me` placeholder, under 32
  characters, or fewer than 10 distinct characters — is logged at startup
  with the command that generates one. A warning, not a refusal.
- A `@download` takes its type from the name its decorator DECLARES, not
  the one requested (`/files/x.html` no longer serves HTML), and its
  `Content-Disposition` — the datatable export's too — can no longer be
  broken out of by a quote in the name: the exact name rides encoded in
  `filename*`.

- A CSV export (`ui.datatable`'s, or a `@download` returning a `list[dict]`)
  no longer lets a cell run as a formula: a text cell that opens with `=`,
  `+`, `-`, `@`, a tab or a carriage return gets a leading `'`, which a
  spreadsheet shows as text (OWASP's rule). Numbers — the value's own type,
  or a signed plain number written as text — pass as they are.

- `ui.file_upload`'s `accept`, `max_size_mb`, `max_files` and `multiple` are
  enforced on the server too, in form mode: the enclosing `ui.form` signs
  them into its `_bz_fields` token, and the action answers 400 before the
  handler runs when a field gets more, bigger or other files than it
  accepts. A file is taken only into a field the form declares — dropping
  the token or naming another field is refused. Until now these limits
  lived only in the browser. The `upload_url=` mode posts to the app's own
  route, which keeps checking its uploads itself.

- `redirect()`, `redirect_response()` and `push_url()` accept only a path of
  this site — one leading `/`, not `//` nor `/\`, no control character.
  Until now they refused only CR / LF / NUL, so `redirect(next)` with a
  `?next=javascript:…` ran script in the app's origin (htmx executes
  `HX-Redirect`), and `//host` sent users elsewhere. **Breaking**: a
  redirect to another site now raises `ValueError`.

- `/_bretzel/refetch` serves a `@refreshable(broadcast=…)` zone only to the
  session it was rendered for: its `data-bz-subscribe-url` carries a
  signature tied to that session, and any other request gets a 403 `reload`.
  Until now any client that could spell the URL — module names are public —
  got the zone, without passing through the access checks of its page.

- A handler that takes a state (`def save(form: Account)`) is hydrated only
  with the fields the page rendered for that request. Until now it took
  every declared field present in the POST, so a form showing `name` let a
  client also write `role=admin`. A control signs its own `name` into its
  action, and `ui.form` adds a hidden `_bz_fields` input with the signed
  list of the controls it renders. A field outside both is not written and
  is logged once; a page rendered before this release asks to reload when
  it posts fields. A `<form>` written by hand carries no list: use
  `ui.form`, or read its fields as handler parameters.

## [0.1.0a4] - 2026-10-25

### Added

- A control whose action is still unanswered after 200 ms shows it is busy,
  with nothing to write: a button keeps its width and shows a spinner, a text
  field shows one at its end, a checkbox or a switch pulses, anything else
  dims — and a zone the runtime asks again (another tab's change) dims while
  it comes. A faster answer shows nothing. The element carries `aria-busy`.
  `loading=False` on a component turns it off for it and everything inside;
  a button with `loading=True` or `loading=ui.pending()` keeps its own
  spinner.
- `refresh(zone, rows=[key, …])` refreshes only those rows of the zone's
  keyed `ui.table`: the table renders and ships them alone, and a row that
  left the list is removed. The other tabs of a broadcast zone refetch
  those rows only. A new row asked for, a row that left and a new order
  ride a list patch on the table's body; a new row not asked for, an
  empty list or an unknown client copy ships the zone whole, and a whole
  refresh in the same action wins.
- In debug mode, every action or refetch response carries a
  `Server-Timing` header with each zone's render time, shown by the
  browser's DevTools next to the request.

### Changed

- A parent whose list of children changed — one more, one less, a new
  order — no longer ships whole: the zone diff compares the two lists and
  sends a list patch (keep this child, morph that one, insert this one),
  whether the children have an `id` or are found by position. The kept
  children keep their element, so their state and listeners stay. Removing
  a table in a layout editor: 32 KB → 0.4 KB; posing one: 1.7 KB.
  Drag and drop keeps working: a card the browser moved already is found
  by its `id`, wherever it is. `refresh(zone, rows=[…])` rides the same
  list patch: a new row or a new order no longer ships the zone whole. A
  keyed `ui.table`'s `<tbody>` carries an `id` (`<table id>__body`).
- A changed element with no `id` is sent alone too, found by its position
  under its nearest identified ancestor (the runtime checks the shape of
  each level before morphing, and ships the zone whole if the page moved).
  One status change on the comparison helpdesk: 8.9 → 3.9 KB gzipped — the
  ticket panel, with no ids inside, used to go whole.
- Building a component is cheaper: the bucket of each keyword, the
  client-expression check of a string, the props' defaults, a theme
  table's legal steps and a component's resolved theme are computed once
  instead of for every component. A 50-row table zone renders about 7 %
  faster.
- A refreshed zone sends only the elements that changed, each morphed in
  place by its `id`, instead of the whole zone: one status change on the
  comparison helpdesk went from 18.6 KB to 6.3 KB gzipped. A fingerprint the
  server does not know ships the zone whole, as before. An unchanged zone
  containing a button is also recognised as unchanged again: its render
  second made it look changed one second later.

### Fixed

- Another tab now sees a change whose action renders slowly: the "this
  state changed" signal to the other tabs went out before the action had
  rendered and committed, so a tab that asked again within that time read
  the old value and stayed on it. The signals now wait for the commit.
- A client expression on a navigation item's `active=` (`ui.sidebar_item`,
  `ui.navbar_item`, `ui.bottom_bar_item`) now drives its active state and
  `aria-current`, as a state binding does. It used to go out as a bare
  `bz-attr:active` that nothing read: the item never lit up.
- A control follows a value the server changed, even when the app passes
  a computed value (filters read from the URL, `int(state.x)`,
  `state.a or state.b`, a comparison): "Clear filters" left the toggles
  pressed, "Clear selection" left the boxes ticked. The rule is now
  explicit — the server wins when the value it renders has changed since
  its last render; a local choice the server did not touch survives an
  unrelated refresh, and the field being typed into never moves.
- An icon no longer pushes its label sideways when it scrolls into view:
  the icon web component's lazy mode is turned off when the page boots, so
  every icon — a component's, an app's, raw markup — is drawn at once, and
  keeps a 1em box until drawn. Off screen, it left icons empty (zero wide),
  and re-emptied them when scrolled away.
- A full page draws its icons while it parses, with the text beside them:
  each icon of the shipped Lucide set carries its glyph in a declarative
  shadow root, and the component, once its deferred script runs, draws it
  again from data the page hands over — no request, no empty frame. Before,
  the first frames showed the text one icon to the left, then the icon
  pushed it. Until the component registers, an icon also keeps its 1em box
  (it was an inline element, which ignores a minimum width).

### Removed

- `bretzel check`'s `state-lost-by-a-cast` rule: it worked around the
  behaviour fixed above, and its warning ("will not re-adopt after a
  refresh") is no longer true.

## [0.1.0a3] - 2026-10-23

### Added

- `Bretzel(api_docs=True)` publishes the app's JSON API: `/openapi.json` and a
  Swagger UI page at `/docs`. The schema lists only the routes the app declares
  on `app.fastapi`, and declares the bearer scheme, so "Authorize" takes an API
  key and "Try it out" sends it. Under `csp=`, the page carries its own policy.
  Off by default.
- `auth.session_key()` lets another program act in the current browser session:
  a request sending it as `Authorization: Bearer` reads and writes that
  session's `SessionState`, and the session's open windows follow. It carries
  the session, not the signed-in user.
- The Kanban example has an API: list, create and move cards, tried at `/docs`.
  The banner's API button shows a ready `curl` whose card lands on the
  visitor's own board, live.
- The package ships a PEP 561 `py.typed` marker: type checkers now read
  Bretzel's annotations in your project. Thanks to @sarel-myburgh (#5).
- `bretzel --version`. Thanks to @Muhtasim-Munif-Fahim (#14).
- htmx, idiomorph, the iconify component and the Lucide icon set (the default
  `ui.icon` set) ship inside the package: a production page loads nothing
  from a third-party host, with no command to run first. Licenses are in
  `bretzel/render/_vendor/THIRD_PARTY_LICENSES.md`.

### Changed

- The default scale is Tailwind's again: a 4 px spacing step (40 px
  controls at the default size) and text at 12 / 14 / 16 / 18 / 20 / 24 px.
  The denser 3 px / 14 px scale made control labels sit 1.6 px above centre
  (a fractional line height) and read cramped next to other frameworks; an
  app that wants it writes `Theme(spacing="0.1875rem", text={…})`.
- Corners are slightly squarer by default: 10 px for boxes (cards, panels,
  dialogs), 8 px for fields and buttons, 4 px for small marks (checkboxes,
  badges). Switches, radios and progress bars stay round.

- An app can serve a JSON API next to its pages: a `POST`, `PUT`, `PATCH` or
  `DELETE` carrying `Authorization: Bearer <token>` is no longer subject to the
  CSRF check, so another program can call a route declared on `app.fastapi`.
  The token is checked by the app's `@auth.source`. The origin check still
  applies (a program sends no `Origin`); requests without a bearer token,
  including `Basic` credentials, are checked as before.
- A `broadcast=[State]` signal for a `SessionState` now reaches only the tabs
  of the session that changed it; other sessions are no longer asked to
  refetch their own, unchanged zone. `AppState` and the other scopes still
  reach every subscribed session.
- Python 3.14 is tested in CI and declared in the package metadata.
- `ui.input(type=...)` refusing a native picker type now names the shipped
  component (`ui.date_picker`, `ui.week_picker`, …) instead of "coming soon".
- `bretzel new` creates a project that depends on `bretzel[css]`, so it serves
  a stylesheet compiled once in production instead of compiling it in the
  browser.
- `ui.form` leaves validation to the server (`novalidate`): an invalid
  `type="email"` no longer cancels the submit in silence, the state's messages
  show instead. `attrs={"novalidate": False}` restores the browser's check.
- In dev, a handler parameter that no submitted field fills is reported once
  (`set_search(q): no field named 'q'…`): it used to run on its default with
  no message, typically after a `str()` cast dropped an input's `name=`.
- Rendering is faster: a component at its default size or variant no longer
  resolves its theme to check it (a 50-row table's update: 122 → 101 ms).

### Fixed

- A multi-select re-rendered by its own `on_change` keeps showing its pills.
  The morph recycled the first pill's node into the placeholder, and the
  pills stayed hidden while the server held the value.
- A checkbox, radio or switch without a label sits on the middle of its line;
  in a table cell it stood 3 px above the row's centre. Its border is also
  easier to see in light mode.
- A multi-select with several picks stays on one line and reads
  "Alice Martin +3": its pills wrapped and spilled out of the field.
- An `overlay` sidebar closes when one of its links is followed; it stayed
  open over the new page on a phone.
- Switching between light and dark is instant. Each component's colour
  transition ran on the switch too, and the page repainted in a staggered
  wave.

- `pip install 'bretzel[css]'` works: the extra required `tailwindcss`, a
  placeholder name on PyPI; it now installs `tailwindcss-bin`, the Tailwind
  standalone CLI as wheels.
- A `ui.form_field` label names its control: screen readers and
  `get_by_label` find the input, select or combobox (`aria-labelledby` on the
  focusable element). Its `for=` pointed at an id no control carried. The
  `required=True` asterisk sits next to the label, not inside its text.
- `ui.select` and `ui.combobox` carry `aria-describedby` / `aria-invalid` on
  their focusable element, not on the layout wrapper.
- A drag that crosses the threshold and drops in a single pointer move (a
  quick flick) now moves the card; it used to drop in the origin zone.
- A page using `ui.viewport` no longer leaves `<body>` 0 px tall.
- The DOM ids of a loop over strings or tuples are the same in every process:
  they were derived from Python's per-process salted `hash()`, so they changed
  at each restart and between workers, and a partial from one worker no longer
  merged onto a page rendered by another.
- A route that is neither an action nor a page (a route declared on
  `app.fastapi`, a `@download`, a zone refetch) now reads the stored typed
  state and saves what it writes. It used to read the defaults and lose its
  writes, silently. A write method (POST, PUT, PATCH, DELETE) also notifies the
  open windows of a changed `broadcast=` state, as an action does. A 4xx or 5xx
  response keeps nothing the route wrote, and an `@error_page` no longer saves
  the writes of the code that failed before it.
- `ui.tabs` can be used from the keyboard: arrow keys, Home and End move the
  focus and the selection, skipping disabled tabs, and each tab is linked to
  its panel (`aria-controls` / `aria-labelledby`).
- The compiled-CSS cache in `.bretzel/css/` no longer grows without bound: it
  prunes orphaned pointers and abandoned scratch files, and a failed
  compilation leaves nothing behind.
- The Kanban example's windows follow each other again: the board stays one
  per visitor, and two tabs of the same browser share it live.
- The vendor download message is in English.
- The language cookie set by `Language.set` follows the same transport rule as
  the session cookies: `Secure` over https, `secure_cookies=` behind a
  TLS-terminating proxy. Thanks to @sarel-myburgh (#6).
- The screen cookie (`bz_screen`) follows the transport too: `Secure` on
  https pages, still usable over http (#9). Thanks to @sricharanreddycheruku
  (#11).

### Removed

- Three unused mark SVGs (1.5 MB) are no longer shipped in the wheel.
- The unused `docs` extra (mkdocs). Thanks to @Muhtasim-Munif-Fahim (#13).

## [0.1.0a2] - 2026-09-29

### Added

- A public component gallery, `examples/showcase` (live at
  <https://ui.bretzel-py.dev>): one page per component with realistic uses and
  their code, eight ready-made identities and a theme studio that exports the
  `Theme(...)` to paste.
- `ui.icon_button(href=…, external=…)` renders a link, like `ui.button`.
- Charts fill their container by default; `width=` is now a maximum.

### Changed

- Frame widths (sidebar, drawer, notification stack) are written in `rem`: they
  no longer shrink with the control density.
- The sidebar's rows sit closer, its groups further apart; its focus ring is
  drawn inside the row.
- Calendar weekday headers use one letter (the full name is in `title`) so they
  fit at every size and density.
- The chart series palette starts with the brand pair (`primary`, `secondary`).
- A link attribute (`href`, `target`, `rel`, `download`) passed to a component
  that does not render a link now raises instead of rendering inert HTML.

- User-facing API, CLI output, diagnostics and error pages are now in English.
- Public documentation entry points, the core documentation path and the
  application map guide are translated to English.

### Fixed

- `Bretzel(description=…)` is now the `<meta name="description">` of every page
  that declares none, as the configuration documented; it was never rendered.
- The package metadata points to the website, documentation, component gallery
  and issue tracker instead of the repository README.
- The README quickstart and the playground theme defaults.
- Test collection on a clean CI environment for every supported Python.
- The atelier example initializes its schema before importing its features.
- A form's whole-instance validators see the submission as one batch: two
  identical passwords were reported different after a previous mismatch.
- A refused submission with no other change now re-renders the form, so its
  messages appear (the action answered `204` before).
- An unbound, unnamed `ui.radio_group` gives its radios a common name, so they
  exclude each other again.
- A handler parameter annotated `int`, `bool`… receives that type.
- A client expression with quotes in `ui.icon(name=…)` no longer breaks the
  page's runtime scan.
- A dismissed badge inside a refreshed loop reappears when the server renders
  it again.
- The switch thumb is centred at any density; table headers follow their
  column's alignment; a carousel showing several cards no longer overflows;
  `ui.file_upload(variant="button")` no longer stretches; `ui.title` follows a
  zone refreshed by an action.

## [0.1.0a1] - 2026-09-15

First public alpha.

### Added

- Server-Driven UI: Python owns routes, typed state, actions and rendering;
  the browser applies partial updates.
- Typed state in four server scopes (`PageState`, `SessionState`,
  `UserState`, `AppState`) and one client scope (`ClientState`).
- 100+ UI components: inputs, actions, feedback, navigation, overlays,
  layout, data tables and server-rendered charts.
- A small in-house browser runtime — no application JavaScript and no npm
  pipeline in production.
- FastAPI/ASGI integration, signed actions, SSE realtime broadcast and
  drag-and-drop.
- Authentication primitives: signed session cookie, identity sources and
  OAuth/OIDC doors.
- Tailwind CSS v4 theming, compiled with the standalone binary in production.
- CLI: `bretzel new`, `bretzel dev`, `bretzel describe` and `bretzel check`.

[Unreleased]: https://github.com/JeanHoccart/bretzel/compare/v0.1.0a7...HEAD
[0.1.0a7]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a7
[0.1.0a6]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a6
[0.1.0a5]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a5
[0.1.0a4]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a4
[0.1.0a3]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a3
[0.1.0a2]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a2
[0.1.0a1]: https://github.com/JeanHoccart/bretzel/releases/tag/v0.1.0a1
