"""A gate that only judges proposals never sees the commit that lands.

`docs/workflow-scope-dispositions.json` is produced by
`tools/check_workflow_scope.py`, which asks each workflow file whether it runs
automatically on the tree main becomes: `push` covering the default branch, or
`schedule`.  `pull_request` is the proposal, `workflow_dispatch` is a person
pressing a button -- neither fires when a merge lands.

The 2026-12-10 case: `.github/workflows/dco.yml` listened on pull_request only,
`#850` was squash-merged with a message carrying no `Signed-off-by:` trailer,
and all 28 checks on the PR were green.  `tools/check_dco.py` over the landed
range then reported `2 checked, 1 signed, 1 unsigned`.  This test file pins the
rule that would have named that file before the merge, and the two cases where
an exception is legitimate and must be written down.

These tests build their own trees (`--root`), because a test of a rule about
"this repository" cannot invent a workflow in the real one.
"""
import json
import os
import subprocess
import sys
import textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "check_workflow_scope.py")
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")


def _tree(tmp_path, files, keep=None):
    wdir = tmp_path / ".github" / "workflows"
    wdir.mkdir(parents=True)
    for name, body in files.items():
        (wdir / name).write_text(textwrap.dedent(body), encoding="utf-8")
    if keep is not None:
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "workflow-scope-dispositions.json").write_text(
            json.dumps({"format": "test", "reason_set_at": "2026-12-10",
                        "keep": keep}), encoding="utf-8")
    return tmp_path


def _run(root):
    proc = subprocess.run([sys.executable, TOOL, "--root", str(root), "--json"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else {}


PR_ONLY = """\
    name: proposal only
    on:
      pull_request:
        branches: ["main"]
    jobs:
      a:
        runs-on: ubuntu-latest
    """

PUSH_MAIN = """\
    name: lands
    on:
      push:
        branches: [main]
    jobs:
      a:
        runs-on: ubuntu-latest
    """

SCHEDULED = """\
    name: nightly
    on:
      schedule:
        - cron: "23 18 * * *"
    jobs:
      a:
        runs-on: ubuntu-latest
    """


def test_a_proposal_only_workflow_with_no_written_reason_is_red(tmp_path):
    root = _tree(tmp_path, {"pr.yml": PR_ONLY})
    code, report = _run(root)
    assert code == 8, report
    assert report["flagged"][0]["file"] == ".github/workflows/pr.yml"
    assert report["undocumented"] == [".github/workflows/pr.yml"]
    assert report["see_landing"] == 0


def test_the_same_workflow_with_a_written_reason_passes(tmp_path):
    root = _tree(tmp_path, {"pr.yml": PR_ONLY},
                 keep=[{"file": ".github/workflows/pr.yml",
                        "why": "the judge is the base tree; a push run has no "
                               "other side to take independently"}])
    code, report = _run(root)
    assert code == 0, report
    assert report["keep"] == 1
    assert report["undocumented"] == []


def test_a_reason_that_outlived_its_workflow_is_red(tmp_path):
    # The workflow now also runs on main: the excuse is about a shape that
    # changed, and an excuse nobody re-reads is the thing this file prevents.
    root = _tree(tmp_path, {"pr.yml": PR_ONLY + textwrap.dedent("""\
        # added later
        """) + """\
        # push:
        #   branches: [main]
        """},
                 keep=[{"file": ".github/workflows/pr.yml", "why": "stale"}])
    code, _ = _run(root)
    assert code == 0          # still pull_request only, so the keep is honest
    (root / ".github" / "workflows" / "pr.yml").write_text(
        textwrap.dedent("""\
        name: both
        on:
          push:
            branches: [main]
          pull_request:
            branches: ["main"]
        jobs:
          a:
            runs-on: ubuntu-latest
        """), encoding="utf-8")
    code, report = _run(root)
    assert code == 8, report
    assert report["stale"][0]["file"] == ".github/workflows/pr.yml"


def test_a_push_filtered_to_another_branch_is_not_a_run_on_main(tmp_path):
    other = """\
    name: branch only
    on:
      push:
        branches: ["release/*"]
    jobs:
      a:
        runs-on: ubuntu-latest
    """
    unfiltered = """\
    name: every branch
    on:
      push:
    jobs:
      a:
        runs-on: ubuntu-latest
    """
    code, report = _run(_tree(tmp_path / "a", {"other.yml": other}))
    assert code == 8, report            # filtered away from main: never runs there
    assert report["flagged"][0]["trigger"] == "push"
    code, report = _run(_tree(tmp_path / "b", {"all.yml": unfiltered}))
    assert code == 0, report            # no filter at all covers main
    assert report["see_landing"] == 1


def test_the_repository_itself_passes_and_counts_its_own_workflows():
    """The live file set: every workflow that cannot see main says why."""
    if not os.path.isdir(WORKFLOWS):
        pytest.skip("this tree ships no .github/workflows -- a source "
                    "distribution does not carry the CI directory, and the "
                    "assertions below are about the live tree, not about "
                    "an empty corpus")
    proc = subprocess.run([sys.executable, TOOL, "--root", ROOT, "--json"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = json.loads(proc.stdout)
    assert proc.returncode == 0, report
    assert report["workflows"] >= 20, report
    assert report["unreadable"] == [], report
    assert report["undocumented"] == [], report
    assert report["stale"] == [], report
    names = {f["file"] for f in report["flagged"]}
    assert ".github/workflows/dco.yml" not in names, (
        "dco must see the landing commit; #850 landed without a sign-off while "
        "every pull_request check was green")
