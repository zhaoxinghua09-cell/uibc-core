"""The three "you changed a file set and forgot its description" obligations.

Contract: one command names the obligation, the evidence, and the repair order -
so the next red CI on a machine that cannot explain itself is not a surprise.

Lived case (2026-12-01): adding one test file moved the static count 2568 ->
2574 and five CI jobs went red on an evidence index one revision behind. Twice
in one afternoon the receipt was re-sealed before the commit that changed the
membership it hashes.
"""

import importlib.util
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "check_prepush_obligations.py")


def _load():
    spec = importlib.util.spec_from_file_location("check_prepush_obligations", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tiny_repo(path, tracked, listed):
    (path / "docs").mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    for name in tracked:
        (path / name).write_text(name + "\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    (path / "docs" / "TRACKED-FILES.txt").write_text(
        "".join(n + "\n" for n in listed), encoding="utf-8")


def test_membership_gap_detects_a_file_the_list_does_not_know(tmp_path):
    mod = _load()
    repo = tmp_path / "r"
    _tiny_repo(repo, ["a.txt", "b.txt"], ["a.txt"])
    mod.TRACKED = str(repo / "docs" / "TRACKED-FILES.txt")
    missing, gone = mod.membership_gap(str(repo))
    assert missing == ["b.txt"], missing
    assert gone == [], gone


def test_membership_gap_reports_a_listed_path_that_is_gone(tmp_path):
    mod = _load()
    repo = tmp_path / "r2"
    _tiny_repo(repo, ["a.txt"], ["a.txt", "ghost.txt"])
    mod.TRACKED = str(repo / "docs" / "TRACKED-FILES.txt")
    missing, gone = mod.membership_gap(str(repo))
    assert missing == [], missing
    assert gone == ["ghost.txt"], gone


def test_agreeing_list_has_no_gap(tmp_path):
    mod = _load()
    repo = tmp_path / "r3"
    _tiny_repo(repo, ["a.txt"], ["a.txt"])
    mod.TRACKED = str(repo / "docs" / "TRACKED-FILES.txt")
    assert mod.membership_gap(str(repo)) == ([], [])


def test_the_real_repository_passes_or_names_its_obligation():
    """The tool must end in a verdict, not a wall of text."""
    rc = subprocess.run([sys.executable, TOOL, "--skip-slow"],
                        cwd=ROOT, capture_output=True, text=True)
    assert rc.returncode in (0, 1), (rc.returncode, rc.stdout[-400:], rc.stderr[-400:])
    if rc.returncode == 0:
        assert "PREPUSH OK" in rc.stdout
    else:
        assert "HOW TO FIX" in rc.stdout
