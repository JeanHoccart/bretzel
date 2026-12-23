"""Hook: `bretzel check` on the Python files Claude writes, however it writes them.

Claude Code hands the event as JSON on stdin. Each session is judged on
what IT wrote: several sessions often share one folder, and judging the
folder's files by their date told a session to fix another's work — and
so to edit files someone else was writing. What a session wrote is kept
in ``.bretzel/sessions/<session>.files``:

- ``PostToolUse`` on Write/Edit/MultiEdit: the file the tool names;
- ``PreToolUse`` on Bash/PowerShell: marks when the command starts, one
  mark per command (``tool_use_id``, which the two events share);
- ``PostToolUse`` on Bash/PowerShell: the project's files changed since
  that mark — what the command wrote. An agent writes files from the
  shell as often as with Write — a here-string, a heredoc — and a hook
  that only listened to Write saw almost none of them;
- ``Stop``: every file the session wrote since its last ``Stop``, before
  the agent hands back. Told once: a finding left as it is (another
  session's file, a choice of the user's) does not hold up every answer
  that follows, and the file is judged again when the session writes it
  again. Claude Code sets ``stop_hook_active`` when the agent is already
  answering this hook: the second time, it is let through.

Its limits: a command without a mark judges nothing (no guess at when it
began); a file a background command writes after it returned is not
seen; a file another session writes while a command of this one runs —
or waits for permission, the mark being set before the prompt — is left
to that session when it already has it on its list, and taken for this
command's otherwise: told at most twice, after the command and at the end.

A file Git sees as unchanged since the last commit is not judged: put
back as it was, it leaves nothing of the session's own.

Only files of the project that import Bretzel are checked, with the
project's own interpreter (`.venv`, `venv`, the active virtualenv), where
the app's Bretzel version is installed. Clean: silent. A finding: printed
on stderr with exit code 2, which Claude Code feeds back to the model, so
the mistake is fixed while the file is still open in its mind. Where no
interpreter has Bretzel, the hook stays silent: it never blocks a project
it cannot judge. Standard library only.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

#: Folders that are not the project's own code — beside every dot folder
#: (``.venv``, ``.git``, ``.bretzel``), which the walk skips by its name.
SKIPPED = {"venv", "env", "__pycache__", "node_modules", "site-packages", "build", "dist"}
SESSIONS = Path(".bretzel") / "sessions"
#: A session's records are dropped after a week without a write.
KEPT_S = 7 * 24 * 3600
#: A command's mark outlives the longest command Claude Code runs (10 min).
MARK_KEPT_S = 3600
SHELLS = {"Bash", "PowerShell"}


def interpreters(project: Path) -> list[str]:
    found = []
    for folder in (".venv", "venv", "env"):
        for tail in ("bin/python", "Scripts/python.exe"):
            candidate = project / folder / tail
            if candidate.is_file():
                found.append(str(candidate))
    if virtual := os.environ.get("VIRTUAL_ENV"):
        for tail in ("bin/python", "Scripts/python.exe"):
            if (Path(virtual) / tail).is_file():
                found.append(str(Path(virtual) / tail))
    found.append(sys.executable)
    return list(dict.fromkeys(found))


def uses_bretzel(path: Path) -> bool:
    try:
        return "bretzel" in path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def project_files(project: Path, newer_than: float = 0.0) -> list[Path]:
    """The project's own ``.py`` files that use Bretzel, changed at or after
    ``newer_than`` (a timestamp). At or after: Windows stamps a file and the
    mark written in the same tick with the same time, and a strict
    comparison passed over the file."""
    found = []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIPPED and not d.startswith(".")]
        for name in files:
            path = Path(root) / name
            if name.endswith(".py") and path.stat().st_mtime >= newer_than and uses_bretzel(path):
                found.append(path)
    return sorted(found)


def file_name(value: object, default: str) -> str:
    return re.sub(r"[^\w-]", "", str(value or "")) or default


def session_path(project: Path, call: dict, suffix: str) -> Path:
    return project / SESSIONS / f"{file_name(call.get('session_id'), 'unknown')}{suffix}"


def command_mark(project: Path, call: dict) -> Path:
    """Where a shell command's start is marked: its own file, so that two
    commands running side by side keep two marks."""
    return session_path(project, call, f".{file_name(call.get('tool_use_id'), 'shell')}.since")


def record(project: Path, call: dict, files: list[Path]) -> None:
    """Add ``files`` to what the session wrote."""
    if not files:
        return
    target = session_path(project, call, ".files")
    with contextlib.suppress(OSError):
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as out:
            out.writelines(f"{path}\n" for path in files)


def recorded(project: Path, call: dict) -> list[Path]:
    """What the session wrote since it last ended a turn, that still exists
    and uses Bretzel. The list is then set aside (``.told``): still its
    own for the other sessions, no longer judged."""
    record = session_path(project, call, ".files")
    try:
        lines = record.read_text(encoding="utf-8").splitlines()
        os.replace(record, record.with_suffix(".told"))
    except OSError:
        return []
    paths = (Path(line) for line in dict.fromkeys(lines) if line)
    return sorted(p for p in paths if p.is_file() and uses_bretzel(p))


def forget_idle_sessions(project: Path) -> None:
    """Drop the records of idle sessions, and the marks of commands that
    never ended (refused, interrupted)."""
    now = time.time()
    try:
        entries = list((project / SESSIONS).iterdir())
    except OSError:
        return
    for entry in entries:
        kept = MARK_KEPT_S if entry.suffix == ".since" else KEPT_S
        with contextlib.suppress(OSError):
            if entry.stat().st_mtime < now - kept:
                entry.unlink()


def start_command(project: Path, call: dict) -> None:
    mark = command_mark(project, call)
    with contextlib.suppress(OSError):
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.touch()


def others_files(project: Path, call: dict, since: float) -> set[Path]:
    """What the other sessions wrote, for those that wrote since ``since``."""
    own = session_path(project, call, "").name
    found: set[Path] = set()
    with contextlib.suppress(OSError):
        for entry in (project / SESSIONS).iterdir():
            if (entry.suffix in (".files", ".told") and entry.stem != own
                    and entry.stat().st_mtime >= since):
                found.update(map(Path, entry.read_text(encoding="utf-8").splitlines()))
    return found


def written_by_command(project: Path, call: dict) -> list[Path]:
    """The files changed since the command's mark, less those another session
    wrote meanwhile; none without a mark."""
    mark = command_mark(project, call)
    try:
        since = mark.stat().st_mtime
    except OSError:
        return []
    theirs = others_files(project, call, since)
    files = [f for f in project_files(project, newer_than=since) if f not in theirs]
    with contextlib.suppress(OSError):
        mark.unlink()
    return files


def written_file(call: dict, project: Path) -> list[Path]:
    """The file a Write/Edit names — no walk: the tool says which one."""
    raw = (call.get("tool_input") or {}).get("file_path") or ""
    if not raw.endswith(".py"):
        return []
    path = Path(raw).resolve()
    try:
        path.relative_to(project)
    except ValueError:
        return []
    return [path] if uses_bretzel(path) else []


def still_changed(project: Path, files: list[Path]) -> list[Path]:
    """``files`` less those Git sees as unchanged since the last commit. A file
    the session opened and put back as it was leaves nothing of its own: its
    findings, if any, were there before, and asking to fix them sends the
    session into code it was not asked to touch. Outside a Git repository,
    every file stays."""
    if not files:
        return files

    def git(*args: str) -> subprocess.CompletedProcess[str] | None:
        try:
            return subprocess.run(["git", *args], cwd=project, capture_output=True, text=True,
                                  encoding="utf-8", timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            return None

    # ``-z``: paths as they are (no quoting of accented names);
    # ``--ignored``: a file Git ignores is not « unchanged », it is untracked.
    done = git("status", "--porcelain", "-z", "--no-renames", "--ignored", "--", *map(str, files))
    if done is None or done.returncode != 0:
        return files
    if not done.stdout:
        return []
    top = git("rev-parse", "--show-toplevel")
    root = Path(top.stdout.strip()) if top and top.returncode == 0 else project
    dirty = {(root / entry[3:]).resolve() for entry in done.stdout.split("\0") if entry}
    return [f for f in files if f.resolve() in dirty]


def check(project: Path, files: list[Path]) -> str:
    """The findings of ``bretzel check`` on ``files``, or ``""``."""
    for python in interpreters(project):
        try:
            done = subprocess.run(
                [python, "-m", "bretzel", "check", *map(str, files)],
                # Two interpreters at most fit in the hook's 120 s.
                cwd=project, capture_output=True, text=True, encoding="utf-8", timeout=55,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if "No module named bretzel" in done.stderr:
            continue
        return done.stdout if done.returncode == 1 and "finding" in done.stdout else ""
    return ""


def main() -> int:
    sys.stderr.reconfigure(encoding="utf-8")  # the report holds « → » and « … »
    try:
        call = json.load(sys.stdin)
    except ValueError:
        return 0
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd") or os.getcwd()).resolve()
    event = call.get("hook_event_name", "PostToolUse")
    if event == "PreToolUse":
        # Never exit 2 here: on PreToolUse it would block the command.
        if call.get("tool_name") in SHELLS:
            start_command(project, call)
        return 0
    if event == "Stop":
        if call.get("stop_hook_active"):
            return 0
        forget_idle_sessions(project)
        files = recorded(project, call)
        intro = "Before you finish: bretzel check found something in what this session wrote — fix it:"
    elif call.get("tool_name") in SHELLS:
        files = written_by_command(project, call)
        record(project, call, files)
        intro = "bretzel check found something in a file this command wrote — fix it now:"
    else:
        files = written_file(call, project)
        record(project, call, files)
        intro = "bretzel check found something in what you just wrote — fix it now:"
    files = still_changed(project, files)
    if not files:
        return 0
    report = check(project, files)
    if report:
        print(f"{intro}\n{report}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
