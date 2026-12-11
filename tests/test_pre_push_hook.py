"""The push gate must run wherever the pusher is.

`.githooks/pre-push` used to name one absolute interpreter:

    PY="C:/Users/Administrator/.workbuddy/binaries/python/versions/3.13.12/python.exe"

That is the fourth time a machine-specific path has been baked into a gate in this
repository. On the machine that wrote it the gate passes; anywhere else it either
blocks every push or - worse - cannot run at all, which reads exactly like a pass.
A gate nobody else can execute is not a control, it is a local habit.

Contract kept here: the interpreter is resolved in a stated order, the old path
survives only behind an existence test, and finding nothing blocks with the fix.
"""

import os
import re
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, ".githooks", "pre-push")

# The hook is a repository mechanism: it lives beside .git, not inside the
# package. `sdist-self-check` unpacks the sdist and runs these tests there, where
# .githooks does not exist - 7 failures on 2026-12-01 taught that the hard way.
pytestmark = pytest.mark.skipif(
    not os.path.exists(HOOK),
    reason=".githooks/ ships with the repository, not with the sdist")

ABSOLUTE = re.compile(r"(?:[A-Za-z]:/|\]?/[A-Za-z0-9._-]+/)")


def _hook() -> str:
    with open(HOOK, encoding="utf-8") as fh:
        return fh.read()


def _resolver_source() -> str:
    text = _hook()
    start = text.index("resolve_python() {")
    end = text.index("\n}", start) + 2
    return text[start:end]


def test_the_interpreter_is_not_baked_in():
    body = _hook()
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or not stripped.startswith("PY="):
            continue
        assert not re.search(r"[A-Za-z]:/|^PY=/", stripped), (
            "an interpreter assignment hardcodes an absolute path: %s" % stripped)
    assert "UIBC_PYTHON" in body, "there is no way to point the gate at an interpreter"


def test_the_old_path_survives_only_behind_an_existence_check():
    lines = _hook().splitlines()
    hits = [i for i, l in enumerate(lines) if "3.13.12" in l and not l.lstrip().startswith("#")]
    assert hits, "the historical path is not even mentioned any more"
    guard = [i for i in hits if "-x" in lines[i]]
    assert guard, "the historical path is used without an existence test"
    echoed = [i for i in hits if "echo" in lines[i]]
    assert echoed, "the guard has no branch that selects it"
    assert all(i > guard[0] for i in echoed), "the path is echoed before it is tested"
    assert len(guard) == 1, "more than one existence test for the same path"


def test_finding_no_interpreter_blocks_and_says_how_to_fix():
    body = _hook()
    assert "no Python interpreter found" in body
    tail = body[body.index("PY=$(resolve_python)"):]
    assert "exit 1" in tail.split("echo \"[uibc-gate] tests PASS")[0], "the resolver failure does not block"


def test_the_self_test_still_blocks():
    """Fast, and the only part every platform can run."""
    if not shutil.which("sh"):
        return
    env = dict(os.environ, UIBC_HOOK_SELFTEST="1")
    rc = subprocess.run(["sh", HOOK], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert rc.returncode == 1, rc.stdout + rc.stderr


def test_the_resolver_prefers_the_environment(tmp_path):
    if not shutil.which("sh"):
        return
    env = dict(os.environ, UIBC_PYTHON="/usr/bin/env-selected-python")
    out = subprocess.run(["sh", "-c", "%s\nresolve_python" % _resolver_source()],
                         env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "/usr/bin/env-selected-python", out.stdout


def test_the_resolver_falls_back_to_path(tmp_path):
    if not shutil.which("sh"):
        return
    if os.name == "nt":
        return
    bindir = tmp_path / "bin"
    bindir.mkdir()
    fake = bindir / "python3"
    fake.write_text("#!/bin/sh\necho fake\n", encoding="utf-8")
    fake.chmod(0o755)
    # PATH must still contain the shell itself, or subprocess cannot even start
    # it: Python resolves the executable through the child's PATH.
    env = {"PATH": os.pathsep.join([str(bindir), os.path.dirname(shutil.which("sh"))])}
    out = subprocess.run(["sh", "-c", "%s\nresolve_python" % _resolver_source()],
                         env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stderr
    assert str(fake) in out.stdout, out.stdout


def test_the_resolver_fails_closed_without_anything(tmp_path):
    if not shutil.which("sh"):
        return
    if os.path.exists("C:/Users/Administrator/.workbuddy/binaries/python/versions/3.13.12/python.exe"):
        return
    # A shell with nothing else on PATH: no python3, no python, no old path.
    bindir = tmp_path / "shellonly"
    bindir.mkdir()
    (bindir / "sh").symlink_to(shutil.which("sh"))
    out = subprocess.run(["sh", "-c", "%s\nresolve_python" % _resolver_source()],
                         env={"PATH": str(bindir)}, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 1, out.stdout + out.stderr
