"""A control bound to a server state sends its value itself.

::

    view = View()                                   # a PageState
    ui.tabs(value=view.tab)                         # no on_change=
    ui.input(value=view.query, label="Search")
    shown_list()                                    # @refreshable, reads both

The value changes on screen, the client owning the two-way prop. A server
state learns a value only from an action that posts it, so with no
``on_change=`` every zone reading ``view.tab`` would stay on the old
value. The component therefore posts its value on ``change`` to
:func:`~bretzel.state.submission.keep_sent_value`, which writes the field;
the zones that read it re-render with the answer.

Which components: the one fact is declared on the prop that names the
field — ``reactive_prop(names_field=True)``, the value the form data
carries — and the component's ``change`` event (``EVENTS``) announces it.
``sends_itself=False`` beside ``names_field`` keeps a value whose
``change`` is not a committed one (:func:`sends_its_value`). ``change`` is
the moment a value is committed: a text field fires it on blur or Enter,
not at each keystroke.

Not sent:

- inside a ``<form>``: the submit carries the value, and writing it on
  each change would keep what a cancel should drop. The RUNTIME decides,
  from the element's own form (``bridge.js``, :data:`DATA_BZ_OWN_VALUE`):
  a zone redrawn under a ``ui.form`` is built without its form around it,
  and only the page knows where the element lands;
- a value bound to a ``ClientState``: the browser owns it;
- a component that already has a server handler: that action posts the
  field, and a handler taking the state receives it;
- a control rendered disabled: it sends nothing.
"""

from __future__ import annotations

import functools
from typing import Any

from bretzel.components.base.events import action_attrs, posts_an_action
from bretzel.components.base.scope_wiring import own_field
from bretzel.render.context import maybe_current_context
from bretzel.runtime import DATA_BZ_OWN_VALUE
from bretzel.state.scopes.server import ServerState
from bretzel.state.submission import keep_sent_value, state_path


@functools.cache
def sends_its_value(cls: type) -> bool:
    """Whether ``cls``, bound to a server state, posts its value on
    ``change`` by itself: it has a prop that names its field, that prop
    did not opt out (``sends_itself=False``), and ``change`` is one of its
    events."""
    prop = getattr(cls, "AUTONAME_FROM", None)
    descriptor = getattr(cls, "__reactive_props__", {}).get(prop)
    return (
        descriptor is not None
        and descriptor.sends_itself
        and "change" in getattr(cls, "EVENTS", ())
    )


def send_own_value(component: Any) -> None:
    """Give ``component`` the action that writes its value into its server
    state, when nothing else sends it (module docstring). Called once the
    constructor is done: the field a ``None`` or an ``Enum`` value was read
    from is known only then."""
    cls = type(component)
    if not sends_its_value(cls):
        return
    ctx = maybe_current_context()
    if ctx is None:
        return
    if posts_an_action(component._event_attrs) or component._event_carriers:
        return
    if component._binding_metadata.get(cls.AUTONAME_FROM) is not None:
        return
    # A form seen at construction: nothing to send, nothing to emit (the
    # login pages carried ~1.2 KB of actions the browser then dropped). A
    # zone redrawn under its form has no form on this stack: there, the
    # browser holds the send (``data-bz-own-value``, ``bridge.js``).
    if any(getattr(parent, "_tag", None) == "form" for parent in ctx.parent_stack):
        return
    name = own_field(component)
    source = component.field_source()
    owner = getattr(source, "owner", None)
    if name is None or not isinstance(owner, ServerState):
        return
    path = state_path(type(owner))
    if path is None:
        return
    writer = functools.partial(keep_sent_value, bz_state=path, bz_key=owner._key,
                               bz_field=source.field_name, bz_name=name)
    component._event_attrs.update(action_attrs(
        "change", *ctx.register_action(writer, component.id, "change", name),
        modifier=component._trigger_modifier,
    ))
    component._event_attrs[DATA_BZ_OWN_VALUE] = ""
