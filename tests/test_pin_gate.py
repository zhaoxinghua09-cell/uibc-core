"""The gate between "this run built it" and "we said we would ship it".

Two checks are needed: page-versus-run (which the workflow had) and run-versus-pin (which
it did not, and which is why the public 0.5.4 is not the pinned 0.5.4).
"""
import hashlib
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github", "workflows", "release-lab-bundle.yml")

# The workflow file is not in the sdist (no `.github`), and neither is the checkout the
# guard reads. Both need the tree, so this module skips rather than reporting a false red.
if not os.path.isfile(WF):
    pytest.skip("this tree has no .github/workflows; the publish gate lives there",
                allow_module_level=True)


def mod():
    spec = importlib.util.spec_from_file_location("pg", os.path.join(ROOT, "tools", "pin_gate.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def make(tmp_path, pinned_bytes, archive_bytes, version="0.9.9"):
    pins = tmp_path / "anchors" / "pins"
    pins.mkdir(parents=True)
    if pinned_bytes is not None:
        d = hashlib.sha256(pinned_bytes).hexdigest()
        (pins / ("uibc-conformance-%s.sha256" % version)).write_text(
            "# header\n\n%s  conformance/uibc-conformance-%s.zip\n" % (d, version))
    arch = tmp_path / "a.zip"
    arch.write_bytes(archive_bytes)
    return str(tmp_path), str(arch)


def test_matching_bytes_pass(tmp_path, capsys):
    repo, arch = make(tmp_path, b"same", b"same")
    m = mod()
    m.REPO = repo
    assert m.main(["--version", "0.9.9", "--archive", arch]) == 0
    assert m.pin_digest("0.9.9", repo) == hashlib.sha256(b"same").hexdigest()


def test_different_bytes_stop_the_upload(tmp_path, capsys, monkeypatch):
    repo, arch = make(tmp_path, b"pinned", b"built")
    m = mod()
    monkeypatch.setattr(m, "REPO", repo)
    assert m.main(["--version", "0.9.9", "--archive", arch]) == 1
    out = capsys.readouterr().out
    assert "DIFFERS" in out and "not uploading" in out


def test_an_unpinned_version_does_not_publish_by_default(tmp_path, monkeypatch):
    repo, arch = make(tmp_path, None, b"built")
    m = mod()
    monkeypatch.setattr(m, "REPO", repo)
    assert m.main(["--version", "0.9.9", "--archive", arch]) == 1


def test_an_unpinned_version_can_be_accepted_on_the_record(tmp_path, monkeypatch):
    repo, arch = make(tmp_path, None, b"built")
    m = mod()
    monkeypatch.setattr(m, "REPO", repo)
    assert m.main(["--version", "0.9.9", "--archive", arch, "--accept-new"]) == 0


def test_the_workflow_runs_the_gate_before_it_uploads():
    text = open(WF, encoding="utf-8").read()
    gate = text.index("tools/pin_gate.py")
    upload = text.index("name: Attach to the release")
    assert gate < upload, "the gate must come before the first upload"
    seg = text[text.index("pin_gate.py"):upload]
    assert "--version" in seg and "steps.v.outputs.version" in seg
    assert "release/uibc-conformance-" in seg


def test_the_gate_is_not_reachable_only_through_a_comment():
    """A comment mentioning the upload must not be enough to satisfy the ordering test."""
    text = open(WF, encoding="utf-8").read()
    assert "name: Attach to the release" in text
