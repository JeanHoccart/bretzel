# Bretzel for Claude Code

Build Python web apps with Claude Code, the mockup-first way. Ask for a
screen: Claude draws a real mockup of it, made of the very Bretzel
components the app will ship, on invented data. You look at the
screenshots and change your mind in seconds. Once you approve, the same
file is wired to your data — nothing is redrawn.

[Bretzel](https://bretzel-py.dev) is a server-driven Python web framework:
pages, forms, tables and dashboards in Python, without writing JavaScript.

## What the plugin adds

- **The `bretzel` skill** — how Claude works on a Bretzel app: the exact API
  read from `bretzel describe` rather than guessed, and the app checked
  before it says the work is done.
- **The `bretzel-screen` skill** — a new screen in three steps: a mockup on
  invented data, your approval from screenshots, then the working screen.
- **A check on every file Claude writes** — `bretzel check` runs on each
  Python file of the project that uses Bretzel, whether Claude wrote it with
  an edit or from the shell, and once more before it hands back. A mistake
  goes back to Claude while the file is still open in its mind. With the
  project's own interpreter; silent where Bretzel is not installed.

## Install

```bash
pip install bretzel
claude plugin marketplace add JeanHoccart/bretzel
claude plugin install bretzel@bretzel
```

Then, in a project folder: "Make me an app to track the repairs of my bike
shop".

## Requirements

Python 3.12 or later, Claude Code, and Bretzel installed in the project's
environment (`.venv`, `venv` or the active virtualenv). The hook needs only
the standard library.

## Links

- Documentation: https://docs.bretzel-py.dev
- The components: https://ui.bretzel-py.dev
- A live app, shared between users: https://demo.bretzel-py.dev
- Source and issues: https://github.com/JeanHoccart/bretzel

MIT licensed — see `LICENSE`.
