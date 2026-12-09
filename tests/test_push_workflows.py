"""One push starts more than one workflow, and which ones is a fact about the tree.

Round 71's mistake was ordinary: list runs on a branch, filter by `head_sha`, take the first,
read `success` - and call it the CI run. It was `Case record schema`, one job. `CI` was a
different run on the same head. Nothing was wrong with the data; the reader had no record of
the fact that a push starts several workflows.

So the declaration is now a file: `docs/push-workflows.json` holds the workflows that declare
a `push` trigger, the six that actually produced runs on head `e950f1d`, and the boundary
between the two. The declared list is recomputed here; the measured one cannot be, and the
file says so instead of pretending otherwise.
"""

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The sdist does not ship .github/workflows, so in an unpacked archive there is nothing to
# parse. Round 72 shipped this without the guard and `sdist-self-check` went red in CI:
# four assertions about a checkout, run where there is no checkout.
if not os.path.isdir(os.path.join(ROOT, ".github", "workflows")):
    pytest.skip("sdist does not ship .github/workflows; repo-only guard",
                allow_module_level=True)

sys.path.insert(0, os.path.join(ROOT, "tools"))

import workflows_on_push  # noqa: E402

RECORD = os.path.join(ROOT, "docs", "push-workflows.json")


def _record():
    with open(RECORD, encoding="utf-8") as fh:
        return json.load(fh)


def test_the_recorded_list_is_the_one_the_tree_declares():
    doc = _record()
    assert doc["schema"] == "uibc-push-workflows/1"
    now = set(workflows_on_push.workflows().values())
    assert sorted(doc["declared"]) == sorted(now), (
        "the set of workflows that declare a push trigger moved.\n"
        "  recorded, not in the tree: %s\n  in the tree, not recorded: %s"
        % (sorted(set(doc["declared"]) - now), sorted(now - set(doc["declared"]))))


def test_every_push_triggered_file_is_named_in_the_record():
    doc = _record()
    files = workflows_on_push.workflows()
    assert set(doc["files"]) == set(files), "the file-to-name map and the tree disagree"
    assert doc["count_declared"] == len(files)


def test_the_measured_push_is_a_subset_and_says_it_cannot_be_recomputed():
    doc = _record()
    measured = doc["measured_on_one_push"]
    assert set(measured["names"]) <= set(doc["declared"]), (
        "a workflow produced a run on head %s without declaring a push trigger" % measured["head"])
    assert len(measured["names"]) == measured["runs_created"]
    assert "cannot be recomputed" in doc["boundary"]
    assert "upper bound" in doc["boundary"], (
        "the file must say that declarations are not runs: filters are not evaluated here")
    # The specific confusion of round 71, written down where the next reader will meet it.
    assert measured["run_ids"]["CI"] != measured["run_ids"]["Case record schema"]
    assert "CI" in measured["names"]


def test_the_ci_workflow_is_among_the_declared_ones():
    """If this ever fails the branch has no CI on push, which is a decision, not a drift."""
    assert "CI" in _record()["declared"]
