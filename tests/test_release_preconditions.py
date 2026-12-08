"""A publish must be able to name its bytes and the tree it built them from.

Each case here is a small fake repository, so the guard is exercised rather than described.
The four cases are the four ways a publish can be wrong: no pin, a pin with no tree, a tree
whose build is not the pin, and the one case that should pass.
"""
import hashlib
import importlib.util
import os
import shutil

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github", "workflows", "release-lab-bundle.yml")

# The workflow and the checkout the guard reads are not in the sdist (no `.github`, no `.git`),
# so this module skips there instead of reporting a red that has nothing to do with the guard.
if not os.path.isfile(WF):
    pytest.skip("this tree has no .github/workflows; the publish gate lives there",
                allow_module_level=True)


def mod():
    spec = importlib.util.spec_from_file_location(
        "rp", os.path.join(ROOT, "tools", "release_preconditions.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def repo_with(tmp_path, version, bite, commit=None, archive=b"built"):
    (tmp_path / "anchors" / "pins").mkdir(parents=True)
    if bite is not None:
        (tmp_path / "anchors" / "pins" / ("uibc-conformance-%s.sha256" % version)).write_text(
            "# header\n\n%s  conformance/uibc-conformance-%s.zip\n" % (bite, version))
    if commit is not None:
        (tmp_path / "anchors" / "pins" / ("uibc-conformance-%s.BUILT-FROM" % version)).write_text(
            "built from %s by tools/build_conformance_bundle.py --from-commit\n" % commit)
    (tmp_path / "release").mkdir()
    arch = tmp_path / "release" / ("uibc-conformance-%s.zip" % version)
    arch.write_bytes(archive)
    return str(tmp_path), str(arch)


def test_no_pin_and_no_accept_new_refuses(tmp_path):
    repo, arch = repo_with(tmp_path, "0.9.9", None)
    rc, lines = mod().check("0.9.9", arch, repo=repo)
    assert rc == 1
    assert any("no pin" in line for line in lines)


def test_a_pin_with_no_tree_is_refused(tmp_path):
    d = hashlib.sha256(b"built").hexdigest()
    repo, arch = repo_with(tmp_path, "0.9.9", d)
    rc, lines = mod().check("0.9.9", arch, repo=repo)
    assert rc == 1
    assert any("BUILT-FROM" in line for line in lines)


def test_a_tree_but_different_bytes_is_refused(tmp_path, capsys):
    d = hashlib.sha256(b"pinned").hexdigest()
    repo, arch = repo_with(tmp_path, "0.9.9", d, commit="a" * 40, archive=b"built")
    rc, lines = mod().check("0.9.9", arch, repo=repo)
    assert rc == 1
    assert "DIFFERS" in capsys.readouterr().out


def test_pin_tree_and_bytes_together_pass(tmp_path):
    d = hashlib.sha256(b"built").hexdigest()
    repo, arch = repo_with(tmp_path, "0.9.9", d, commit="b" * 40)
    rc, lines = mod().check("0.9.9", arch, repo=repo)
    assert rc == 0, lines


def test_a_BUILT_FROM_that_names_nothing_is_not_a_tree(tmp_path):
    d = hashlib.sha256(b"built").hexdigest()
    repo, arch = repo_with(tmp_path, "0.9.9", d, commit="no commit here")
    rc, lines = mod().check("0.9.9", arch, repo=repo)
    assert rc == 1
    assert any("names no commit" in line for line in lines)


def test_the_workflow_refuses_before_it_uploads():
    text = open(WF, encoding="utf-8").read()
    guard = text.index("release_preconditions.py")
    upload = text.index("name: Attach to the release")
    assert guard < upload
    assert "BUILT-FROM" in text[guard - 400:guard]


def test_the_tools_leave_no_pin_behind_when_traded_on_a_fake_repo(tmp_path):
    """The guard must not be a way to write a pin: it only reads."""
    repo, arch = repo_with(tmp_path, "0.9.9", hashlib.sha256(b"built").hexdigest(),
                           commit="c" * 40)
    before = sorted(os.listdir(os.path.join(repo, "anchors", "pins")))
    mod().check("0.9.9", arch, repo=repo)
    assert sorted(os.listdir(os.path.join(repo, "anchors", "pins"))) == before
    shutil.rmtree(repo, ignore_errors=True)
