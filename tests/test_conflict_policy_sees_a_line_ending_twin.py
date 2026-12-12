"""A conflict where both sides are one text must not be handed to a human as work.

Measured 2026-12-08: merging main into the branch produced nine conflicts. Eight were
generated files (reseal rewrites them) and the ninth was `paper/paper.md`, 107 lines
conflicted top to bottom, `git show :2:` and `:3:` identical once `\\r` was stripped -
the file is CRLF on one side. The policy said HUMAN, which by its own rule is correct
(paper/ is not generated) and by a person's eyes is wrong: there is nothing to merge.

`differs_only_in_line_endings` names that case, and the check prints it as a twin rather
than as work. These checks run on a throwaway repository, so they do not depend on this
tree's state or on being inside a merge.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import conflict_policy  # noqa: E402


def _git(repo, *args):
    subprocess.run(["git"] + list(args), cwd=repo, check=True,
                   capture_output=True, text=True)


def _repo_conflicting(tmp_path, ours_bytes, theirs_bytes):
    repo = str(tmp_path / "r")
    subprocess.run(["git", "init", "-q", repo], check=True)
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    # Round 95, found on Windows: with `core.autocrlf=true` the CRLF side is normalised to
    # LF on commit, the two sides then agree, the merge succeeds quietly, and there is no
    # stage 2 or 3 to compare - the test failed while describing a merge that never
    # conflicted. This test is about the reader of a conflict, so it pins the setting it
    # depends on rather than inheriting the machine's.
    _git(repo, "config", "core.autocrlf", "false")
    path = os.path.join(repo, "paper.md")
    with open(path, "wb") as fh:
        fh.write(b"base\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo,
                            capture_output=True, text=True).stdout.strip()
    _git(repo, "checkout", "-q", "-b", "side")
    with open(path, "wb") as fh:
        fh.write(theirs_bytes)
    _git(repo, "commit", "-qam", "theirs")
    _git(repo, "checkout", "-q", branch)
    with open(path, "wb") as fh:
        fh.write(ours_bytes)
    _git(repo, "commit", "-qam", "ours")
    subprocess.run(["git", "merge", "side"], cwd=repo, capture_output=True, text=True)
    return repo


def test_crlf_and_lf_of_one_text_are_a_twin(tmp_path):
    text = b"# title\n\nbody line\n"
    repo = _repo_conflicting(tmp_path, text, text.replace(b"\n", b"\r\n"))
    conflict_policy.REPO = repo
    assert conflict_policy.differs_only_in_line_endings("paper.md")


def test_real_edit_is_not_a_twin(tmp_path):
    repo = _repo_conflicting(tmp_path, b"# title\n\nours\n", b"# title\n\ntheirs\n")
    conflict_policy.REPO = repo
    assert not conflict_policy.differs_only_in_line_endings("paper.md")


def test_a_file_not_in_conflict_is_not_claimed_as_a_twin(tmp_path):
    repo = _repo_conflicting(tmp_path, b"# t\n\nsame\n", b"# t\n\nsame\r\n")
    conflict_policy.REPO = repo
    assert not conflict_policy.differs_only_in_line_endings("does-not-exist.md")


def test_the_twin_branch_does_not_swallow_the_generated_list():
    doc = conflict_policy.reading(["docs/OUTSIDER-RERUN.md"], ["paper/paper.md"])
    assert doc["conflicts_a_human_must_resolve"] == ["paper/paper.md"]
