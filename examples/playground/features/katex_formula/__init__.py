"""``/katex`` — a formula typeset by KaTeX, a library from the app's ``vendor/``.

Only what ``app/routes.py`` mounts: ``PATH`` and ``page``.
"""

from examples.playground.features.katex_formula.ui import page

PATH = "/katex"

__all__ = ["PATH", "page"]
