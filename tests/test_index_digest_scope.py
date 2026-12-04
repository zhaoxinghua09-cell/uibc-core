"""P0-02 / D-002, the test the vectors repo asked for.

`UIBC/vectors` reproduces D-002 with three rows (`index-metadata-drift`, `evidence-id-drift`,
`media-type-drift`): each rewrites one field in evidence/index.json and the verdict stays PASS.
Those fixtures were sealed under the old scope, so they still reproduce - which is exactly why a
fix cannot be "the fixture went green". These tests assert the new scope directly:

  * under v1.2 each of the three fields is inside the digest, so a rewrite fails S7;
  * under v1.1 none of them is, and that is what the legacy INFO is warning about.

The second test is not a claim that we are safe. It is the defect, written down, so nobody can
quietly drop it later.
"""
import json
import os
import shutil

import pytest

from uibc_core.canonical import index_metadata_digest as digest
from uibc_core.verify import verify

CASES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)),
                                    ), "conformance", "cases")


def _case(name="04-a-package-with-a-checkpoint-appended"):
    return os.path.join(CASES, name)


def _s7(report):
    return {c["id"]: c["result"] for c in report["checks"]}["S7"]


def _reseal_v11(src, dst):
    """Copy a package and seal it the way the old scope did: digest + checkpoint at v1.1.

    The corpus ships v1.2 now, so a legacy package has to be built here rather than
    borrowed from a fixture - otherwise this test would silently start measuring the
    new scope as soon as the corpus is re-cut.
    """
    from uibc_core.canonical import checkpoint_head, evidence_root, lifecycle_head

    shutil.copytree(src, dst, dirs_exist_ok=True)
    mpath = os.path.join(dst, "manifest.json")
    ipath = os.path.join(dst, "evidence", "index.json")
    lpath = os.path.join(dst, "lifecycle.json")
    manifest = json.load(open(mpath, encoding="utf-8"))
    index = json.load(open(ipath, encoding="utf-8"))
    events = json.load(open(lpath, encoding="utf-8"))["events"]
    manifest["evidence_index_digest"] = digest(index, "v1.1")
    manifest["checkpoint_head"] = checkpoint_head(
        lifecycle_head(events),
        manifest.get("evidence_root") or evidence_root(
            entry["sha256"] for entry in index["entries"]),
        digest(index, "v1.1"), len(index["entries"]))
    with open(mpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False)
    return dst


def _reseal_v12(src, dst):
    """Copy a package, drop the checkpoint, and seal the index digest under v1.2."""
    shutil.copytree(src, dst, dirs_exist_ok=True)
    mpath = os.path.join(dst, "manifest.json")
    ipath = os.path.join(dst, "evidence", "index.json")
    manifest = json.load(open(mpath, encoding="utf-8"))
    index = json.load(open(ipath, encoding="utf-8"))
    manifest.pop("checkpoint_head", None)
    manifest["evidence_index_digest"] = digest(index, "v1.2")
    json.dump(manifest, open(mpath, "w", encoding="utf-8"), ensure_ascii=False)
    return dst


@pytest.mark.parametrize("field,value", [
    ("created_at", "2026-01-01T00:00:00Z"),
    ("evidence_id", "00000000-0000-4000-8000-000000000000"),
    ("media_type", "application/octet-stream"),
])
def test_under_v12_a_rewritten_identifying_field_fails_s7(tmp_path, field, value):
    pkg = _reseal_v12(_case(), str(tmp_path / "pkg"))
    assert _s7(verify(pkg)) == "PASS", "the clean v1.2 package must pass before we tamper"

    ipath = os.path.join(pkg, "evidence", "index.json")
    index = json.load(open(ipath, encoding="utf-8"))
    index["entries"][0][field] = value
    json.dump(index, open(ipath, "w", encoding="utf-8"), ensure_ascii=False)

    report = verify(pkg)
    assert _s7(report) == "FAIL", "%s is still outside the digest" % field


def test_under_v11_the_same_rewrite_is_invisible_and_s7_says_so(tmp_path):
    """D-002 as filed: the old scope does not see it. The verdict must not be a bare PASS -
    a reader has to be told that three identifying fields are outside the seal."""
    src = _reseal_v11(_case(), str(tmp_path / "legacy"))
    report = verify(src)
    assert _s7(report) == "INFO", "a v1.1-sealed package must not be reported as a clean PASS"
    detail = {c["id"]: c for c in report["checks"]}["S7"]["detail"]
    for word in ("evidence_id", "media_type", "created_at"):
        assert word in detail, detail

    # The rewrite goes into the copy this test already owns; copying it onto itself
    # raised a file-in-use error on Windows.
    ipath = os.path.join(src, "evidence", "index.json")
    index = json.load(open(ipath, encoding="utf-8"))
    index["entries"][0]["created_at"] = "2026-01-01T00:00:00Z"
    json.dump(index, open(ipath, "w", encoding="utf-8"), ensure_ascii=False)
    assert _s7(verify(src)) == "INFO", "the old scope cannot see this rewrite - that is the defect"


def test_the_two_scopes_disagree_exactly_on_the_three_fields():
    base = {"entries": [{"path": "a", "type": "t", "note": "n", "action_digest": "x",
                         "evidence_id": "e1", "media_type": "text/plain",
                         "created_at": "2026-11-23T00:00:00Z"}]}
    for field, value in (("evidence_id", "e2"), ("media_type", "application/octet-stream"),
                         ("created_at", "2026-01-01T00:00:00Z")):
        changed = json.loads(json.dumps(base))
        changed["entries"][0][field] = value
        assert digest(base, "v1.2") != digest(changed, "v1.2"), field
        assert digest(base, "v1.1") == digest(changed, "v1.1"), field


def test_an_unknown_scope_is_refused_not_guessed():
    with pytest.raises(ValueError):
        digest({"entries": []}, "v9.9")

def test_a_package_with_no_index_digest_still_checkpoints_under_its_own_scope():
    """The published anchor: a checkpoint, no `evidence_index_digest`, sealed before v1.2.

    Anchoring it must still say ANCHORED. Assuming the new scope for a package that
    never named one turned this file into a false S8/S9 fail - which is the same
    defect as D-002 one layer down: the scope was treated as a preference rather than
    a property of the package.
    """
    import subprocess
    import sys

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    anchor = os.path.join(root, "anchors", "001")
    if not os.path.isdir(anchor):
        pytest.skip("no published anchor in this tree")

    manifest = json.load(open(os.path.join(anchor, "package", "manifest.json"),
                              encoding="utf-8"))
    assert manifest.get("checkpoint_head"), "the fixture is meant to carry a checkpoint"
    assert not manifest.get("evidence_index_digest"), "this is the pre-v1.2 shape"

    r = subprocess.run([sys.executable, os.path.join(root, "tools", "anchor_check.py"),
                        anchor], capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ANCHORED" in r.stdout

    if not shutil.which("node"):
        return
    js = subprocess.run([shutil.which("node"),
                         os.path.join(root, "tools", "verify-js", "anchor.mjs"),
                         anchor], capture_output=True, text=True, timeout=180)
    assert "VERDICT: ANCHORED" in js.stdout, js.stdout + js.stderr

