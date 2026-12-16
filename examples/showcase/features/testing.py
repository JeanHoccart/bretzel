"""``/testing`` — an app, its test, and that test run here, live.

``Visitor`` (``bretzel.testing``) is a person using the app inside the
test's process: it opens a page, fills, clicks and reads the screen, with
no browser. This page shows a small app, the test that drives it, and a
button that runs that test on the server, gesture by gesture — then a test
with a wrong name, to show what Visitor answers when the page has no such
button.

The code shown IS the code that runs: each test is read with
``source_of`` and run by :func:`run_test` against ``todo_app``.
"""

import inspect
import threading
import time
import traceback
from functools import partial

from bretzel import Bretzel, refreshable, ui
from bretzel import page as route
from bretzel.state import PageState, field
from bretzel.testing import Visitor, VisitorError
from examples.showcase.lib.example import source_of

SUMMARY = ("Visitor opens a page, fills, clicks and reads the screen in plain "
           "Python — no browser. Run a test right here.")


class Todo(PageState):
    title: str = field(default="")
    tasks: list[str] = field(default_factory=list)


def add_task(todo: Todo) -> None:
    if todo.title.strip():
        todo.tasks = [*todo.tasks, todo.title.strip()]
        todo.title = ""


@refreshable
def todo_list() -> None:
    todo = Todo()
    with ui.vstack(gap="md", classes="w-full"):
        with ui.form(on_submit=add_task), ui.hstack(align="end"):
            with ui.form_field(label="Task", classes="flex-1"):
                ui.input(value=todo.title, placeholder="Buy bread")
            ui.button("Add", type="submit", icon_left="plus")
        for task in todo.tasks:
            ui.checkbox(label=task)
        if not todo.tasks:
            ui.text("No task yet", color="muted")


def tasks_page() -> None:
    todo_list()


#: The app under test: the very list shown on this page, on its own. No
#: style sheet to compile at each start (``css="browser"``): Visitor
#: reads no CSS, and the click would wait for it.
todo_app = Bretzel(title="Tasks", secret_key="showcase-visitor-demo-key-0123456789",
                   css="browser")
todo_app.include(route("/")(tasks_page))


def test_adding_a_task() -> None:
    with Visitor(todo_app) as v:
        v.open("/")
        v.should_see("No task yet")
        v.fill("Task", "Buy bread")
        v.click("Add")
        v.should_see("Buy bread")
        v.should_not_see("No task yet")


def test_with_a_wrong_name() -> None:
    with Visitor(todo_app) as v:
        v.open("/")
        v.fill("Task", "Buy bread")
        v.click("Add task")
        v.should_see("Buy bread")


TESTS = {test.__name__: test for test in (test_adding_a_task, test_with_a_wrong_name)}


class Runs(PageState):
    #: Per test: the gestures with their outcome, the error, the time.
    results: dict[str, dict] = field(default_factory=dict)


def gestures_of(test: object) -> list[tuple[int, str]]:
    """``(line number, source)`` of each ``v.…`` line of the test."""
    lines, first = inspect.getsourcelines(test)  # type: ignore[arg-type]
    return [(first + offset, line.strip()) for offset, line in enumerate(lines)
            if line.strip().startswith("v.")]


def failed_line(error: BaseException, test: object) -> int:
    """The line of ``test`` the error was raised from."""
    lines = [frame.lineno for frame in traceback.extract_tb(error.__traceback__)
             if frame.name == test.__name__]  # type: ignore[attr-defined]
    return lines[-1] if lines else 0


#: One run at a time: each starts ``todo_app`` and stops it, and the
#: visitor's server is one per app — this is a public page, two clicks queue.
ONE_RUN_AT_A_TIME = threading.Lock()


