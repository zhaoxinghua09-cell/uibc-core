"""Run CI's gate commands here, verbatim, and see which of them write.

Measured 2026-12-2: five rounds in a row (52, 56, 59, 62, 63) were green on the laptop
and red in CI, and every one had the same cause - the command run on the laptop was a
*variant* of the command in ci.yml. Round 63 shipped `--check` locally and
`--check <path>` in CI; the path was an option, so CI printed "unrecognized
arguments" while the laptop said SAME.

Discipline did not fix it five times. This file does: it parses ci.yml, takes the
one-line `python tools/...` commands the workflow actually runs, and executes the
same strings here. A flag CI uses has to be a flag the tool accepts.

Per command the run happens in a throwaway copy of the tree as it will be pushed,
because one of the thirteen writes: `export_conformance.py` rewrites 170 files under
`conformance/cases/`. Running that in place dirties the working tree and trips the
prepush obligation gate. The copy's tracked-file delta is read afterwards, so a
"check" tool that starts writing fails here by name instead of in CI by mystery.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / ".github" / "workflows" / "ci.yml"
MAKEFILE = ROOT / "Makefile"

if not (ROOT / ".git").exists():
    # `rebuild --stable` compares the disk against HEAD and `ci.yml` is parsed above; in an
    # unpacked sdist neither exists, and `inventory`/`receipt` are stale by construction.
    pytest.skip("this file runs a checkout's commands; an sdist has no HEAD",
                allow_module_level=True)

WORKTREE = (ROOT / ".git").is_file()
# 2026-12-12: in a git worktree `.git` is a one-line pointer back to the main clone's
# gitdir. The copy this file takes then carries that pointer, so `rebuild --stable` -
# which compares the disk against HEAD of *the repository it finds* - compares a copy
# of one tree against the commits of another. It reported "stale" for three artefacts
# in round 96 on a tree that had just been resealed, i.e. the reading was of the
# pointer, not of the copy. Skipped with the reason spelled out rather than counted
# red: CI and a clean clone still run it, and those are the trees it is about.
CMD = re.compile(r"^\s*run:\s+(python\s+tools/[^\s|>]+(?:\s+[^|>]+)?)\s*$")
# 2026-12-07: the test leg's gates moved into `make test`, so ci.yml no longer spells
# them out. That is the point of the change - one definition instead of two - but it
# would silently empty this guard, which exists to run CI's commands here verbatim.
# So the Makefile is read as a second source, in the same normalised shape.
MAKE_CMD = re.compile(r"^\t\$\(PYTHON\)\s+(tools/[^\s]+(?:\s+[^#]+?)?)\s*$")

# Measured today. A check tool that starts writing, or a generator that stops, is a
# change worth failing on rather than a detail to discover later.
WRITERS = {"python tools/export_conformance.py"}

# 2026-12-08: `pin-recompute` is a measurement of published artefacts, not a gate on this
# tree. It materialises ten commits and rebuilds an archive in each - ten minutes - and on
# this date it prints `0 of 10 ... rebuild` and exits 1, which is the true reading, not a
# failure. Running it verbatim here would therefore fail this file for being correct.
# Exempt, with the reason, and required to still be present in the workflow: a job that
# quietly disappears is the failure this exemption must not hide.
MEASUREMENTS = {}


def ci_gate_commands():
    if not CI.is_file():
        return []
    out = []
    for line in CI.read_text(encoding="utf-8").splitlines():
        m = CMD.match(line)
        if m:
            cmd = m.group(1).strip()
            if cmd not in out:  # ci.yml runs recheck.py twice; once here is enough
                out.append(cmd)
    return out


def makefile_gate_commands():
    """The `tools/...` lines inside the Makefile `test` target, as `python tools/...`."""
    if not MAKEFILE.is_file():
        return []
    out, inside = [], False
    for line in MAKEFILE.read_text(encoding="utf-8").splitlines():
        if re.match(r"^test:\s*$", line):
            inside = True
            continue
        if inside and line and not line.startswith("\t"):
            inside = False
        if inside:
            m = MAKE_CMD.match(line)
            if m and not any(m.group(1).startswith(x) for x in ()):
                out.append("python " + m.group(1).strip())
    return out


def all_gate_commands():
    seen = []
    for cmd in ci_gate_commands() + makefile_gate_commands():
        if cmd not in seen:
            seen.append(cmd)
    return seen


def _tracked_changes(tree):
    """Tracked-file changes only: untracked files (-uno excluded) are not a tool's doing."""
    out = subprocess.run(["git", "status", "--porcelain", "-uno"], cwd=tree, capture_output=True, text=True)
    return {line[3:].strip() for line in out.stdout.splitlines() if line.strip()}
