# Bretzel for Claude Code

Build Python web apps with Claude Code, the mockup-first way. Ask for a
screen: Claude draws a real mockup of it, made of the very Bretzel
components the app will ship, on invented data. You look at the
screenshots and change your mind in seconds. Once you approve, the same
file is wired to your data — nothing is redrawn.

[Bretzel](https://bretzel-py.dev) is a server-driven Python web framework:
pages, forms, tables and dashboards in Python, without writing JavaScript.

## What the plugin adds

Two skills — instructions for Claude, nothing that runs on its own:

- **`bretzel`** — how Claude works on a Bretzel app: the exact API read
  from `bretzel describe` rather than guessed, and the app checked with
  `bretzel check` and `bretzel probe` before it says the work is done.
- **`bretzel-screen`** — a new screen in three steps: a mockup on invented
  data, your approval from screenshots, then the working screen.

The commands the skills ask Claude to run are Bretzel's own command line
(`bretzel describe`, `bretzel check`, `bretzel probe`, `bretzel dev`),
installed with the package. They run on your machine, on your project;
the probe opens your app in a local browser. Claude reads the public
documentation at https://docs.bretzel-py.dev when it needs an example.
Nothing from your project is sent anywhere by the plugin.

Want `bretzel check` to run by itself on every file Claude writes? Install
the companion plugin `bretzel-tools` from the same repository (below).

## Install

From Claude's plugin directory, or from the repository:

```bash
pip install bretzel
claude plugin marketplace add JeanHoccart/bretzel
claude plugin install bretzel@bretzel
claude plugin install bretzel-tools@bretzel   # optional: the automatic check
```

Then, in a project folder: "Make me an app to track the repairs of my bike
shop".

## Requirements

Python 3.12 or later, Claude Code, and Bretzel installed in the project's
environment (`.venv`, `venv` or the active virtualenv).

## Links

- Documentation: https://docs.bretzel-py.dev
- The components: https://ui.bretzel-py.dev
- A live app, shared between users: https://demo.bretzel-py.dev
- Source and issues: https://github.com/JeanHoccart/bretzel

MIT licensed — see `LICENSE`.
