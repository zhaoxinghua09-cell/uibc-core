"""A candidate is a rebuildable claim that nobody had to agree to publish.

Measured 2026-12-08: the from-commit channel existed, but exercising it meant cutting a new
version - a decision, not a test. `anchors/candidates/` is where the claim lives instead: a
commit, a digest, a command, and a label that says it is not a release. These checks hold
three things: the label, the shape, and the fact that the claim is still true today.
"""
import importlib.util
import json
import os
import re
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# An sdist has no `.git`: these checks build from commits and would report a false red.
if not os.path.isdir(os.path.join(ROOT, ".git")):
    pytest.skip("sdist has no .git; the candidate claims need a checkout to rebuild",
                allow_module_level=True)

CAND = os.path.join(ROOT, "anchors", "candidates")
TOOL = os.path.join(ROOT, "tools", "build_candidate.py")


def docs():
    if not os.path.isdir(CAND):
        return []
    out = []
    for name in sorted(os.listdir(CAND)):
        if name.endswith(".candidate.json"):
            with open(os.path.join(CAND, name), encoding="utf-8") as fh:
                out.append((name, json.load(fh)))
    return out


def test_every_candidate_says_it_is_not_a_release():
    for name, doc in docs():
        assert "not a release" in doc.get("label", ""), "%s does not say what it is not" % name
        assert "no archive is published" in doc["label"], name


def test_every_candidate_names_a_commit_and_a_digest():
    for name, doc in docs():
        assert re.fullmatch(r"[0-9a-f]{40}", doc.get("commit", "")), name
        assert re.fullmatch(r"[0-9a-f]{64}", doc.get("sha256", "")), name
        assert isinstance(doc.get("bytes"), int) and doc["bytes"] > 0, name
        assert "SOURCE_DATE_EPOCH=0" in doc.get("build", ""), "%s: the recipe is not fixed" % name


def test_a_candidate_is_not_smuggled_in_as_an_archive():
    """The point is a claim without bytes; a zip here would be a release by the back door."""
    for name, doc in docs():
        arch = os.path.join(ROOT, "conformance", "uibc-conformance-%s.zip" % doc["version"])
        assert not os.path.isfile(arch), "candidate %s ships an archive" % doc["version"]


def test_the_tool_refuses_a_version_that_is_pinned():
    """A pinned version is a release; the candidate path must not be a way around its pin."""
    out = subprocess.run([os.environ.get("PYTHON", "python3"), TOOL, "0.5.9", "--from-commit", "HEAD"],
                         cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert out.returncode == 3, out.stdout + out.stderr
    assert "is a release" in out.stdout


def test_the_claim_is_still_true():
    """One build per candidate - the cost of not taking the claim on trust."""
    spec = importlib.util.spec_from_file_location("pr", os.path.join(ROOT, "tools", "pin_recompute.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.REPO = ROOT
    if not docs():
        return
    assert mod.candidates(as_json=False) == 0
