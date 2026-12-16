"""La page ``/testing`` de la vitrine exécute deux tests Visitor devant le
visiteur : l'un passe, l'autre s'arrête sur un nom faux. Si Visitor change
de comportement, la page montrerait le contraire de ce qu'elle annonce,
sans que rien ne rougisse : ce banc les rejoue comme la page.
"""

from __future__ import annotations

from examples.showcase.features.testing import run


def test_the_passing_test_passes_every_gesture() -> None:
    result = run("test_adding_a_task")
    assert result["error"] == ""
    assert {step["state"] for step in result["steps"]} == {"passed"}
    assert len(result["steps"]) == 6


def test_the_wrong_name_stops_on_its_click_and_lists_the_page() -> None:
    result = run("test_with_a_wrong_name")
    states = [(step["gesture"], step["state"]) for step in result["steps"]]
    assert states == [
        ('v.open("/")', "passed"),
        ('v.fill("Task", "Buy bread")', "passed"),
        ('v.click("Add task")', "failed"),
        ('v.should_see("Buy bread")', "skipped"),
    ]
    assert "'Add'" in result["error"], result["error"]

