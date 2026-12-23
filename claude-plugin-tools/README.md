# Bretzel tools for Claude Code

What runs on your machine beside the [`bretzel`](../claude-plugin) plugin:
a check on every file Claude writes, and a measure of a screen's
composition. They live in their own plugin because they run programs;
the `bretzel` plugin itself holds only instructions.

## What it adds

- **A check on every file Claude writes** (hooks). `bretzel check` runs on
  each Python file of the project that uses Bretzel, whether Claude wrote
  it with an edit or from the shell, and once more before it hands back
  (once: a finding you decide to leave is not repeated at every answer). A
  mistake goes back to Claude while the file is still open in its mind.
  Each session is judged on the files it wrote: the hook keeps that list
  in the project's `.bretzel/sessions/` folder (dropped after a week
  without a write). It runs `python -m bretzel check` with the project's
  own interpreter, and stays silent where Bretzel is not installed.
- **The `bretzel-composition` skill.** A script that opens your local app
  in a headless browser and measures contrast, table headers, controls
  sticking out of a panel, colours written in the page and the grammar of
  the page column.

Nothing is sent over the network: the hook reads the project's files,
the script opens only the local address it is given.

## Install

```bash
pip install bretzel
claude plugin marketplace add JeanHoccart/bretzel
claude plugin install bretzel@bretzel
claude plugin install bretzel-tools@bretzel
```

## Requirements

Python 3.12 or later, Claude Code, and Bretzel installed in the project's
environment (`.venv`, `venv` or the active virtualenv). The hook needs only
the standard library; the composition script needs Playwright
(`pip install "bretzel[probe]"`).

MIT licensed — see `LICENSE`.
