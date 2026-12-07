"""The entry point must judge what the lint leg judges, and must not swallow a failure.

Round 32 pushed a red `lint` leg after `make check` came back green: `check` ran the
rebuild and the suite, and never ran ruff. That is the same failure the Makefile was
written to prevent - "one place to run what CI judges" - so the file now has a `lint`
target and `check` depends on it.

The skip branch is the dangerous part. A guard that prints "skipped" when the linter
*fails* is worse than no guard: it turns a red leg into a green local run and calls the
difference "not installed". These tests hold both directions:

  * a linter that runs and fails must fail the target,
  * only a genuinely missing command may skip, and the skip must say so.
"""

import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MAKE = shutil.which("make")

pytestmark = [
    pytest.mark.skipif(MAKE is None, reason="make is not installed here"),
    pytest.mark.skipif(
        not (ROOT / "Makefile").is_file(),
        reason="this tree carries no Makefile (an archive built before it shipped)",
    ),
]

WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"


def _makefile():
    return (ROOT / "Makefile").read_text(encoding="utf-8")


def _run(args, timeout=120):
    return subprocess.run(
        [MAKE, "-f", str(ROOT / "Makefile")] + args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def test_check_depends_on_lint():
    text = _makefile()
    match = re.search(r"(?m)^check:([^\n]*)$", text)
    assert match, "the Makefile has no check target"
    assert "lint" in match.group(1).split(), (
        "check must depend on lint, or a green local run can still push a red lint leg"
    )


def test_the_lint_target_runs_the_same_command_as_the_workflow():
    if not WORKFLOW.is_file():
        pytest.skip("an sdist carries no .github/; the workflow comparison is a checkout check")
    makefile = _makefile()
    workflow = WORKFLOW.read_text(encoding="utf-8")
    # The lint leg may spell ruff out or call `make lint`; since 2026-12-07 it calls the
    # target, which is the point of an entry point existing. Either way what must hold is
    # that ruff runs over the tree on the CI side, wherever it is written down.
    assert "ruff check ." in workflow or "make lint" in workflow, (
        "the CI lint leg neither runs 'ruff check .' nor calls 'make lint'")

    recipe = re.search(r"(?m)^lint:\n((?:\t.*\n)+)", makefile)
    assert recipe, "no lint recipe"
    body = recipe.group(1)
    assert "check ." in body, "the target must run ruff over the tree, as CI does"


def test_a_linter_that_runs_and_fails_fails_the_target():
    result = _run(["lint", "LINT=false"])
    assert result.returncode != 0, (
        "a failing linter was swallowed; the skip branch is catching failures, not "
        f"only a missing command. stdout={result.stdout!r}"
    )


def test_a_missing_linter_skips_out_loud():
    result = _run(["lint", "LINT=/nonexistent/ruff-that-is-not-here"])
    assert result.returncode == 0, "a machine without ruff cannot run the rest of check"
    assert "SKIP lint" in result.stdout, "the skip must be printed, not silent"
    assert "ruff" in result.stdout, "the skip must name what did not run"


def test_the_default_linter_is_not_makes_built_in_lint():
    """make defines LINT = lint for C sources, and ?= does not override it.

    Round 32 wrote LINT ?= ... and the guard silently became `lint --version`; make -p
    showed the assignment had no effect. := is the fix, and this is the assertion that
    keeps it fixed - the variable is compared against the value of a missing command.
    """
    result = subprocess.run(
        [MAKE, "-p"], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    line = next(
        (ln for ln in result.stdout.splitlines() if ln.startswith("LINT :=")), None
    )
    assert line is not None, "the Makefile sets no LINT of its own; make's built-in still wins"
    assert line.split(":=", 1)[1].strip().endswith("ruff"), (
        "the file's LINT must be the linter, not make's built-in 'lint': " + line
    )
