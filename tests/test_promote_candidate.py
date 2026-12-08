"""A pin may only be promoted from a claim that reproduces right now.

Typed digests, copied working directories and unreproducible claims are the three ways the
ten legacy pins got here. This is the gate that makes a fourth one impossible.
"""
import hashlib
import importlib.util
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def mod():
    spec = importlib.util.spec_from_file_location(
        "pc", os.path.join(ROOT, "tools", "promote_candidate.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def repo_with(tmp_path, version="0.9.9", digest=None, commit="a" * 40,
              label="candidate, not a release: no archive is published under this version"):
    (tmp_path / "anchors" / "candidates").mkdir(parents=True)
    (tmp_path / "anchors" / "pins").mkdir(parents=True)
    (tmp_path / "anchors" / "candidates" /
     ("uibc-conformance-%s.candidate.json" % version)).write_text(json.dumps(
        {"version": version, "label": label, "commit": commit,
         "sha256": digest or hashlib.sha256(b"bytes").hexdigest(), "bytes": 5, "cases": 1}))
    return str(tmp_path)


def test_no_candidate_means_no_pin(tmp_path):
    (tmp_path / "anchors" / "pins").mkdir(parents=True)
    (tmp_path / "anchors" / "candidates").mkdir(parents=True)
    repo = str(tmp_path)
    rc, lines = mod().promote("0.9.9", repo, dry_run=False, verify=lambda c, v: ("x", 1, 1))
    assert rc == 1 and "no candidate" in lines[0]


def test_a_claim_that_does_not_reproduce_is_refused(tmp_path):
    repo = repo_with(tmp_path)
    rc, lines = mod().promote("0.9.9", repo, verify=lambda c, v: ("0" * 64, 5, 1))
    assert rc == 1
    assert any("does not reproduce" in line for line in lines)


def test_dry_run_writes_nothing(tmp_path):
    repo = repo_with(tmp_path)
    d = hashlib.sha256(b"bytes").hexdigest()
    rc, lines = mod().promote("0.9.9", repo, dry_run=True, verify=lambda c, v: (d, 5, 1))
    assert rc == 0
    assert not os.listdir(os.path.join(repo, "anchors", "pins"))


def test_a_reproducing_candidate_becomes_a_pin_that_names_its_tree(tmp_path):
    repo = repo_with(tmp_path)
    d = hashlib.sha256(b"bytes").hexdigest()
    rc, lines = mod().promote("0.9.9", repo, verify=lambda c, v: (d, 5, 1))
    assert rc == 0, lines
    pin = open(os.path.join(repo, "anchors", "pins", "uibc-conformance-0.9.9.sha256")).read()
    side = open(os.path.join(repo, "anchors", "pins", "uibc-conformance-0.9.9.BUILT-FROM")).read()
    assert d in pin and "a" * 40 in side


def test_promoting_over_a_different_pin_is_a_repair_not_a_promotion(tmp_path):
    repo = repo_with(tmp_path)
    d = hashlib.sha256(b"bytes").hexdigest()
    open(os.path.join(repo, "anchors", "pins", "uibc-conformance-0.9.9.sha256"), "w").write(
        "# old\n\n%s  x.zip\n" % ("b" * 64))
    rc, lines = mod().promote("0.9.9", repo, verify=lambda c, v: (d, 5, 1))
    assert rc == 1 and "repair" in lines[0]


def test_a_file_that_does_not_say_it_is_a_candidate_is_not_promoted(tmp_path):
    repo = repo_with(tmp_path, label="a release")
    rc, lines = mod().promote("0.9.9", repo, verify=lambda c, v: (hashlib.sha256(b"bytes").hexdigest(), 5, 1))
    assert rc == 1 and "labelled" in lines[0]
