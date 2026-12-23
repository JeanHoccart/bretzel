"""A component written outside the framework may not take a framework key.

``THEME_KEY`` is the name the theme files a look under:
``Theme(components={"step": …})`` restyles every class carrying
``"step"``, and the theme memoises the merge per key, trusting that the
classes sharing it share ONE ``THEME``. An app (or a package) that writes
its own ``Step`` with its own ``THEME`` under ``"step"`` breaks both: the
theme judges the override against ``ui.step``'s slots, and the merge of
one is served to the other. Nothing said so — the component rendered,
and the first override of it failed with a message about ``ui.step``.

So the class is refused where it is written, at its creation, with a free
key to take instead. Subclassing a framework component and keeping its
key is not a collision: it is the same look, extended.
"""

from __future__ import annotations

from typing import Any

from bretzel.components.base.attrs import ComponentDefinitionError


def _framework_keys(root: type) -> set[str]:
    """The keys the framework's loaded classes carry."""
    keys: set[str] = set()
    pending = list(root.__subclasses__())
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        if _is_framework(cls) and (key := getattr(cls, "THEME_KEY", "")):
            keys.add(key)
    return keys


def _is_framework(cls: type) -> bool:
    return cls.__module__ == "bretzel" or cls.__module__.startswith("bretzel.")


def refuse_a_taken_theme_key(cls: type, root: type, namespace: dict[str, Any]) -> None:
    """Raise when ``cls``, written outside the framework, files its own
    ``THEME`` under a key a framework component already carries."""
    key = namespace.get("THEME_KEY")
    if not key or "THEME" not in namespace or _is_framework(cls):
        return
    for base in cls.__mro__[1:]:
        if _is_framework(base) and getattr(base, "THEME_KEY", "") == key:
            return  # a framework component, extended under its own key
    if key not in _framework_keys(root):
        return
    free = f"{cls.__module__.split('.')[0]}_{key}"
    raise ComponentDefinitionError(
        f"{cls.__module__}.{cls.__qualname__}: THEME_KEY = {key!r} is "
        f"already a framework component's key. Its own THEME would be "
        f"filed under that component's look, and "
        f"Theme(components={{{key!r}: …}}) would style one while judging "
        f"the other. Take a key of its own — "
        f"THEME_KEY = {free!r} for example."
    )
