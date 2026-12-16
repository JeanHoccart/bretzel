"""The probe — serves the app, opens the windows, records the findings.

The harness supplies the AXES, the probe supplies the SCENARIO. That is
the module's reason to exist: in ``tests/probes/``, 146 files and 21 898
lines rewrote the axes by hand — 75 opened Playwright, 64 started the
server, 66 redefined their own ``check``.
"""

from __future__ import annotations

import contextlib
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bretzel.probe._browser import contexts
from bretzel.probe._server import serve as _serve_app
from bretzel.probe._sweep import sweep
from bretzel.probe._window import Seen, Window

__all__ = ["Probe", "Net", "ProbeFailedError", "ScopeNotReadableError", "probe"]


class ProbeFailedError(AssertionError):
    """Raised when at least one browser probe check fails."""


class ScopeNotReadableError(LookupError):
    """Raised when a probe cannot inspect the requested state scope."""


class Net:
    """Record the network cost of a browser interaction."""

    def __init__(self) -> None:
        self._done = False
        self._seen: tuple[Seen, ...] = ()

    def _close(self, seen: tuple[Seen, ...]) -> None:
        self._seen, self._done = seen, True

    def _guard(self) -> None:
        if not self._done:
            raise RuntimeError(
                "the request count can only be read AFTER the "
                "`with p.requests() as net:` block — during it, the gesture "
                "is not finished."
            )

    @property
    def total(self) -> int:
        self._guard()
        return len(self._seen)

    @property
    def urls(self) -> tuple[str, ...]:
        self._guard()
        return tuple(s.url for s in self._seen)

    @property
    def methods(self) -> tuple[str, ...]:
        self._guard()
        return tuple(s.method for s in self._seen)

    @property
    def kinds(self) -> tuple[str, ...]:
        self._guard()
        return tuple(s.kind for s in self._seen)

    def __repr__(self) -> str:
        if not self._done:
            return "Net(en cours)"
        return f"Net({self.total} requests: {', '.join(self.urls) or '—'})"


def say(line: str) -> None:
    """Print, whatever happens to the console's encoding.

    A probe launched by hand reconfigures its output to UTF-8; a probe
    collected by ``pytest`` has reconfigured nothing at all, and the
    Windows console is in cp1252. Without this, a finding name carrying
    a "①" brings the scenario down on a ``UnicodeEncodeError`` — from
    ``print``, that is to say from the line that was meant to REPORT.

    Replacement is preferable to silence: the verdict stays readable,
    only the character that does not pass becomes a "?".
    """
    try:
        print(line)
    except UnicodeEncodeError:
        codec = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(codec, "replace").decode(codec))


@dataclass(frozen=True, slots=True)
class Verdict:
    name: str
    ok: bool
    detail: str


