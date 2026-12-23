"""How many processes a bare ``pytest`` uses — ``-n auto`` is in addopts.

Measured on 2026-11-03, fast suite, 14 cores: 10–13 min on one process,
3 min 21 s on 8, 5 min on 14 — past 8 the workers fight for the disk and
the imports, and every one re-pays the session fixtures (the playground's
pages, the source sweeps). Hence a ceiling, not the core count.

The heavy suites stay on ONE process unless asked (``-m audit -n 4``):
each test boots a server or a browser, and under load the probes fail
with « the server did not start within 30 seconds » — a symptom of the
machine, not of the code.

The memory bounds the count too. A worker grows over the run: the kernel
of server-test (6 cores, 7.3 GB) killed one at 1.6 GB on 2026-12-08, and
six of them could not fit. xdist then hangs on the replacement worker
(``KeyError: <WorkerController>``) and the run holds the host's lock for
hours. So a worker gets 1.6 GB of the memory free at the start.
Sharing the work does not lighten a worker: given half the files, it still
reaches 1.5 GB (2026-12-22), since both halves read the same sources.
"""

from __future__ import annotations

import os

import pytest

#: Past this, the run gets slower (measured above).
_CEILING = 8

_HEAVY = ("e2e", "browser", "audit", "probes")

#: What one worker reaches by the end of the fast suite (measured above).
_WORKER_BYTES = 1.6 * 2**30


def _workers_that_fit() -> int | None:
    """How many workers the free memory holds; ``None`` where it can't be read."""
    try:
        with open("/proc/meminfo", encoding="ascii") as meminfo:
            for line in meminfo:
                if line.startswith("MemAvailable:"):
                    return max(1, int(int(line.split()[1]) * 1024 // _WORKER_BYTES))
    except OSError:
        pass
    return None


def pytest_xdist_auto_num_workers(config) -> int:
    markexpr = config.getoption("markexpr", "") or ""
    if any(marker in markexpr for marker in _HEAVY) and "not " not in markexpr:
        return 0
    return min(_CEILING, os.cpu_count() or 1, _workers_that_fit() or _CEILING)


@pytest.fixture(autouse=True)
def _bretzel_mode_is_put_back():
    """``BRETZEL_MODE`` as the test found it.

    ``bretzel dev`` (``cli/commands/project.run_project``) sets it to
    ``dev`` for the process, as it should for a real run. Called by a
    test, it stayed set for every test the same worker ran next: an app
    built without ``mode=`` became a dev app, and since dev mode answers
    only local names (``middleware/host.py``), a test reaching it by
    ``app.example.com`` got a 400 — red or green by test order
    (2026-11-07)."""
    before = os.environ.get("BRETZEL_MODE")
    yield
    if before is None:
        os.environ.pop("BRETZEL_MODE", None)
    else:
        os.environ["BRETZEL_MODE"] = before