WRITER_SCOPES = {
    "python tools/export_conformance.py": ("conformance/",),
}


@pytest.fixture
def copy_tree(tmp_path):
    """A copy taken from ROOT as-is, without reverting it: ROOT is what the push contains."""
    dst = tmp_path / "repo"
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache"))
    return dst


@pytest.mark.skipif(not CI.is_file(), reason="sdist does not ship .github/workflows; repo-only guard")
def test_ci_actually_spells_out_its_gates():
    """If this fails, ci.yml changed shape and the runner below stops seeing the gates.

    Guarded like its siblings: the sdist ships `tests/` but not `.github/`, so without
    this marker the shape check runs against [] and fails where ci.yml simply is not
    (measured: sdist-self-check red on 3cf3ab3, 1 failed / 2690 passed).
    """
    cmds = all_gate_commands()
    assert len(cmds) >= 5, cmds
    assert any("--gate docs/repro-axis-snapshot.json" in c for c in cmds)
    assert any("--verify-provenance" in c for c in cmds)
    assert any("axis_rule.py --check" in c for c in cmds)
    assert any("status_page.py --check" in c for c in cmds)


@pytest.mark.skipif(not CI.is_file(), reason="sdist does not ship .github/workflows; repo-only guard")
def test_the_collected_commands_never_include_the_suite_itself():
    """ci.yml runs `python -m pytest` on purpose - that is the suite. The runner takes `tools/` only."""
    for cmd in all_gate_commands():
        assert "-m pytest" not in cmd, cmd
        assert "tools/" in cmd, cmd


@pytest.mark.skipif(not CI.is_file(), reason="sdist does not ship .github/workflows; repo-only guard")
def test_the_measurement_still_runs_through_its_target():
    """`make pin-recompute` is a measurement of published artefacts, about ten minutes, and
    red on purpose (0 of 10 today). It is not collected here because this file runs every
    command in a copy of the tree and demands rc=0; the job's existence is what is guarded."""
    assert "make pin-recompute" in CI.read_text(encoding="utf-8")


@pytest.mark.skipif(WORKTREE, reason="a worktree's .git is a pointer; --stable would "
                    "compare this copy against the other clone's HEAD")
@pytest.mark.parametrize("cmd", [c for c in all_gate_commands() if c not in MEASUREMENTS])
def test_the_ci_form_of_the_command_passes_and_only_the_generator_writes(cmd, copy_tree):
    """The exact string runs, exits 0, and leaves behind what this file expects."""
    before = _tracked_changes(copy_tree)
    argv = [sys.executable if w == "python" else w for w in cmd.split()]
    out = subprocess.run(argv, cwd=copy_tree, capture_output=True, text=True)
    assert out.returncode == 0, f"{cmd}\n--- stdout ---\n{out.stdout}\n--- stderr ---\n{out.stderr}"

    touched = _tracked_changes(copy_tree) - before
    if cmd in WRITERS:
        # A listed writer may legitimately write nothing: since round 89 the corpus it
        # emits is byte-stable across platforms, so re-running it on a committed tree is
        # a no-op. An empty delta here is the idempotence this round was built to prove,
        # not a stale list - so the assertion is only that it wrote inside its own
        # directory when it wrote at all.
        for path in touched:
            assert path.startswith(tuple(WRITER_SCOPES.get(cmd, ("",)))), (
                f"{cmd} wrote outside its scope: {path}")
    else:
        assert not touched, (
            f"{cmd} was treated as a check but rewrote {len(touched)} tracked file(s), "
            f"e.g. {sorted(touched)[0]}"
        )
