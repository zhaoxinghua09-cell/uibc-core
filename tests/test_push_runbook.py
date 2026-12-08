"""The push runbook has to keep the two facts that cost a round.

On 2026-12-08 the branch was fetched correctly and then pushed as `HEAD:...`, which in
that staging copy meant a different branch: the remote moved to an unrelated commit. The
page exists so the next person reads the rule instead of repeating it, and these checks
keep the rule from being edited away as prose gets shorter.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, "docs", "PUSH-RUNBOOK.md")


def _text():
    with open(PAGE, encoding="utf-8") as fh:
        return fh.read()


def test_the_push_names_the_ref_on_both_sides():
    text = _text()
    push = [l for l in text.splitlines() if "git push" in l or "refs/heads/<branch>:refs/heads/<branch>" in l]
    assert push, "the page no longer shows a push"
    assert "refs/heads/<branch>:refs/heads/<branch>" in text


def test_the_page_says_head_is_the_checkout_not_the_fetch():
    text = _text()
    assert re.search(r"`HEAD` is the checkout", text), "the trap is no longer named"


def test_the_lease_is_the_remotes_sha_and_is_read_first():
    text = _text()
    assert "ls-remote origin refs/heads/<branch>" in text
    assert re.search(r"remote'?s sha", text), "the lease is not described as the remote's sha"


def test_the_page_does_not_carry_a_credential():
    text = _text()
    assert not re.search(r"(ghp_|github_pat_|sk-)[A-Za-z0-9]", text)
    assert "deliberately not here" in text
