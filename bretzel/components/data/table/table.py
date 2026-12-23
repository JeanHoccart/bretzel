"""``Table`` — simple data table with custom cell renderers.

Usage ::

    columns = [
        ui.column("title",    label="Title"),
        ui.column("status",   label="Status",
                  render=lambda v, row: ui.badge(v, color="success")),
        ui.column("assignee", label="Assignee", align="center",
                  render=lambda v, row: ui.avatar(initials=v)),
        ui.column("",         label="",
                  render=lambda v, row: build_actions_dropdown(row)),
    ]

    ui.table(columns=columns, rows=issues)

Each ``rows`` entry is either a dict (looked up by ``column.key``)
or an object whose attributes match the column keys.

The ``render`` callback receives ``(cell_value, row)`` and returns
anything :class:`Component.adopt_slot` can normalise — a Component
instance, a Node, or a plain string. Use it to drop badges, avatars,
buttons, links, dropdowns into cells without escaping HTML.

**Clickable rows.** Pass ``on_item_click=handler`` (a module-level
function) and the table wires every body row as a server action : the
handler receives the row's *key* (``row_key`` column, or the row's
``id``/``pk`` by default). Clicks that land on an interactive child
(a button, link, the actions dropdown, a form control…) do NOT fire the
row click — only the "empty" parts of the row do. Rows become keyboard
operable (``role="button"`` + ``tabindex`` + Enter/Space).

**Rows that lead to a page.** ``row_href=lambda row: f"/contacts/{row['id']}"``
says where a row goes: a click opens it, Ctrl/⌘+click, Shift+click or a
middle click open it in a new tab — the list stays. With ``on_item_click``
as well, a plain click runs the action and the modified clicks still open
the address. Text in the row stays selectable: a drag selects, it does
not navigate.

**Empty state.** When ``rows`` is empty the table renders a
:class:`~bretzel.components.feedback.empty_state.EmptyState` automatically
(``empty_text`` / ``empty_icon`` / ``empty_description``, or a full
``empty=callable`` escape hatch) — no hand-rolled placeholder.

**Identity & refresh.** Rows iterate through :func:`ui.each`, so each
row (and the components inside its cells — badges, dropdowns) gets a
stable key derived from ``row_key`` / ``id``. A ``@refreshable`` table
that re-sorts or paginates therefore reconciles cleanly under idiomorph
instead of tearing rows down.

**Rows taken back.** When a redraw finds a keyed row whose value, columns
and read state did not move since its last render in this session, the
row is taken back instead of rebuilt (``render/row_memo.py``). So a
``render=`` depends on the cell, the row and the state it reads, nothing
else: what it reads elsewhere (the time, a query, a global) goes in the
row. In dev the row is rebuilt and compared, and a difference raises
``RowMismatchError``, naming the row.

For sort / filter / pagination, compose with the navigation tier
(``ui.pagination``, with the SAME ``color=``) and per-column header
buttons that call server handlers. The simple Table doesn't bake those
in — it stays a display primitive ; the heavier ``Datatable`` is the
place for inline behaviour.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from functools import partial
from typing import Any, ClassVar

from bretzel.components.base import (
    Component,
    ComponentUsageError,
    call_render,
    coerce_children,
    reactive_prop,
    reject_component,
)
from bretzel.components.base.container import HIDDEN_BELOW
from bretzel.components.base.events import item_action_attrs
from bretzel.components.base.field_wiring import activate_keydown
from bretzel.components.data.table.theme import TABLE_THEME
from bretzel.components.feedback.empty_state import EmptyState
from bretzel.components.meta.iteration.each import each
from bretzel.core.tree import Element, Node
from bretzel.core.tree import TextNode as TextNode
from bretzel.render import text
from bretzel.render.context import current_context
from bretzel.render.iteration import (
    current_iteration_key,
    key_segment,
)
from bretzel.render.row_memo import columns_print, print_of, row_cells

# A row click is suppressed when it lands on an interactive descendant —
# the actions dropdown, a link, a button, a form control. HTMX evaluates
# this filter against the triggering ``event`` (``hx-trigger="click[…]"``)
# so only "blank" parts of the row drive the row action.
#
# ⚠️ The filter must contain NO commas (HTMX splits ``hx-trigger`` on
# commas into separate triggers) and NO ``]`` (HTMX matches the filter's
# closing bracket greedily). So instead of one ``closest('a,button,…')``
# we AND together single-tag ``closest()`` calls — same effect, parser-safe.
_ROW_INTERACTIVE_TAGS = (
    "button", "a", "input", "select", "textarea", "label",
)
_ROW_CLICK_GUARD = " && ".join(
    f"!event.target.closest('{tag}')" for tag in _ROW_INTERACTIVE_TAGS
)

# Keyboard activation for a focusable clickable row : Enter / Space fire
# a synthetic click (caught by the row's own ``hx-trigger="click[…]"``).
# The target guard + the three key names live in
# ``base/field_wiring.activate_keydown`` — Table was the only one of the three
# sites to carry the guard, and the only one to ignore the legacy
# ``Spacebar``.
_ROW_CLICK_KEYDOWN = activate_keydown("$el.click();")


# ───────────────────────────────────────────────────────────────────────────
# Column descriptor
# ───────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Column:
    """Describes one column of a :class:`Table` or :class:`Datatable`.

    - ``key`` is the lookup name on each row : ``row[key]`` for dict
      rows, ``getattr(row, key)`` for object rows.
    - ``label`` is the header text. Empty string to skip the header
      label (useful for action columns).
    - ``align`` picks ``left`` / ``center`` / ``right`` — applied to
      both the header and the cells of this column.
    - ``width`` is an arbitrary CSS width (``"8rem"``, ``"10%"``,
      ``"120px"``) set inline on the matching ``<col>``. With the default
      automatic table layout, content can make the column wider; this is
      a preferred width, not a maximum.
    - ``render`` is an optional callback ``(value, row) -> Any`` that
      returns a Component / Node / string to render in the cell. When
      omitted the raw value is shown via ``str()``.
    - ``hide_below`` hides the column — header and cells — when the
      table has less room than that many px: a column that gives way when
      a panel opens beside the list, or on a phone. Decided in the browser
      (a container query on the table), so no state is read for it and no
      request redraws the table. One of the widths of
      ``base/container.HIDDEN_BELOW`` (240 … 1536).
    - ``sortable`` turns the header into a sort control.
    - ``filter`` adds a per-value narrowing popover : ``True`` derives
      the tick-list from the rows (list tier only — with a ``rows=``
      callable the component holds none and says so), a sequence states
      it explicitly.

    **Only :class:`Datatable` honours either** — a plain :class:`Table`
    has nowhere to put the controls and rejects the column outright
    rather than dropping the flags silently.

    One descriptor serves both tables on purpose : moving a display
    table to a Datatable is adding ``sortable=True`` or ``filter=``, not
    rewriting the column list. Both flags are Datatable-only and both are
    rejected here — cf. ``_reject_datatable_columns``.
    """

    key: str
    label: str = ""
    align: str = "left"
    width: str | None = None
    render: Callable[[Any, Any], Any] | None = field(default=None)
    sortable: bool = False
    filter: bool | tuple[str, ...] = False
    hide_below: int | None = None

    def __post_init__(self) -> None:
        if self.hide_below is not None and self.hide_below not in HIDDEN_BELOW:
            raise ComponentUsageError(
                f"ui.column({self.key!r}, hide_below={self.hide_below!r}): not a width "
                f"Bretzel hides at. Known widths (px): {', '.join(map(str, HIDDEN_BELOW))}."
            )
        reject_component(
            self.label,
            owner="ui.column",
            prop="label",
            because=(
                "the header text also travels where only a string can: "
                "the CSV export's header row, a Datatable's sort button "
                "and its filter trigger (``Name · 2/5``)."
            ),
            instead=(
                "For markup in a header, that is "
                "``ui.table(head_render=lambda col: ...)``."
            ),
        )




# Convenience factory exposed as ``ui.column(...)`` so user code
# doesn't need a separate import.
def column(
    key: str,
    *,
    label: str = "",
    align: str = "left",
    width: str | None = None,
    render: Callable[[Any, Any], Any] | None = None,
    sortable: bool = False,
    filter: bool | Sequence[str] = False,
    hide_below: int | None = None,
) -> Column:
    """One column of a ``ui.table`` or a ``ui.datatable``: the value it
    shows, its header and how its cells are drawn.

    An **empty** ``key`` makes an action column — a delete button, a
    menu: ``ui.column("", render=delete_cell)``. Its ``render`` receives
    ``None`` and the whole row (``row["id"]``), and the CSV export leaves
    it out. A real key there exports that key's values under an empty
    header.

    Args:
        key: The name read on each row: ``row[key]`` for a dict,
            ``row.key`` for an object. Empty for an action column.
        label: The header text, a plain string. Empty leaves the header
            cell blank.
        align: Where the header and the cells sit: ``left``, ``center``
            or ``right``.
        width: A preferred CSS width, such as ``"8rem"``, ``"10%"`` or
            ``"120px"``; wider content can still widen the column.
        render: A function ``(value, row)`` returning what the cell shows:
            a component, a string or ``None``. Without it, the value is
            shown as text.
        sortable: Turns the header into a sort button. Only a
            ``ui.datatable`` takes it; a ``ui.table`` refuses the column.
        filter: Adds a filter of ticked values to a ``ui.datatable``'s
            toolbar: ``True`` lists the values found in the rows, a list
            of strings names them.
        hide_below: Hides the column when the table is narrower than this
            many px, on a phone or beside an open panel: ``240``, ``320``,
            ``400``, ``480``, ``560``, ``640``, ``768``, ``896``,
            ``1024``, ``1280`` or ``1536``.
    """
    return Column(
        key=key, label=label, align=align, width=width, render=render,
        sortable=sortable,
        # Frozen + slots : the domain has to be hashable like the rest.
        filter=tuple(filter) if isinstance(filter, (list, tuple)) else filter,
        hide_below=hide_below,
    )


def read_cell(row: Any, key: str) -> Any:
    """Look up ``key`` on ``row`` — the one row-access rule.

    ``row`` can be a dict, a dataclass-like object, or anything with
    attribute access. Dict lookup wins when both a key and an attribute
    exist. An empty ``key`` (action columns) reads as ``None``.

    Module-level rather than a Table method because Datatable's query
    pipeline sorts and searches the same rows before Table ever sees
    them — two readers, one rule.
    """
    if not key:
        return None
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


# ───────────────────────────────────────────────────────────────────────────
# Table component
# ───────────────────────────────────────────────────────────────────────────


class Table(Component):
    """A table of rows under a header row, with any component in its cells.

    Args:
        columns: The columns, each built with ``ui.column(...)``.
        rows: The rows: dicts, or objects whose attributes are the
            columns' keys.
        row_key: The column name, or a function of the row, that gives
            each row its identity. Without it, the row's ``id`` or ``pk``
            is used.
        on_item_click: What runs when a row is clicked outside its
            buttons and links: a Python function on the server receives
            the row's key, a client action reads it as
            ``$event.detail.key``.
        row_href: A function giving each row's address: a click opens it,
            a Ctrl/⌘ or middle click opens it in a new tab.
        empty_text: The title shown when there are no rows. Without it,
            "No data." in the page's language.
        empty_icon: The icon shown when there are no rows, an icon name
            or a component.
        empty_description: A line of text under the empty title.
        empty: A function with no argument whose result replaces the
            whole empty state.
        head_render: A function receiving each ``Column`` and returning
            what its header cell shows, in place of the label.
    """

    THEME: ClassVar[dict[str, Any]] = TABLE_THEME
    THEME_KEY: ClassVar[str] = "table"
    #: The event is DECLARED, and it is not metadata.
    #:
    #: Undeclared, `on_item_click=` would accept only a callable: the
    #: "client expression string" shape, which every framework `on_*`
    #: accepts, would raise a `TypeError` surfaced bare from
    #: `functools.partial`, naming neither the component nor the prop.
    #:
    #: The routing stays MANUAL — the base layer sets a declared event's
    #: `hx-post` on the ROOT, yet here it is each ROW that carries its
    #: own, with its data. Hence `item_action_attrs`, the shared router
    #: of the four components in that case.
    EVENTS: ClassVar[tuple[str, ...]] = ("item_click",)
    #: The component owns the loop: it receives ``rows`` then walks
    #: them itself, and ``Datatable`` adds search, sort and pagination to
    #: it. The author therefore has NOWHERE to write their markup —
    #: hence ``ui.column(render=)``, the only possible entry point. Cf.
    #: ``Component.COLLECTION_OWNER``.
    COLLECTION_OWNER: ClassVar[str | None] = "component"
    # The TRUE root is the scroll-container ``<div>`` (a ``<table>`` can't
    # scroll its own overflow) ; the ``<table>`` is a structural inner
    # element. ``DEFAULT_TAG`` names the root, matching the wrapper-div
    # component family (select / file_upload).
    IS_CONTAINER: ClassVar[bool] = False
    # Pure display — all axes are design-time. Row data changes via
    # the rows kwarg (rebuilt on server refresh, not via bindings).
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()

    # Cell density on the standard scale — use ``size="sm"`` for compact.
    size: str = reactive_prop(default="md", emit_attr=False)
    # Accent colour : the bridge set on the root, the value to echo onto a
    # composed ``ui.pagination(color=…)`` and the datatable's active sort
    # arrow, so the whole block reads as one. Defaults to ``primary``. The
    # header itself stays neutral (``head`` slot).
    color: str = reactive_prop(default="primary", emit_attr=False)

    def __init__(
        self,
        *,
        columns: Iterable[Column] = (),
        rows: Iterable[Any] = (),
        row_key: str | Callable[[Any], Any] | None = None,
        on_item_click: Callable[..., Any] | None = None,
        row_href: Callable[[Any], str] | None = None,
        size: str | None = None,
        color: str | None = None,
        empty_text: str | Component | None = None,
        empty_icon: str | Component | None = "inbox",
        empty_description: str | Component | None = None,
        empty: Callable[[], Any] | None = None,
        head_render: Callable[[Column], Any] | None = None,
        **kwargs: Any,
    ) -> None:
        # Direct forward: the base layer drops reactive None kwargs (keeps the default).
        super().__init__(size=size, color=color, **kwargs)
        self._columns = list(columns)
        self._head_render = head_render
        self._reject_datatable_columns()
        self._rows = list(rows)
        self._row_key = row_key
        self._item_click = on_item_click
        self._row_href = row_href
        self._empty_text = empty_text
        self._empty_icon = empty_icon
        self._empty_description = empty_description
        self._empty = empty
        #: The column the rows are ordered by and ``"asc"`` / ``"desc"``,
        #: said to a screen reader on its header. ``ui.datatable`` sets it.
        self._sorted_by: tuple[str, str] | None = None

    def _reject_datatable_columns(self) -> None:
        """Fail fast when a Datatable-only column reaches a plain Table.

        ``ui.column(sortable=True)`` describes a control a display table
        has nowhere to put. Ignoring the flag would be the worse
        outcome : the page renders, the header looks normal, and the
        reader clicks it forever. One descriptor for both tables is only
        safe if the mismatch is loud.

        Unconditional on purpose. Keying it on ``head_render is None`` read
        as "is my caller a Datatable" — but ``head_render`` is a PUBLIC
        parameter, so the guard's off-switch would have been user-reachable
        and ``ui.table(columns=[…sortable…], head_render=mine)`` would
        render exactly the dead header this exists to prevent. Datatable
        consumes ``sortable`` itself and hands Table a normalised column
        list, so the invariant here is simply : a Table never sees it.
        """
        if any(c.sortable or c.filter for c in self._columns):
            offenders = [c.key or "<action column>"
                         for c in self._columns if c.sortable or c.filter]
            raise ComponentUsageError(
                f"ui.table: column(s) {', '.join(offenders)} declare "
                "sortable= or filter=, but a plain table has nowhere to put "
                "either control — the flag would be silently ignored. Use "
                "ui.datatable(state=..., columns=...), or drop the flag."
            )

    # ── Row-click action wiring ─────────────────────────────────────────

    def _row_link_attrs(self, row: Any) -> dict[str, Any]:
        """Where the row leads (``row_href=``): ``data-bz-href``, which the
        runtime follows — a click, or a new tab on a modified or middle
        click (``bridge.js``, ``rowLink``). A row without an action of its
        own is a link for the keyboard and the screen reader."""
        href = self._row_href(row) if self._row_href is not None else None
        if not href:
            return {}
        attrs: dict[str, Any] = {"data-bz-href": str(href)}
        if self._item_click is None:
            attrs["role"] = "link"
            attrs["tabindex"] = "0"
            attrs["bz-on:keydown"] = _ROW_CLICK_KEYDOWN
        return attrs

    def _row_action_attrs(self, row: Any, index: int) -> dict[str, Any]:
        """Register this row's server action (shared handler id, per-row
        bound key) and return its ready HTMX attribute set + a11y attrs.

        Registered lazily during render — a table that's built but never
        rendered (discarded by conditional rendering / pagination) does no
        action work, and the result rides straight onto the ``<tr>`` with
        no positional bookkeeping.
        """
        raw_key = self._row_identity(row, index)
        # The three shapes of an `on_*`, through the shared router.
        # This site accepted only a callable: a client expression string
        # raised a `TypeError` surfaced bare from `functools.partial`.
        attrs = item_action_attrs(
            self._item_click,
            event="item_click",
            payload={"key": raw_key},
            owner_id=self.id,
            ctx=current_context(),
            # The DECLARED event is `item_click`, the DOM's is `click`:
            # without saying so, the client part would listen for an
            # event nothing dispatches.
            dom_event="click",
            guard=_ROW_CLICK_GUARD,
            # `debounce=` / `throttle=`: the base layer applies them
            # only to the ROOT's action.
            modifier=self._trigger_modifier,
        )
        attrs["role"] = "button"
        attrs["tabindex"] = "0"
        attrs["bz-on:keydown"] = _ROW_CLICK_KEYDOWN
        return attrs

    def _has_natural_key(self) -> bool:
        """Whether a stable per-row key exists — an explicit ``row_key`` or
        an ``id`` / ``pk`` on the rows. Gates the ``each`` keyed iteration
        so keyless display tables don't trip its positional-fallback
        warning."""
        if self._row_key is not None:
            return True
        if not self._rows:
            return False
        first = self._rows[0]
        if isinstance(first, dict):
            return "id" in first
        return hasattr(first, "id") or hasattr(first, "pk")

    def _row_identity(self, row: Any, index: int) -> Any:
        """The raw (un-stringified) key bound into a row's click action.

        Honours ``row_key`` (callable or column name), else the ``id`` /
        ``pk`` convention, else the positional index as a last resort.
        """
        rk = self._row_key
        if callable(rk):
            return rk(row)
        if rk is not None:
            return read_cell(row, rk)
        if isinstance(row, dict):
            return row.get("id", index)
        return getattr(row, "id", getattr(row, "pk", index))

    # ── Render ─────────────────────────────────────────────────────────

    def render(self) -> Element:
        theme = self._resolved_theme()
        slots = theme.get("slots", {})
        modifiers = theme.get("modifiers", {})
        aligns = theme.get("aligns", {})
        # A column's ``align=`` off the table would render no alignment,
        # in silence — the same refusal as ``size=``.
        for col in self._columns:
            if col.align not in aligns:
                raise ComponentUsageError(
                    f"ui.column({col.key!r}, align={col.align!r}): not in the "
                    f"theme's table. Known values: {', '.join(aligns)}."
                )
        clickable = self._item_click is not None or self._row_href is not None
        ncols = max(1, len(self._columns))

        # ── Colgroup — drives per-column ``width`` via <col> tags ──
        col_nodes: list[Node] = []
        for col in self._columns:
            col_attrs: dict[str, Any] = {}
            if col.width:
                col_attrs["style"] = f"width: {col.width}"
            if col.hide_below is not None:
                col_attrs["class"] = HIDDEN_BELOW[col.hide_below]
            col_nodes.append(
                Element(tag="col", attrs=col_attrs, children=())
            )
        colgroup = (
            Element(tag="colgroup", attrs={}, children=tuple(col_nodes))
            if col_nodes
            else None
        )

        # Per-alignment cell classes, composed ONCE (the slot, its size
        # row and the align utility depend only on ``col.align``) instead
        # of re-joining the same strings for every cell of every row.
        # ``slot_class`` keeps the app's ``slots={…}`` last and merged, over
        # the size padding too. The empty cell is composed separately (no
        # size padding) so the density scale can't crush its ``p-0``.
        used = {c.align for c in self._columns}

        def _slot_classes(slot_key: str) -> dict[str, str]:
            return {a: self.slot_class(slot_key, aligns.get(a, "")) for a in used}

        head_cls = _slot_classes("head_cell")
        body_cls = _slot_classes("cell")

        # Each column's classes, its ``hide_below`` with them, composed
        # once for all its cells.
        def _per_column(by_align: dict[str, str]) -> dict[int, str]:
            return {id(col): by_align[col.align] if col.hide_below is None
                    else f"{by_align[col.align]} {HIDDEN_BELOW[col.hide_below]}"
                    for col in self._columns}

        head_of = _per_column(head_cls)
        cell_of = _per_column(body_cls)

        # ── Head row ────────────────────────────────────────────────
        head_cells: list[Node] = []
        for col in self._columns:
            # ``head_render`` (Datatable's sort controls) replaces the
            # label entirely — it owns the label too, since the control
            # has to be clickable *and* readable. Normalised through the
            # same coercion as body cells so it accepts a Component, a
            # Node or a plain string.
            if self._head_render is not None:
                children = coerce_children(call_render(self._head_render, col))
            else:
                children = (TextNode(col.label),) if col.label else ()
            head_attrs = {"class": head_of[id(col)], "scope": "col"}
            if self._sorted_by is not None and self._sorted_by[0] == col.key:
                head_attrs["aria-sort"] = (
                    "descending" if self._sorted_by[1] == "desc" else "ascending")
            head_cells.append(
                Element(
                    tag="th",
                    attrs=head_attrs,
                    children=children,
                )
            )
        head_class = slots.get("head", "")
        thead = Element(
            tag="thead",
            attrs={"class": head_class},
            children=(
                Element(tag="tr", attrs={}, children=tuple(head_cells)),
            ),
        )

        # ── Body rows ───────────────────────────────────────────────
        if not self._rows:
            body_rows: list[Node] = [self._empty_row(ncols, slots)]
        else:
            body_rows = []
            # ``each`` pushes a stable per-row key so cell components
            # (badges, dropdowns) keep identity across idiomorph reorders
            # on refresh. Only engaged when a key exists (``row_key`` /
            # ``id`` / ``pk``) — else ``each`` would warn about positional
            # fallback for every keyless display table. Keyless tables
            # iterate plainly.
            keyed = self._has_natural_key()
            row_iter = (
                each(self._rows, key=self._row_key) if keyed else self._rows
            )
            # A cell of a keyed row whose inputs did not move is taken back
            # as its last render in this session gave it
            # (``render/row_memo.py``), kept by the print of its column and
            # class: a table that shows other columns takes back the cells
            # of those it still shows.
            ctx = current_context()
            memo_on = keyed and bool(self.id)
            cell_prints = [
                None if (shown := columns_print([col])) is None
                else f"{shown}\0{cell_of[id(col)]}"
                for col in self._columns
            ] if memo_on else []
            # …and the table pushes ITS own identity above the rows'.
            # Without that segment, a component born in a cell's
            # ``render=`` has NO parent on the stack (it is built during
            # the render, outside any ``with``), so its id is
            # ``root_<kind>_<row key>`` — and two tables showing the same
            # rows repeat exactly the same sequence.
            #
            # ``bz-id`` is the key of TWO mechanisms — the one idiomorph
            # pairs nodes by after a swap, and the one ``scope.absorb``
            # finds a client scope by. Several candidates for one target is
            # a menu that opens instead of another and a subtree replaced
            # instead of merged. Guarded by ``test_no_duplicate_bz_id.py``.
            # The state values the rows read, read once for the table.
            memo_values: dict[tuple[type, str], str] = {}

            def build(row: Any, col: Column) -> Node:
                # The column names what its ``render=`` builds: counted
                # across the row, a second column's component would take the
                # id of the first's when only one of the two is rebuilt.
                with key_segment(col.key) if col.render is not None else nullcontext():
                    return Element(
                        tag="td",
                        attrs={"class": cell_of[id(col)]},
                        children=self._render_cell(self._resolve_cell(row, col), row, col),
                    )

            with key_segment(self.id):
                for index, row in enumerate(row_iter):
                    # A row is named by ITS key, so only a keyed table
                    # names its rows. Keyless, ``current_iteration_key()``
                    # is the table's own segment pushed just above — every
                    # row would take ``<table>__row_<table>``, one id on N
                    # rows.
                    rkey = current_iteration_key() if keyed else None
                    row_id = f"{self.id}__row_{rkey}" if self.id and rkey is not None else None

                    if row_id is not None:
                        cells = row_cells(
                            ctx, row_id, (print_of(row), ctx.lang),
                            [(shown, partial(build, row, col))
                             for shown, col in zip(cell_prints, self._columns, strict=True)],
                            memo_values)
                    else:
                        cells = tuple(build(row, col) for col in self._columns)
                    row_attrs: dict[str, Any] = {
                        "class": slots.get("row", "")
                    }
                    if row_id is not None:
                        row_attrs["id"] = row_id
                    if self._item_click is not None:
                        row_attrs.update(self._row_action_attrs(row, index))
                    if self._row_href is not None:
                        row_attrs.update(self._row_link_attrs(row))
                    body_rows.append(
                        Element(tag="tr", attrs=row_attrs, children=cells)
                    )

        # The body carries an id when the table does: a diff patches its
        # list of rows — new, gone, reordered — by that id
        # (``render/zone_diff.py``).
        body_attrs: dict[str, Any] = {"class": slots.get("body", "")}
        if self.id:
            body_attrs["id"] = f"{self.id}__body"
        tbody = Element(tag="tbody", attrs=body_attrs, children=tuple(body_rows))

        # ── Table element ───────────────────────────────────────────
        # The row rule + hover are baked into the slots (the one
        # opinionated look) ; only the clickable affordance is conditional.
        # The table is structural — the id / classes / attrs live on the
        # scroll-container root below, not here.
        table_class_parts = [slots.get("table", "")]
        if clickable:
            table_class_parts.append(modifiers.get("clickable", ""))

        table_children: list[Node] = []
        if colgroup is not None:
            table_children.append(colgroup)
        table_children.append(thead)
        table_children.append(tbody)

        # The ``<table>`` is structural, never user-retagged — hardcoded,
        # not ``self._tag`` (which now names the root wrapper).
        table_el = Element(
            tag="table",
            attrs={"class": " ".join(p for p in table_class_parts if p)},
            children=tuple(table_children),
        )

        # ── Scroll-container root ────────────────────────────────────
        # A ``<table>`` can't scroll its own overflow, so the wrapper owns
        # the horizontal scroll (``overflow-x-auto`` in ``root``) — that's
        # what makes a wide table responsive. It is the true root :
        # ``emit_attrs`` lands here and the render-wrap merges user
        # ``classes=`` / ``style=`` post-render, so compose the root from
        # the slot ONLY (a manual append would double the user classes).
        attrs = self.emit_attrs()
        attrs["class"] = slots.get("root", "")
        if any(col.hide_below is not None for col in self._columns):
            # What the columns' ``hide_below`` measure.
            attrs["class"] = f"{attrs['class']} @container".strip()

        return Element(tag=self._tag, attrs=attrs, children=(table_el,))

    # ── Helpers ────────────────────────────────────────────────────────

    def _empty_row(self, ncols: int, slots: dict[str, Any]) -> Element:
        """A single full-width row hosting the empty-state placeholder."""
        return Element(
            tag="tr",
            attrs={},
            children=(
                Element(
                    tag="td",
                    attrs={
                        "class": slots.get("empty_cell", ""),
                        "colspan": str(ncols),
                    },
                    children=self._build_empty(),
                ),
            ),
        )

    def _build_empty(self) -> tuple[Node, ...]:
        """Render the empty-state content : the ``empty=`` escape hatch
        when given, else an auto :class:`EmptyState` from the
        ``empty_text`` / ``empty_icon`` / ``empty_description`` props.

        Both branches go through ``coerce_children`` — it is the SAME
        normalisation as the cells'. Two effects:

        - an ``empty=`` that returns ``None`` gives an empty cell, not the
          string ``"None"``;
        - the detachment has one owner, the base layer's, so the
          ``test_render_hatch_universal`` gate goes red on ``empty=`` when
          it is unplugged."""
        if self._empty is not None:
            return coerce_children(call_render(self._empty))
        return coerce_children(
            EmptyState(
                text("table.empty") if self._empty_text is None else self._empty_text,
                icon=self._empty_icon,
                description=self._empty_description,
            )
        )

    @staticmethod
    def _resolve_cell(row: Any, col: Column) -> Any:
        """Look up the cell's raw value on the row — cf. :func:`read_cell`."""
        return read_cell(row, col.key)

    @staticmethod
    def _render_cell(
        value: Any, row: Any, col: Column
    ) -> tuple[Node, ...]:
        """Turn a cell value into a tuple of Node children.

        The default (no ``col.render`` callback) stringifies the raw
        value ; the callback's return shape is normalised by
        :func:`~bretzel.components.base.coerce_children`.
        """
        return coerce_children(call_render(col.render, value, row) if col.render else value)
