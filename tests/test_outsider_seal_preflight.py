"""Sealing must refuse a checkout that already disagrees with its own HEAD.

The failure this guards against is not hypothetical: a test run killed before
`tests/conftest.py` could hand `tools/out/mutation_benchmark.json` back left the
file rewritten, the seal hashed the disk as it was, and the receipt then
described a tree that only existed on the machine that sealed it. The check has
to be cheap and local, and it must not pretend to check where it cannot.
"""

import os
import subprocess
import sys
from shutil import which as _which

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(REPO, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "tools"))

import outsider_rerun as ora  # noqa: E402


WATCHED = ora.VOLATILE[0]


def _git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


@pytest.fixture()
def repo(tmp_path):
    if not shutil_which("git"):
        pytest.skip("git is not on PATH here; the seal preflight shells out to git")
    root = str(tmp_path)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    p = os.path.join(root, WATCHED.replace("/", os.sep))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"meta": {"generated_at_utc": "2026-01-01T00:00:00Z"}}\n')
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed")
    return root


def shutil_which(name):
    return _which(name)


def test_no_repository_means_no_claim(tmp_path):
    # An unpacked archive has no HEAD to compare against; returning [] here is a
    # statement about what was checked, not a pass.
    assert ora.dirty_volatile(str(tmp_path)) == []


def test_clean_checkout_passes(repo):
    assert ora.dirty_volatile(repo) == []
    assert ora.seal_preflight(repo) == 0


def test_rewritten_artefact_refuses(repo, capsys):
    p = os.path.join(repo, WATCHED.replace("/", os.sep))
    with open(p, "w", encoding="utf-8") as f:
        f.write('{"meta": {"generated_at_utc": "2026-12-07T00:00:00Z"}}\n')
    assert ora.dirty_volatile(repo) == [WATCHED]
    rc = ora.seal_preflight(repo)
    out = capsys.readouterr().out
    assert rc == 3
    assert "REFUSED TO SEAL" in out and WATCHED in out


def test_missing_file_counts_as_dirty(repo):
    p = os.path.join(repo, WATCHED.replace("/", os.sep))
    os.remove(p)
    assert ora.dirty_volatile(repo) == [WATCHED]
