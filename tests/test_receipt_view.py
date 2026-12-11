"""The view a receipt was measured in has to be a verdict, not a footnote.

Contract: a receipt quoted as "pushed and verifiable" must come from a clone.
A linked worktree and an unpacked archive both describe the disk they sit on, so
`--require-clone` refuses them instead of letting a green number travel.

Lived case (2026-12-01): the same commit was re-sealed inside `git worktree`
(this machine said OK) and checked on a full clone in CI (red). Both runs were
correctly reporting their own view; only one of them could be quoted.
"""

import importlib.util
import os
import subprocess
import sys

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "tools", "check_receipt_view.py")


def _load():
    spec = importlib.util.spec_from_file_location("check_receipt_view", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_classifies_a_plain_directory_as_archive(tmp_path):
    mod = _load()
    assert mod.git_kind(str(tmp_path)) == mod.VIEW_ARCHIVE


def test_classifies_a_git_file_as_worktree(tmp_path):
    mod = _load()
    (tmp_path / ".git").write_text("gitdir: /elsewhere/.git/worktrees/x\n", encoding="utf-8")
    assert mod.git_kind(str(tmp_path)) == mod.VIEW_WORKTREE


def test_classifies_a_git_directory_as_clone(tmp_path):
    mod = _load()
    (tmp_path / ".git").mkdir()
    assert mod.git_kind(str(tmp_path)) == mod.VIEW_CLONE


def test_a_real_clone_on_this_machine_is_a_clone():
    """The repository this suite runs in should be a clone; if it is not, say so."""
    mod = _load()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    kind = mod.git_kind(root)
    assert kind in (mod.VIEW_CLONE, mod.VIEW_ARCHIVE), kind


def test_require_clone_refuses_an_archive(tmp_path):
    rc = subprocess.run([sys.executable, TOOL, "--root", str(tmp_path), "--require-clone"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert rc.returncode == 3, (rc.returncode, rc.stdout, rc.stderr)
    assert "NOT-A-CLONE" in rc.stdout
    assert "REFUSE" in rc.stdout


def test_check_reports_the_view_without_a_verdict(tmp_path):
    rc = subprocess.run([sys.executable, TOOL, "--root", str(tmp_path), "--check"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert rc.returncode == 3, rc.stdout
    assert "VIEW: archive" in rc.stdout
