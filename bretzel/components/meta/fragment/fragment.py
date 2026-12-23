"""``Fragment`` — children grouping with no DOM wrapper.

The React ``<>...</>`` / Vue ``<template>`` / SwiftUI ``EmptyView``
equivalent — a container that holds children but emits NO surrounding
tag. The children inline directly into the parent's render output,
preserving the parent's layout invariants.

Usage ::

    def user_actions(user):
        with ui.fragment():
            ui.button("Edit", on_click=...)
            ui.button("Delete", on_click=...)

    with ui.hstack(gap="lg"):
        user_actions(user)       # buttons land flat in the hstack
        ui.button("Save")        # arrives as a sibling, not nested

Without Fragment, the same helper would force a wrapping container
(``with ui.flex():`` etc.) that changes the layout context for every
caller — Fragment lets composition stay layout-neutral.

The underlying machinery is :class:`bretzel.core.tree.Fragment` — a
``Node`` subclass the serializer already inlines (concatenates its
children without a surrounding tag). The Component layer here just
turns the existing tree primitive into a first-class authoring shape
accessible via the ``ui`` namespace.
"""

from __future__ import annotations

from typing import Any, ClassVar

from bretzel.components.base import Component, ComponentUsageError
from bretzel.core.tree import FragmentNode


class Fragment(Component):
    """Groups components without adding an element: they land directly in
    the parent's layout, as if written there."""

    # No ``DEFAULT_TAG`` — render() returns a :class:`FragmentNode`,
    # not an :class:`Element`. The serializer sees the Fragment node
    # and concatenates its children without a wrapping tag.
    # nothing to bind. The whole point is to be invisible.
    BINDABLE_PROPS: ClassVar[tuple[str, ...]] = ()
    #: "I am not here", in the sense of a parent's sorting. A
    #: ``ui.tabs`` looking for its ``Tab`` must see through me. Unlike a
    #: ``@refreshable`` zone's section, I have no identity to give back
    #: to the composed node: ``_rewrap`` is therefore the identity.
    #: Cf. ``base/composition.unwrap_transparent``.
    IS_TRANSPARENT_WRAPPER: ClassVar[bool] = True

    @staticmethod
    def _rewrap(node: Any) -> Any:
        return node

    def __init__(self, **kwargs: Any) -> None:
        # Fragment accepts no kwargs ; any extras are a misuse (no
        # ``classes=``, no ``id=`` — there's no DOM element to attach
        # them to). Surface the misuse rather than swallowing.
        if kwargs:
            raise ComponentUsageError(
                f"Fragment takes no keyword arguments — "
                f"got : {sorted(kwargs)}. There's no wrapping element "
                f"to attach attributes to ; use ``ui.flex()`` / "
                f"``ui.hstack()`` if you need one."
            )
        super().__init__()

    def render(self) -> FragmentNode:  # type: ignore[override]
        """Return a :class:`FragmentNode` carrying the rendered children.

        The serializer inlines this node — its children appear in the
        parent's HTML output with NO surrounding tag.
        """
        return FragmentNode(children=self._render_children())


__all__ = ["Fragment"]
