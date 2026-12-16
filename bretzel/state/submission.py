"""What a submission writes into a server state.

Three callers write posted values into a state, through one function
(:func:`write_submission`):

- a handler that takes the state (``def save(form: Draft)``): the action
  route hydrates it from the fields the request may write;
- a control bound to a server state with no ``on_change=``
  (``ui.tabs(value=view.tab)``, ``ui.input(value=view.query)``): the
  component posts its value to :func:`keep_sent_value`, which writes that
  one field;
- an ``AnyWidget`` trait bound to a server state: ``model.set`` then
  ``save_changes()`` in its module posts the traits to
  :func:`keep_sent_traits`.
"""

from __future__ import annotations

import copy
import sys
from typing import Any

from bretzel.core.client_json import loads_client_json
from bretzel.state.fields.descriptor import assign_fields
from bretzel.state.scopes.server import ServerState


def write_submission(instance: Any, submitted: dict[str, Any]) -> None:
    """Write ``{field: posted value}`` into ``instance`` as one gesture.

    Each value is coerced and validated on assignment
    (:func:`~bretzel.state.fields.descriptor.assign_fields`). A refusal
    is collected, not raised: the field keeps its value, the message goes
    to ``instance.errors`` and the raw text is kept so the control shows
    what the user typed. What the browser shows now is noted too, typed:
    the change diff re-renders a field the handler then sets to anything
    else (``StateRegistry.diff_and_notify``).
    """
    errors, rejected = assign_fields(instance, submitted)
    raw = {name: submitted[name] for name in rejected}
    if errors:
        instance.__dict__["_bz_errors"] = errors
    if raw:
        instance.__dict__["_bz_raw"] = raw
    values = instance._field_values()
    instance.__dict__["_bz_posted"] = {
        name: copy.deepcopy(values[name])
        for name in submitted if name not in rejected and name in values
    }


def state_path(cls: type) -> str | None:
    """``module:qualname`` of a server state class, or ``None`` when the
    class cannot be found again by name (defined inside a function)."""
    if "<locals>" in cls.__qualname__:
        return None
    return f"{cls.__module__}:{cls.__qualname__}"


def _state_class(path: str) -> type[ServerState]:
    module_name, _, qualname = path.partition(":")
    target: Any = sys.modules.get(module_name)
    for part in qualname.split("."):
        target = getattr(target, part, None)
    if not (isinstance(target, type) and issubclass(target, ServerState)):
        raise LookupError(f"{path!r} names no server state of this process.")
    return target


def keep_sent_value(*, bz_state: str, bz_key: str, bz_field: str, bz_name: str,
                    **posted: Any) -> None:
    """The action of a control bound to a server state with no
    ``on_change=``: write the value it sent into its field. The four
    ``bz_*`` arguments are bound and signed at render, so the request
    writes that field of that instance (its key included) and no other;
    the posted fields arrive in ``posted``, under the control's ``name``."""
    if bz_name not in posted:
        return
    instance = _state_class(bz_state)(key=bz_key)
    write_submission(instance, {bz_field: posted[bz_name]})


def keep_sent_traits(*, bz_traits: dict[str, list[str]], bz_values: str = "") -> None:
    """The action of an ``AnyWidget`` whose traits are bound to server
    states: write the values its module saved (``model.save_changes()``).

    ``bz_traits`` is bound and signed at render — trait → ``[state path,
    instance key, field]`` — so the request writes those fields of those
    instances and no other; ``bz_values`` is what the module posted, a JSON
    object trait → value. A trait it does not name is left alone, and so
    is a name the render did not bind."""
    try:
        sent = loads_client_json(bz_values) if bz_values else {}
    except (TypeError, ValueError):
        return
    if not isinstance(sent, dict):
        return
    targets: dict[tuple[str, str], dict[str, Any]] = {}
    for trait, (path, key, field_name) in bz_traits.items():
        if trait in sent:
            targets.setdefault((path, key), {})[field_name] = sent[trait]
    for (path, key), submitted in targets.items():
        write_submission(_state_class(path)(key=key), submitted)
