"""TC-4's probe has to be able to fail, like every other one.

It reads the workflow, so the ways it can be wrong are: one platform family, a
family that never reaches the command, a step that only prints it, and - since
2026-12-07 - a `make` step that resolves to a target which does not run it.

That last one is not hypothetical. Moving the Ubuntu leg to `make ci-recheck`
made the old text-comparing probe red, and because TC-4's probe *is* this script,
the crosswalk recheck read the new CI as an OVERCLAIM and the tool-contract
verdict digest moved. The negative controls below exist because that failure was
found by another gate first, not by this file.
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "probe_platform_matrix.py"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
MAKEFILE = ROOT / "Makefile"


def run(workflow=None, makefile=None):
    args = [sys.executable, str(SCRIPT)]
    if workflow is not None:
        args += ["--workflow", str(workflow)]
    if makefile is not None:
        args += ["--makefile", str(makefile)]
    return subprocess.run(args, capture_output=True, text=True)


def write(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


def test_repository_workflow_proves_two_families():
    if not WORKFLOW.exists():
        # MANIFEST.in grafts the directories a test reads; .github/ is not one of
        # them, so inside an sdist there is no workflow to read. Skipping states
        # that rather than pretending the check ran.
        pytest.skip("the sdist does not graft .github/, so the repository workflow is absent")
    res = run()
    assert res.returncode == 0, res.stdout + res.stderr
    for check in ("two-families", "same-tool", "not-echoed"):
        assert check + ": PASS" in res.stdout
    assert "windows-latest" in res.stdout


def test_the_two_families_spell_it_out_in_the_output():
    """A reader must be able to see that the two legs do not run the same string."""
    if not WORKFLOW.exists():
        pytest.skip("the sdist does not graft .github/")
    out = run().stdout
    assert "spelling ubuntu-latest:" in out and "spelling windows-latest:" in out
    assert "not asserted: that the two shells execute the same string" in out


def test_single_family_turns_red(tmp_path):
    wf = write(tmp_path, "one.yml", """jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - run: python tools/recheck.py
""")
    res = run(wf)
    assert res.returncode == 1
    assert "two-families: FAIL" in res.stdout


def test_printed_not_run_turns_red(tmp_path):
    wf = write(tmp_path, "echo.yml", """jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - run: python tools/recheck.py

  probes:
    runs-on: windows-latest
    steps:
      - run: echo python tools/recheck.py
""")
    res = run(wf)
    assert res.returncode == 1
    assert "not-echoed: FAIL" in res.stdout


def test_family_without_the_command_turns_red(tmp_path):
    wf = write(tmp_path, "half.yml", """jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - run: python tools/recheck.py

  probes:
    runs-on: windows-latest
    steps:
      - run: python -m pytest -q
""")
    res = run(wf)
    assert res.returncode == 1
    assert "same-tool: FAIL" in res.stdout


def test_a_make_step_reaches_the_command_when_the_target_runs_it(tmp_path):
    wf = write(tmp_path, "make.yml", """jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - run: make ci-recheck

  probes:
    runs-on: windows-latest
    steps:
      - run: python tools/recheck.py
""")
    mf = write(tmp_path, "Makefile", "ci-recheck:\n\t$(PYTHON) tools/recheck.py\n")
    res = run(wf, mf)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "spelling ubuntu-latest: make ci-recheck" in res.stdout


def test_negative_control_a_make_step_to_a_target_that_does_not_run_it_is_red(tmp_path):
    """The defect this file was extended for: a step that looks like an entry point."""
    wf = write(tmp_path, "bad.yml", """jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - run: make ci-recheck

  probes:
    runs-on: windows-latest
    steps:
      - run: python tools/recheck.py
""")
    mf = write(tmp_path, "Makefile", "ci-recheck:\n\t$(PYTHON) tools/recheck_other.py\n")
    res = run(wf, mf)
    assert res.returncode == 1
    assert "same-tool: FAIL" in res.stdout


def test_negative_control_a_missing_recipe_does_not_crash(tmp_path):
    mf = write(tmp_path, "empty-makefile", "# no targets\n")
    wf = write(tmp_path, "make.yml", """jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - run: make ci-recheck
""")
    res = run(wf, mf)
    assert res.returncode == 1
    assert "same-tool: FAIL" in res.stdout