class Probe:
    def __init__(
        self,
        base_url: str,
        windows: tuple[Window, ...],
        *,
        size: tuple[int, int],
        out: Path,
        app: Any,
    ) -> None:
        self.base_url = base_url
        self.windows = windows
        self.size = size
        self.out = out
        self._app = app
        self._verdicts: list[Verdict] = []

    # ── constater ─────────────────────────────────────────────────────
    def check(self, name: str, ok: bool, detail: object = "") -> None:
        text = "" if ok else str(detail)
        self._verdicts.append(Verdict(name, bool(ok), text))
        mark = "PASS" if ok else "FAIL"
        say(f"  [{mark}] {name}" + (f" — {text}" if text else ""))

    @property
    def failures(self) -> tuple[Verdict, ...]:
        return tuple(v for v in self._verdicts if not v.ok)

    # ── attendre ──────────────────────────────────────────────────────
    def settle(self, *, timeout: float = 5.0) -> None:
        """Wait for every probe window to reach a stable state."""
        for window in self.windows:
            window.settle(timeout=timeout)

    def hold(self, seconds: float) -> None:
        """Wait deliberately for the requested duration."""
        time.sleep(seconds)

    # ── measuring the network ─────────────────────────────────────────
    @contextlib.contextmanager
    def requests(self) -> Iterator[Net]:
        """Return the network requests made by the current probe gesture."""
        marks = [(w, w.mark()) for w in self.windows]
        net = Net()
        try:
            yield net
            self.settle()
        finally:
            net._close(tuple(s for w, m in marks for s in w.since(m)))

    # ── signing a window in ───────────────────────────────────────────
    def login(self, user_id: str, *, window: Window | None = None) -> None:
        """Sign every window — or ``window`` — in as ``user_id``.

        The window gets the cookies ``auth.login(user_id)`` would have set,
        in a fresh session: the next page it opens is the signed-in one.
        Like ``auth.login``, nothing is checked — the proof (a password, a
        door) is the app's, and the probe skips it to reach the screens
        behind it. An app that names its users through ``@auth.source``
        only (a header, a proxy) is not reached this way.
        """
        from bretzel.server.auth import identity_cookies

        app = self._in_process("login()")
        cookies = identity_cookies(app.config, user_id)
        for target in (window,) if window is not None else self.windows:
            target.page.context.add_cookies([
                {"name": name, "value": value, "url": self.base_url,
                 "httpOnly": True, "sameSite": "Lax"}
                for name, value in cookies.items()
            ])

    # ── reading what the SERVER believes ──────────────────────────────
    def state[S](self, klass: type[S], *, of: Window | None = None) -> S:
        """Return the state the server holds at the current instant.

        An ``AppState`` needs nothing; a ``SessionState`` or a ``UserState``
        is the one of the window ``of=`` — its session, its signed-in user
        — read from its cookies as the app reads them. A ``PageState`` is
        indexed by a render, which no window names: it is refused.
        """
        from bretzel.state import StateRegistry
        from bretzel.state.scopes import AUDIENCES

        app = self._in_process("state()")
        scope = getattr(klass, "__scope__", None)
        if scope not in AUDIENCES:
            raise ScopeNotReadableError(
                f"{klass.__name__} is no server state of the app, the "
                "session or the user: a PageState is indexed by a render "
                "uuid, which no window names, and a ClientState lives in the "
                "browser. Read what the page shows."
            )
        session_id = user_id = None
        if scope != "app":
            if of is None:
                raise ScopeNotReadableError(
                    f"{klass.__name__} belongs to a session: say whose, "
                    "`p.state(…, of=p.windows[0])`."
                )
            session_id, user_id = self._identity_of(of, app)
            if session_id is None:
                raise ScopeNotReadableError(
                    f"window {of.name} has no session yet: open a page in it first."
                )
            if scope == "user" and user_id is None:
                raise ScopeNotReadableError(
                    f"window {of.name} is not signed in, so it has no "
                    f"{klass.__name__}: `p.login(…)` first."
                )

        backend = app.state_backend
        if backend is None:
            raise ScopeNotReadableError(
                "the app has no state backend yet — it is wired at "
                "startup, so before the lifespan there is nothing to read."
            )

        # ⚠️ We do NOT rewrite the hydration. ``try_sync_resolve``
        # composes the scope key, chooses between ``load_sync`` and the
        # loop, and builds through ``type.__call__`` — the metaclass
        # would intercept ``klass(...)`` and RESTART a hydration. A first
        # version of this body copied all three: that is exactly the
        # divergence ``_build`` carries the scar of.
        #
        # A throwaway registry is enough: it carries the window's identity
        # as the request's would, and its instance cache dies with it.
        resolved = StateRegistry(
            backend, session_id=session_id, user_id=user_id,
        ).try_sync_resolve(klass)
        # ``None`` = the backend carries nothing yet, so the state IS
        # its defaults. Outside a registry, ``klass()`` builds without
        # hydrating.
        return resolved if resolved is not None else klass()

    def _in_process(self, what: str) -> Any:
        """The app object — only thread mode has it in this process."""
        if self._app is None:
            raise ScopeNotReadableError(
                f"{what} needs thread mode: in subprocess mode the app "
                "lives elsewhere, with its keys and its state backend. "
                "Re-run without serve=\"subprocess\"."
            )
        return self._app

    def _identity_of(self, window: Window, app: Any) -> tuple[str | None, str | None]:
        """``(session id, user id)`` the window's cookies carry."""
        from bretzel.server.auth import identity_of_cookies

        jar = {c["name"]: c["value"] for c in window.page.context.cookies(self.base_url)}
        return identity_of_cookies(app.config, jar)

    # ── rendre le verdict ─────────────────────────────────────────────
    def report(self) -> None:
        total = len(self._verdicts)
        bad = self.failures
        say("")
        say(f"  {total - len(bad)}/{total} green — screenshots in {self.out}")
        for verdict in bad:
            say(f"  ROUGE  {verdict.name}" + (f" — {verdict.detail}" if verdict.detail else ""))


@contextlib.contextmanager
def probe(
    app: Any,
    *,
    windows: int = 1,
    size: tuple[int, int] = (1280, 700),
    headed: bool = False,
    out: Path | str | None = None,
    serve: str = "thread",
    port: int | None = None,
) -> Iterator[Probe]:
    """Serve an application, open browser windows, and run checks on exit.

    ``port`` serves it there instead of on a free port — for a machine
    where only some ports are open.
    """
    out_dir = (
        Path(out)
        if out
        else Path(".bretzel") / "probe" / time.strftime("%Y%m%d-%H%M%S")
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    with (
        _serve_app(app, mode=serve, port=port) as (base_url, served),
        contexts(windows, size=size, headed=headed) as ctxs,
    ):
        opened = tuple(
            Window(ctx.new_page(), base_url, out_dir, name=f"f{i + 1}")
            for i, ctx in enumerate(ctxs)
        )
        p = Probe(base_url, opened, size=size, out=out_dir, app=served)
        try:
            yield p
        except BaseException:
            # The scenario raised: we still return the findings already
            # recorded — they often say WHERE it broke — but we do not
            # sweep a page whose state we no longer know.
            p.report()
            raise
        sweep(p.windows, p.size, p.check)
        p.report()
        if p.failures:
            raise ProbeFailedError(f"{len(p.failures)} constat(s) rouge(s).")
