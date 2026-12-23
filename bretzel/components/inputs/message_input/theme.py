"""Default :class:`MessageInput` theme — one field frame that lights up whole.

Laid out as a single column: the author's chips, the joined files, the
text, the bar. Each row hides itself when empty (``empty:hidden``), so a
box with nothing joined is the text and its bar only. The text has no
frame of its own: the BOX is the field — the very frame of ``ui.input``
with an affix (``prefix_root``: ``rounded-field``, its border, its focus
ring), so a message box and a search field read as one family. The
buttons in it are ``ui.icon_button`` as shipped: no class of ours on
them.

The joined files are :class:`FileUpload`'s own markup, through a private
subclass whose root steps aside (``message_input._Attachments``).
"""

from __future__ import annotations

from typing import Any

MESSAGE_INPUT_THEME: dict[str, Any] = {
    "slots": {
        "root": (
            "bz-message-input bz-c-primary flex flex-col w-full min-w-0 rounded-field "
            "border-(length:--bz-stroke) border-line-strong "
            "bg-surface transition duration-200 "
            # Nothing to send (``data-empty``, kept by message_input.js):
            # the round button reads as off, as a disabled one does.
            "[&[data-empty]_button[type=submit]]:opacity-50 "
            "[&[data-empty]_button[type=submit]]:pointer-events-none "
            # « Arrêter » pressed (``data-stopping``): it shows at once.
            "[&[data-stopping]_[data-bz-message-stop]]:opacity-50 "
            "[&[data-stopping]_[data-bz-message-stop]]:pointer-events-none "
            # A FULL square, the sign of « stop »: outlined, it read as an
            # empty checkbox. The glyph is in a shadow root, out of reach of
            # ``fill``: its box is painted.
            "[&_[data-bz-message-stop]_iconify-icon]:bg-current "
            "[&_[data-bz-message-stop]_iconify-icon]:rounded-[0.2em] "
            "[&_[data-bz-message-stop]_iconify-icon]:scale-75 "
            # The microphone on: the red of a recording, whatever the
            # pointer does over it (``[data-bz-message-input]`` is there for
            # its weight, above the button's own hover). ``text-inherit``: the
            # ink of its wrapper (``voice``), whose bridge is the error's.
            "[&[data-bz-message-input]_[data-bz-voice][aria-pressed=true]]:bg-error-wash "
            "[&[data-bz-message-input]_[data-bz-voice][aria-pressed=true]]:text-inherit "
            # Lit while one TYPES, not whenever the focus is inside: on
            # the round button, its own ring says where the keyboard is —
            # two rings at once read as two fields.
            "has-[textarea:focus]:border-(--bz-solid) "
            "has-[textarea:focus]:ring-2 has-[textarea:focus]:ring-(--bz-focus-soft) "
            "has-[textarea:focus]:ring-offset-2 has-[textarea:focus]:ring-offset-surface"
        ),
        "top": "flex flex-wrap items-center gap-1.5 px-3 pt-3 empty:hidden",
        # The files joined: a ``ui.attachments``, a row of the box. It
        # takes no room while empty, so the padding only shows with them.
        "files": "px-3 pt-3",
        # One line high to start, and the body text size, as a chat box
        # reads (a two-line ``text-sm`` box read as a form field, « pas
        # hyper natif ») — it grows as one writes.
        "field": (
            "block w-full resize-none border-0 bg-transparent px-4 py-3 text-base "
            "leading-relaxed text-text placeholder:text-placeholder outline-none "
            "field-sizing-content min-h-[2.75rem] max-h-60 overflow-y-auto "
            "disabled:cursor-not-allowed disabled:opacity-50"
        ),
        "bar": "flex items-center gap-1 px-2 pb-2",
        "count": "px-1 text-xs tabular-nums text-muted",
        # The microphone's own wrapper, not the button: shown only where
        # the browser can dictate (the runtime marks ``<html>``), so a
        # morph re-rendering it changes nothing. It gives the recording's red,
        # readable, to the pressed button and to the words beside it.
        "voice": "bz-c-error text-(--bz-text) hidden [[data-bz-can-dictate]_&]:contents",
        # Beside it, where the dictation stands: « J'écoute… 0:07 ». The
        # runtime says it on the box (``data-voice``) and writes the words.
        "voice_status": (
            "hidden min-w-0 items-center gap-2 px-1 text-sm "
            "[[data-voice]_&]:flex"
        ),
        # Four bars that dance while it listens: a still label is not
        # enough to tell that the microphone is open.
        "voice_wave": (
            "hidden h-4 shrink-0 items-center gap-0.5 [[data-voice=listening]_&]:flex "
            "[&>i]:h-full [&>i]:w-0.5 [&>i]:rounded-full [&>i]:bg-current "
            "[&>i]:animate-[bz-voice-wave_900ms_ease-in-out_infinite] "
            "[&>i:nth-child(2)]:[animation-delay:-600ms] "
            "[&>i:nth-child(3)]:[animation-delay:-300ms] "
            "[&>i:nth-child(4)]:[animation-delay:-750ms]"
        ),
        "voice_words": "min-w-0 truncate",
        "voice_time": "shrink-0 tabular-nums empty:hidden",
    },
}

#: A tool is a ghost :class:`IconButton`; its look is the button's.
MESSAGE_INPUT_TOOL_THEME: dict[str, Any] = {
    "slots": {
        "root": "",
    },
}