def run(name: str) -> dict:
    """Run the test ``name``: each gesture with its outcome, the error, the time."""
    test = TESTS[name]
    with ONE_RUN_AT_A_TIME:
        started = time.perf_counter()
        try:
            test()
            error, failed_at = "", 0
        except VisitorError as failure:
            error, failed_at = str(failure), failed_line(failure, test)
        took = round((time.perf_counter() - started) * 1000)
    steps = [{"gesture": gesture,
              "state": "passed" if not failed_at or line < failed_at
              else "failed" if line == failed_at else "skipped"}
             for line, gesture in gestures_of(test)]
    return {"steps": steps, "error": error, "ms": took}


def run_test(name: str, runs: Runs) -> None:
    runs.results = {**runs.results, name: run(name)}


STEP_LOOK = {
    "passed": ("circle-check", "success"),
    "failed": ("circle-x", "error"),
    "skipped": ("circle-dashed", "muted"),
}


def outcome(test: object) -> None:
    """The last run of ``test``: each gesture, then the verdict."""
    result = Runs().results.get(test.__name__)  # type: ignore[attr-defined]
    if result is None:
        ui.text("Not run yet.", size="sm", color="muted")
        return
    with ui.vstack(gap="xs", classes="w-full"):
        for step in result["steps"]:
            icon, color = STEP_LOOK[step["state"]]
            with ui.hstack(gap="sm"):
                ui.icon(icon, color=color, size="sm")
                ui.text(step["gesture"], size="sm", classes="font-mono")
        if result["error"]:
            ui.code(result["error"], lang="text", classes="w-full mt-2")
        else:
            ui.text(f"Passed in {result['ms']} ms — the app started, "
                    "then every gesture, without a browser.",
                    size="sm", color="success", classes="mt-2")


# A zone takes no parameter: one per test.
@refreshable
def passing_outcome() -> None:
    outcome(test_adding_a_task)


@refreshable
def failing_outcome() -> None:
    outcome(test_with_a_wrong_name)


def test_panel(test: object, label: str, zone: object) -> None:
    with ui.card(padding="lg"), ui.vstack(gap="md", align="stretch"):
        ui.code(source_of(test), lang="python")
        with ui.hstack(gap="sm"):
            # The button carries the test's NAME: handler arguments travel
            # in the page, a function does not.
            ui.button(label, icon_left="play",
                      on_click=partial(run_test, test.__name__))  # type: ignore[attr-defined]
        zone()  # type: ignore[operator]


def page() -> None:
    # Not ``page_header``: it names ``ui.*`` members, and Visitor is not one.
    with ui.vstack(gap="sm"):
        ui.text("bretzel.testing.Visitor", size="sm", weight="medium",
                color="primary", classes="font-mono")
        ui.heading("Test your app without a browser", level=1, size="3xl")
        ui.text(SUMMARY, size="lg", color="muted", classes="max-w-2xl")
        ui.code("pip install 'bretzel[testing]'", lang="bash")

    with ui.vstack(gap="sm"):
        ui.heading("The app", level=2, size="xl")
        ui.text("A task list — try it. Its code is the code the test opens.",
                color="muted")
        with ui.grid(gap="lg", classes="lg:grid-cols-[2fr_3fr] items-start"):
            with ui.card(padding="lg"):
                todo_list()
            ui.code(source_of(Todo, add_task, todo_list), lang="python")

    with ui.vstack(gap="sm"):
        ui.heading("Its test", level=2, size="xl")
        ui.text("Elements are found the way a person finds them: a field by "
                "its label, a button by its text. Run it: it opens the app "
                "on the server and plays each gesture.", color="muted")
        test_panel(test_adding_a_task, "Run the test", passing_outcome)

    with ui.vstack(gap="sm"):
        ui.heading("When a name is wrong", level=2, size="xl")
        ui.text("The button says “Add”, not “Add task”. Visitor stops there "
                "and lists what the page does offer — a message written to "
                "be read by you, or by the AI that wrote the test.",
                color="muted")
        test_panel(test_with_a_wrong_name, "Run the failing test", failing_outcome)
