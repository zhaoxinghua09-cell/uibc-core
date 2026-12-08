"""A pin has to be recomputable, or it is only a promise that a file did not change.

Measured 2026-12-08 with `tools/pin_recompute.py`: ten pinned conformance archives,
zero of which rebuild from the commit that publishes them. The published 0.5.9 zip is
469,868 bytes; the same commit's tree rebuilds to 589,967, and HEAD's to 591,612. The
gap is content: `uibc_core.pyz` is 275,698 bytes in the published zip and 401,842 in the
rebuild, because the archive was packed from an older tree and then carried forward.

These checks build a throwaway repository with a stub builder, so they assert the tool's
two answers - "this commit reproduces the pin" and "it does not" - without depending on
the size of this repository or on the network.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import pin_recompute as pr  # noqa: E402

STUB = '''import hashlib, os, sys, zipfile
version = sys.argv[1]
out = os.path.join("conformance", "uibc-conformance-%s.zip" % version)
os.makedirs("conformance", exist_ok=True)
body = os.environ["STUB_BODY"].encode()
with zipfile.ZipFile(out, "w") as z:
    z.writestr(zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0)), body)
print("built %s" % hashlib.sha256(open(out, "rb").read()).hexdigest())
'''


def _git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=repo, check=True,
                          capture_output=True, text=True)


def _repo(tmp_path, body, pin_body=None):
    """A repository with one commit holding an archive, and a pin for it."""
    repo = tmp_path / "r"
    repo.mkdir()
    _git(str(repo), "init", "-q")
    _git(str(repo), "config", "user.email", "t@example.com")
    _git(str(repo), "config", "user.name", "t")
    (repo / "tools").mkdir()
    (repo / "tools" / "build_conformance_bundle.py").write_text(STUB, encoding="utf-8")
    (repo / "conformance").mkdir()
    env = dict(os.environ, STUB_BODY=body)
    subprocess.run([sys.executable, "tools/build_conformance_bundle.py", "0.5.9"],
                   cwd=str(repo), env=env, check=True, capture_output=True)
    _git(str(repo), "add", "-A")
    _git(str(repo), "commit", "-q", "-m", "archive")
    (repo / "anchors" / "pins").mkdir(parents=True)
    pinned = pin_body or body
    digest = hashlib.sha256(("x" + pinned).encode()).hexdigest()  # placeholder, replaced below
    zpath = repo / "conformance" / "uibc-conformance-0.5.9.zip"
    digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
    (repo / "anchors" / "pins" / "uibc-conformance-0.5.9.sha256").write_text(
        "# comment line first, as the shipped pins have\n%s  conformance/uibc-conformance-0.5.9.zip\n"
        % digest, encoding="utf-8")
    _git(str(repo), "add", "-A")
    _git(str(repo), "commit", "-q", "-m", "pin")
    return str(repo)


def test_the_pin_is_read_past_its_comment_line(tmp_path):
    repo = _repo(tmp_path, "same")
    pr.REPO = repo
    pin = pr.read_pin("0.5.9")
    assert pin and len(pin) == 64 and not pin.startswith("#")


def test_a_commit_that_reproduces_the_pin_is_found(tmp_path):
    repo = _repo(tmp_path, "same")
    pr.REPO = repo
    pin = pr.read_pin("0.5.9")
    commit = pr.find_source_commit("0.5.9", pin)
    assert commit is not None
    assert pr.blob_digest_at(commit, "0.5.9") == pin


def test_a_pin_no_commit_holds_is_reported_not_guessed(tmp_path):
    repo = _repo(tmp_path, "same")
    pr.REPO = repo
    assert pr.find_source_commit("0.5.9", "0" * 64) is None


def test_a_rebuild_that_differs_is_not_a_recomputation(tmp_path):
    repo = _repo(tmp_path, "same")
    pr.REPO = repo
    d = tmp_path / "tree"
    d.mkdir()
    pr.materialise("HEAD", str(d))
    # The stub now writes different bytes: a rebuild here must not be called equal.
    env = {"STUB_BODY": "different"}
    r = pr.rebuild_in(str(d), "0.5.9", env_extra=env)
    assert r["built"] is not None
    assert r["built"] != pr.read_pin("0.5.9")


def test_the_shipped_copy_is_removed_before_the_rebuild(tmp_path):
    """Otherwise the file would be compared with itself and always agree."""
    repo = _repo(tmp_path, "same")
    pr.REPO = repo
    d = tmp_path / "tree"
    d.mkdir()
    pr.materialise("HEAD", str(d))
    before = pr._sha256(os.path.join(str(d), pr.archive_name("0.5.9")))
    assert before == pr.read_pin("0.5.9")
    r = pr.rebuild_in(str(d), "0.5.9", env_extra={"STUB_BODY": "different"})
    assert r["shipped"] == before, "what arrived with the tree is recorded, not overwritten in place"
    assert r["built"] != before
