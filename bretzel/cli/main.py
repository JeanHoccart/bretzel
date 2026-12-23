"""Create, run, describe, check, and probe a Bretzel application.

The scaffold does not claim to decide a large application's
architecture: it only fixes the smallest public, documented path,
``main`` plus one feature. That is precisely the path installation and
CI exercise.

Each command answers a concrete question:

- ``bretzel new`` — creates the smallest complete application, never
  merging with an existing folder.
- ``bretzel dev`` — imports an app and restarts it on every change.

- ``bretzel describe`` — the index of the whole surface, or the cards of
  the names given: components, modules, or any public name (``page``,
  ``PageState``, ``ClientBinding``, ``ROUTE_ACTION``). Text output by
  default, ``--json`` for a consumer.
- ``bretzel check`` — runs the rules over application code. Exit code 1
  when there is a finding, so a pre-commit hook or a CI can use it.
- ``bretzel features`` — the map of an app's features (what each is, its
  routes, what it exposes, who uses it), then what to fix in the
  contracts.
- ``bretzel translations`` — for each language, the sentences of ``t()``
  its table lacks, and the entries nobody calls any more.
- ``bretzel impact`` — what a change to some files touches: the features
  importing them, their pages, the probes to run.
- ``bretzel vendor`` — the app's JavaScript libraries, without npm:
  ``add`` downloads one into ``vendor/`` and checks its fingerprint,
  ``list``, ``remove``, ``verify``.
- ``bretzel probe`` — drives a RUNNING app in a real browser and returns
  a single verdict block. The first two read text; this one is the only
  one that looks at what the user sees. Requires the ``bretzel[probe]``
  extra.

``argparse`` and not a dependency: the CLI does not justify widening the
framework's installation surface for three subcommands.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import traceback
from pathlib import Path
from types import TracebackType

#: The two installs ``bretzel probe`` needs, once per machine — said in
#: full wherever one is missing, so the next command is the right one.
PROBE_INSTALL = (
    "`bretzel probe` drives a real browser. It needs two installs, once per "
    "machine, in the app's environment:\n"
    '    python -m pip install "bretzel[probe]"\n'
    "    python -m playwright install chromium   (about 150 MB)"
)


def _new(args: argparse.Namespace) -> int:
    from bretzel.cli.commands.project import create_project

    destination = Path(args.directory or args.name)
    create_project(destination, display_name=args.name)
    print(f"Application created in {destination.resolve()}")
    print(f"  cd {destination}")
    print("  python -m pip install -e .")
    print("  bretzel dev")
    return 0


def _dev(args: argparse.Namespace) -> int:
    from bretzel.cli.commands.project import run_project

    run_project(
        args.target,
        host=args.host,
        port=args.port,
        reload=not args.no_reload,
        watch_dir=Path.cwd(),
    )
    return 0


def _describe(args: argparse.Namespace) -> int:
    """Each name's card, in order, from one call. An unknown name does not
    hide the others: its error goes to stderr and the exit code is 2."""
    from bretzel.introspect import describe, index

    names = args.symbols
    if args.theme:
        # Before anything else: `--theme` answers a DIFFERENT question
        # from the card, and without a name it has nobody to ask.
        if not names:
            print(
                "`--theme` requires a component: `describe button --theme`.",
                file=sys.stderr,
            )
            return 2
        from bretzel.introspect import theme_sheet

        render = theme_sheet
    elif not names:
        if args.json:
            from bretzel.introspect import SCHEMA_VERSION, describe_components

            payload = {
                "schema_version": SCHEMA_VERSION,
                "symbols": [dataclasses.asdict(i) for i in describe_components()],
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(index(full=args.all))
        return 0
    else:
        render = _as_dict if args.json else describe

    found: list = []
    for name in names:
        try:
            found.append(render(name))
        except (KeyError, AttributeError) as exc:
            print(str(exc).strip("\"'"), file=sys.stderr)
    if found and args.json and not args.theme:
        # One name keeps its object; several give the list of them.
        shown = found[0] if len(names) == 1 else found
        print(json.dumps(shown, ensure_ascii=False, indent=2))
    elif found:
        print("\n\n".join(found))
    return 0 if len(found) == len(names) else 2


def _as_dict(name: str) -> dict:
    """A symbol's card in JSON — the SAME resolution as the text.

    "Same" in the literal sense: both call
    :func:`~bretzel.introspect.resolve`. A second resolution ladder
    written here had already diverged — it ignored the module tier, so
    ``describe bretzel.core --json`` raised and
    ``describe bretzel.state --json`` answered another symbol's card.

    The payload carries its version: without it, a consumer reading this
    output has no way of knowing the shape has moved, which is precisely
    what :data:`~bretzel.introspect.SCHEMA_VERSION` exists to say.
    """
    from bretzel.introspect import SCHEMA_VERSION, resolve

    found = resolve(name)
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": type(found).__name__,
        "symbol": dataclasses.asdict(found),
    }


def _vendor(args: argparse.Namespace) -> int:
    from bretzel.cli.commands.vendor import run_vendor

    return run_vendor(args.action, spec=getattr(args, "spec", None),
                      sha256=getattr(args, "sha256", None))


def _check(args: argparse.Namespace) -> int:
    from bretzel.lint import available_rules, run, run_deep

    if args.deep:
        target = args.paths[0] if args.paths else ""
        report = run_deep(target)
        print(report.format(root=Path.cwd()))
        return report.exit_code

    if "?" in args.rule:
        for name in available_rules():
            print(name)
        return 0

    paths = [Path(p) for p in args.paths] or [Path.cwd()]
    missing = [p for p in paths if not p.exists()]
    if missing:
        print(
            f"path(s) not found: {', '.join(p.as_posix() for p in missing)}",
            file=sys.stderr,
        )
        return 2

    report = run(paths, rules=tuple(args.rule) or None)
    print(report.format(root=Path.cwd()))
    return report.exit_code


def _features(args: argparse.Namespace) -> int:
    from bretzel.cli.commands.features import run_features

    return run_features(args.target, as_json=args.json)


def _translations(args: argparse.Namespace) -> int:
    from bretzel.cli.commands.translations import run_translations

    return run_translations(args.target, as_json=args.json)


def _impact(args: argparse.Namespace) -> int:
    from bretzel.cli.commands.features import run_impact

    return run_impact(args.target, args.files, probes=args.probes, as_json=args.json)


def _probe(args: argparse.Namespace) -> int:
    """Drive a running app and return a single verdict block.

    With no scenario, only the **sweep** runs — which is possible only
    because the framework knows the app's routes, and that is the
    concrete gain of being "native".
    """
    try:
        from bretzel.probe import ProbeFailedError, probe
    except ImportError as exc:  # pragma: no cover — needs the extra
        print(f"{PROBE_INSTALL}\n({exc})", file=sys.stderr)
        return 2

    # ⚠️ ONE probe PER ROUTE, and not a loop of navigations in a single
    # one. The sweep runs when the ``with`` exits and measures the page
    # each window is on AT THAT POINT: an inner loop therefore loaded
    # three routes to measure only one, the last. A flag that makes you
    # pay for three navigations for one verdict lies about what it does.
    worst = 0
    for route in args.route or ["/"]:
        try:
            with probe(
                args.target,
                windows=args.windows,
                size=args.size,
                headed=args.headed,
                out=args.out,
                serve="subprocess" if args.subprocess else "thread",
                port=args.port,
            ) as p:
                if args.login:
                    p.login(args.login)
                for window in p.windows:
                    window.goto(route)
        except ProbeFailedError:
            worst = 1
        except Exception as exc:
            # Playwright installed, its browser not downloaded: its own
            # message names `playwright install`, not the interpreter.
            if "Executable doesn't exist" not in str(exc):
                raise
            print(f"{PROBE_INSTALL}\n({str(exc).splitlines()[0]})", file=sys.stderr)
            return 2
    return worst


def _parse_size(raw: str) -> tuple[int, int]:
    """``1280x700`` → ``(1280, 700)``. Passed as ``type=`` to argparse.

    It is argparse that must raise: it turns a ``ValueError`` from
    ``type=`` into a usage message, where a hand-written call would let
    it surface as a full traceback.
    """
    width, _, height = raw.lower().partition("x")
    if not width.isdigit() or not height.isdigit():
        raise ValueError(f"invalid size: {raw!r} — expected '1280x700'")
    return int(width), int(height)


def _force_utf8_output() -> None:
    """Write UTF-8 whatever the console.

    Without this, ``bretzel describe button`` **failed** on a Windows
    console: the default output there is ``cp1252``, and a component's
    card carries an arrow ``→`` in its title. Every card being built
    around that arrow, the CLI's most useful command returned nothing on
    the project's main development platform — with nothing saying so,
    the error being caught as "exit code 2".

    ``errors="replace"`` as a second step: on a console genuinely
    incapable of UTF-8, a card with a few ``?`` is better than an
    encoding exception.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    from bretzel import __version__

    parser = argparse.ArgumentParser(
        prog="bretzel",
        description="Bretzel — a self-describing framework with built-in application checks.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="create a small application ready to run")
    new.add_argument("name", help="application display name")
    new.add_argument(
        "--directory", "-d", default=None,
        help="directory to create (default: the application name)",
    )
    new.set_defaults(func=_new)

    dev = sub.add_parser("dev", help="run an application with automatic reload")
    dev.add_argument(
        "target", nargs="?", default="app.main:app",
        help="ASGI target (default: app.main:app)",
    )
    dev.add_argument("--host", default="127.0.0.1")
    dev.add_argument("--port", type=int, default=8000)
    dev.add_argument(
        "--no-reload", action="store_true",
        help="run a single process without watching files",
    )
    dev.set_defaults(func=_dev)

    desc = sub.add_parser(
        "describe",
        help="show the public API or describe a symbol",
        description=(
            "Without an argument, show a compact one-line-per-component index "
            "(`--all` adds the module API). "
            "With names, show each symbol's complete description — ask for "
            "every card you need in one call."
        ),
    )
    desc.add_argument(
        "symbols",
        nargs="*",
        metavar="NAME",
        help="a component (`button`), symbol (`page`, `PageState`, "
        "`ROUTE_ACTION`), or module (`bretzel.state`)",
    )
    desc.add_argument(
        "--all",
        action="store_true",
        help="without a name: append the module API, the kwarg routing and "
        "the bindable matrix to the index",
    )
    desc.add_argument(
        "--json",
        action="store_true",
        help="machine-readable output (several names: a list of cards)",
    )
    desc.add_argument(
        "--theme",
        action="store_true",
        help="show the component theme table: each tier's shape, the complete "
        "default tier, and the names of the other tiers",
    )
    desc.set_defaults(func=_describe)

    vnd = sub.add_parser(
        "vendor",
        help="the app's JavaScript libraries, in vendor/, without npm",
        description=(
            "An AnyWidget module imports a library by name (`import * as L from "
            "\"leaflet\"`); the app serves it from its vendor/ folder, committed, "
            "never from a CDN. Run it in the app's folder: the first `add` creates "
            "vendor/ there, the other commands find it going up."
        ),
    )
    vnd_sub = vnd.add_subparsers(dest="action", required=True)
    vnd_add = vnd_sub.add_parser(
        "add", help="download a library once, check its SHA-256, keep its files",
    )
    vnd_add.add_argument(
        "spec", metavar="NAME|URL",
        help="a known library (`leaflet`, `katex`), or the URL of a package archive "
             "(.tgz) or of a pinned ES module file",
    )
    vnd_add.add_argument(
        "--sha256", default=None,
        help="the SHA-256 of what the URL serves; required for a library not known",
    )
    vnd_rm = vnd_sub.add_parser("remove", help="remove a library and its files")
    vnd_rm.add_argument("spec", metavar="NAME")
    vnd_sub.add_parser("list", help="the libraries of vendor/")
    vnd_sub.add_parser(
        "verify", help="check each file against its SHA-256 (exit 1 on a difference)",
    )
    vnd.set_defaults(func=_vendor)

    chk = sub.add_parser(
        "check",
        help="check application code against Bretzel's rules",
        description=(
            "Static by default: only the AST is inspected and no application "
            "code is executed. `--deep` imports the app to inspect its route "
            "map and therefore executes application code."
        ),
    )
    chk.add_argument("paths", nargs="*", help="files or directories (default: .)")
    chk.add_argument(
        "--rule",
        action="append",
        default=[],
        metavar="NAME",
        help="run only this rule (repeatable); `--rule ?` lists available rules",
    )
    chk.add_argument(
        "--deep",
        action="store_true",
        help="inspect the route map of a loaded app (`module:attribute`); executes its code",
    )
    chk.set_defaults(func=_check)

    fts = sub.add_parser(
        "features",
        help="the map of an app's features, and what to fix in their contracts",
        description=(
            "Import the app (`module:attribute`) and print each feature — its kind, "
            "its first docstring line, its routes, what it exposes, what it imports "
            "and who uses it — each Topic with who reads and writes it, then what to fix: `uses` that differ from the real "
            "imports, a public symbol nothing outside its feature uses, a symbol "
            "taken from a feature that does not expose it. Executes the app's code."
        ),
    )
    fts.add_argument("target", help="the application (`module:attribute`)")
    fts.add_argument("--json", action="store_true", help="machine-readable output")
    fts.set_defaults(func=_features)

    trs = sub.add_parser(
        "translations",
        help="the sentences of t() a language's table still lacks",
        description=(
            "Read the app's code for every t(\"…\") — in the modules that import t "
            "from bretzel — and print, for each language to translate into, the "
            "sentences its table lacks (with where they are called) and the entries "
            "no call uses any more. Imports the app for its languages and tables."
        ),
    )
    trs.add_argument("target", help="the application (`module:attribute`)")
    trs.add_argument("--json", action="store_true", help="machine-readable output")
    trs.set_defaults(func=_translations)

    imp = sub.add_parser(
        "impact",
        help="what a change to some files touches, and the probes to run",
        description=(
            "The features owning the files, every feature importing them (directly "
            "or not), their pages, and the probes that visit those pages — a probe "
            "imports one of these features or names the fixed start of one of "
            "their routes. Executes the app's code."
        ),
    )
    imp.add_argument("target", help="the application (`module:attribute`)")
    imp.add_argument("files", nargs="+", metavar="FILE", help="the files changed")
    imp.add_argument(
        "--probes", default=None, metavar="DIRECTORY",
        help="where the probes are (default: tests/probes next to the app)",
    )
    imp.add_argument("--json", action="store_true", help="machine-readable output")
    imp.set_defaults(func=_impact)

    prb = sub.add_parser(
        "probe",
        help="probe a running app in a real browser",
        description=(
            "Serve the app on a free port (or --port), open one or more browser "
            "windows, signed in with --login if the screens are behind a sign-in, "
            "then scan for overflow, keyboard navigation, JavaScript errors, failed "
            "requests, a second viewport size, and both themes, and print one "
            "verdict block. Returns a non-zero status if any check fails. "
            + PROBE_INSTALL.replace("`bretzel probe` drives a real browser. ", "")
        ),
    )
    prb.add_argument("target", help="application to probe (`module:attribute`)")
    prb.add_argument(
        "--route",
        action="append",
        default=[],
        metavar="PATH",
        help="route to visit (repeatable; default: /)",
    )
    prb.add_argument(
        "--windows", type=int, default=1,
        help="number of windows (separate browser contexts and sessions)",
    )
    prb.add_argument(
        "--size", default=(1280, 700), type=_parse_size,
        help="viewport size (default: 1280x700, the smallest plausible size)",
    )
    prb.add_argument("--headed", action="store_true", help="show the browser window")
    prb.add_argument("--out", default=None, metavar="DIRECTORY", help="screenshot directory")
    prb.add_argument(
        "--subprocess",
        action="store_true",
        help="serve the app in another process (live state inspection is unavailable)",
    )
    prb.add_argument(
        "--port", type=int, default=None,
        help="serve the app on this port (default: a free one)",
    )
    prb.add_argument(
        "--login", default=None, metavar="USER",
        help="open every window signed in as USER, as `auth.login(USER)` would "
             "(needs the default thread mode)",
    )
    prb.set_defaults(func=_probe)
    return parser


def _from_the_app(exc: BaseException) -> TracebackType | None:
    """The traceback from the first line of the app's own code on, or
    ``None`` when the command itself raised (a wrong target, a folder that
    exists): there, the sentence is the whole story."""
    # The first frame is `main`, named `__main__` under `python -m`.
    tb = exc.__traceback__ and exc.__traceback__.tb_next
    while tb is not None:
        package = tb.tb_frame.f_globals.get("__name__", "").partition(".")[0]
        if package != "bretzel" and package not in sys.stdlib_module_names:
            return tb
        tb = tb.tb_next
    return None


def main(argv: list[str] | None = None) -> int:
    _force_utf8_output()
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (NotImplementedError, KeyError, ValueError, ImportError) as exc:
        if (tb := _from_the_app(exc)) is not None:
            # `KeyError: 'X'` alone says neither the file nor the line.
            traceback.print_exception(type(exc), exc, tb)
        else:
            # ``str`` of a KeyError is its key's repr, quotes included.
            said = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
            print(said, file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover — entry point
    raise SystemExit(main())
