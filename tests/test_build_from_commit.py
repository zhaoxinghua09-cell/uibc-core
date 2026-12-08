"""`--from-commit`: the flag that turns "these bytes" into "these bytes, from this tree".

Measured 2026-12-08: ten pinned archives, zero rebuildable from the commit that publishes
them (`docs/PIN-REPRO.md`), because each was packed in a working directory that was never
committed. This file guards the path that closes it - the flag's refusals, its sidecar
format, and the fact that the CI job that measures the real pins still exists.

The rebuild itself is not run here: it materialises a commit and packs 591 KB, which belongs
to `make pin-recompute`. The scratch proof (`9.9.9` -> RECOMPUTED) is recorded on the page.
"""
import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# `--from-commit` materialises a commit; without .git there is nothing to materialise, and
# the sdist self-check runs this suite from an unpacked archive.
if not (ROOT / ".git").exists():
    pytest.skip("no git here: --from-commit is a question about a commit",
                allow_module_level=True)
TOOL = ROOT / "tools" / "build_conformance_bundle.py"
PAGE = ROOT / "docs" / "PIN-REPRO.md"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def _module():
    spec = importlib.util.spec_from_file_location("bcb", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_from_commit_is_parsed_as_its_own_answer():
    mod = _module()
    assert mod.parse_args(["0.5.10", "--from-commit", "abc123"]) == ("0.5.10", False, "abc123")


def test_from_commit_refuses_to_be_a_replace():
    """`--from-commit` builds a tree; `--replace` overwrites a pin. Different questions."""
    mod = _module()
    with pytest.raises(SystemExit) as exc:
        mod.parse_args(["0.5.10", "--from-commit", "abc", "--replace"])
    assert "different questions" in str(exc.value)


def test_from_commit_requires_a_commit():
    mod = _module()
    with pytest.raises(SystemExit) as exc:
        mod.parse_args(["0.5.10", "--from-commit"])
    assert "needs a commit" in str(exc.value)


def test_a_pinned_version_still_wins_over_a_build(tmp_path):
    """The build path must not be a way around a pin: 0.5.9 is pinned to bytes no build makes."""
    out = subprocess.run(
        [os.environ.get("PYTHON", "python3"), str(TOOL), "0.5.9", "--from-commit", "HEAD"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=600,
    )
    assert out.returncode == 3, out.stdout + out.stderr
    assert "pinned" in out.stdout, out.stdout
    assert "nothing was adopted" in out.stdout or "HEAD" in out.stdout


def test_the_page_names_the_flag_and_the_sidecar():
    body = " ".join(PAGE.read_text(encoding="utf-8").split())
    for token in ("--from-commit", "BUILT-FROM", "RECOMPUTED", "workflow_dispatch"):
        assert token in body, "docs/PIN-REPRO.md no longer explains %s" % token
    assert re.search(r"Proved 2026-12-08 on a scratch version, never published", body)


def test_the_manual_job_exists_and_is_not_a_push_trigger():
    wf = CI.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in wf, "the pin-recompute job has no manual trigger"
    assert re.search(r"pin-recompute:\s*\n\s+if: github\.event_name == 'workflow_dispatch'", wf)
    assert "make pin-recompute" in wf, "the job no longer runs the target"
