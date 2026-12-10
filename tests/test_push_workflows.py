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
import subprocess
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
    # Round 73 evaluates the filters, so the boundary moved: what is still not recomputed is
    # whether a run is created once a workflow is eligible. The file has to keep saying that.
    assert "upper bound" in doc["boundary"]
    assert "still not recomputed" in doc["boundary"], (
        "the file must say what the evaluator cannot know: eligibility is not a run")
    # The specific confusion of round 71, written down where the next reader will meet it.
    assert measured["run_ids"]["CI"] != measured["run_ids"]["Case record schema"]
    assert "CI" in measured["names"]


def test_the_ci_workflow_is_among_the_declared_ones():
    """If this ever fails the branch has no CI on push, which is a decision, not a drift."""
    assert "CI" in _record()["declared"]


# Round 73: the declaration became a prediction.
#
# Round 72 recorded "16 workflows declare push; one push started 6". That gap was honest but
# useless: it said the record could not tell you which six. Evaluating the filters closes it -
# and the check is falsifiable, because two real pushes with their real changed-path lists are
# in the record, next to the run ids GitHub created.

BRANCH = "feat/verifiable-by-a-stranger-r2"


def test_predictions_reproduce_the_runs_github_created():
    doc = _record()
    preds = doc["predictions"]
    assert len(preds) >= 2, "two pushes were the minimum that made this a record; round 74 added a third"
    for entry in preds:
        names = workflows_on_push.predict(entry["branch"], entry["changed_paths"])
        assert names == sorted(entry["predicted"]), "the record and the evaluator disagree"
        assert names == sorted(entry["measured_names"]), (
            "predicted %s, GitHub created %s" % (names, sorted(entry["measured_names"])))
        assert entry["agrees"] is True
        assert entry["runs_created"] == len(names)
        assert len(entry["changed_paths"]) > 0
        assert "git diff --name-only" in entry["changed_path_source"]


def test_the_gap_between_declared_and_predicted_is_explained_by_filters():
    doc = _record()
    predicted = set(doc["predictions"][0]["predicted"])
    declared = set(doc["declared"])
    assert declared - predicted, "the upper bound must be larger than the prediction, or nothing was filtered"
    for name in declared - predicted:
        assert name not in predicted
    # And the ones that drop out are the ones whose filters say so: tags-only, main-only, paths-only.
    assert {"Publish to PyPI", "Release lab bundle", "draft-xml"} <= declared - predicted


def test_a_branch_push_does_not_run_tag_only_workflows():
    names = workflows_on_push.predict(BRANCH, ["README.md"])
    assert "Publish to PyPI" not in names
    tags = workflows_on_push.predict("main", ["README.md"], tag="v0.5.9")
    assert "Publish to PyPI" in tags and "Publish MCP to Official Registry" in tags
    assert workflows_on_push.predict("main", ["README.md"], tag="0.5.9") == [] or \
        "Publish to PyPI" not in workflows_on_push.predict("main", ["README.md"], tag="0.5.9")


def test_a_paths_only_workflow_needs_a_matching_path():
    plain = workflows_on_push.predict("main", ["README.md"])
    assert "draft-xml" not in plain
    with_draft = workflows_on_push.predict("main", ["README.md", "drafts/x.md"])
    assert "draft-xml" in with_draft


def test_main_runs_more_workflows_than_the_branch_and_the_record_says_so():
    doc = _record()
    preview = doc["main_push_preview"]
    assert workflows_on_push.predict(preview["branch"], preview["changed_paths"]) == preview["names"]
    assert len(preview["names"]) > len(doc["predictions"][0]["predicted"])


def test_glob_semantics_are_githubs_not_shells():
    assert workflows_on_push._glob("feat/**").match(BRANCH)
    assert workflows_on_push._glob("v*").match("v0.5.9")
    assert not workflows_on_push._glob("*.md").match("docs/a.md"), "`*` stops at `/`"
    assert workflows_on_push._glob("docs/**").match("docs/a/b.md")
    assert workflows_on_push._glob("a/**/b").match("a/b")
    assert workflows_on_push._glob("a/**/b").match("a/x/y/b")


def test_negation_subtracts():
    assert workflows_on_push.matches(["docs/**"], "docs/a.md")
    assert not workflows_on_push.matches(["docs/**", "!docs/a.md"], "docs/a.md")
    assert workflows_on_push.matches(["docs/**", "!docs/a.md"], "docs/b.md")
    assert not workflows_on_push.matches(["docs/**"], "README.md")


def test_the_cli_answers_the_same_question_as_the_function(tmp_path):
    listing = tmp_path / "paths.txt"
    listing.write_text("README.md\n", encoding="utf-8")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "workflows_on_push.py"),
                          "--for-push", "--branch", "main", "--paths", str(listing)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "%d workflow(s)" % len(workflows_on_push.predict("main", ["README.md"])) in out.stdout


# Round 74: the prediction was wrong once, and that is the round.
#
# A probe tag (`probe-74-round74`, deliberately not matching `v*`, so nothing was published) was
# pushed to the same head. The evaluator predicted 2 runs; GitHub started 3. The third was
# `draft-xml`, whose only filter is `paths` - because GitHub does not evaluate paths for tag pushes.
# The rule was fixed and the miss is kept in the record rather than quietly overwritten.


def test_the_tag_probe_keeps_the_prediction_that_was_wrong():
    doc = _record()
    probe = doc["tag_probe"]
    assert probe["predicted_count_before"] == 2
    assert len(probe["measured_names"]) == 3
    assert probe["runs_created"] == 3
    assert "paths" in probe["why_the_first_prediction_was_wrong"]
    assert "draft-xml" in probe["measured_names"]


def test_a_tag_push_runs_the_paths_only_workflow():
    doc = _record()
    probe = doc["tag_probe"]
    names = workflows_on_push.predict("", [], tag=probe["tag"])
    assert names == sorted(probe["measured_names"]), (
        "predicted %s, GitHub started %s" % (names, sorted(probe["measured_names"])))
    assert "draft-xml" in names, "paths are not evaluated for tags"


def test_a_tag_that_matches_nothing_in_the_tree_still_runs_the_bare_push_ones():
    names = workflows_on_push.predict("", [], tag="v9.9.9")
    bare = {"codeql-sast", "manifest-verify demo", "draft-xml"}
    assert bare <= set(names)
    assert "Publish to PyPI" in names, "v* matches"
    assert "CI" not in names, "CI is branches-only"


def test_the_third_and_fourth_branch_predictions_are_now_in_the_record():
    doc = _record()
    preds = doc["predictions"]
    assert len(preds) >= 5, "round 75's push is the fourth; a record that stops at three is a record of a coincidence"
    assert preds[2]["head"] == "fd687b3"
    assert preds[3]["head"] == "faab88c"
    # Round 77: round 76's own push, the one round 76 shipped without waiting for. Five
    # predictions but six runs and no counter-example would still be a record of agreement;
    # this entry is the first one whose CI outcome round 77 could read before writing it down.
    assert preds[-1]["head"] == "465deba"
    assert preds[-1]["run_ids"]["CI"] == 48442137080
    for entry in preds:
        names = workflows_on_push.predict(entry["branch"], entry["changed_paths"])
        assert names == sorted(entry["measured_names"]), entry["head"]
