"""Tests for the release gate: absence of evidence is not permission."""

from __future__ import annotations

import pytest

from uibc_core.release_gate import (
    BLOCKED,
    FAIL,
    PASS,
    READY,
    UNKNOWN,
    Release,
    check_release,
    normalise_version,
)

D = "a" * 64
E = "b" * 64
COMMIT = "1d31130e565a"


def good() -> Release:
    return Release(
        tag="v0.6.0",
        project_version="0.6.0",
        citation_version="0.6.0",
        tag_commit=COMMIT,
        provenance_commit=COMMIT,
        artifacts={"pkg.whl": D, "pkg.tar.gz": E},
        recorded_digests={"pkg.whl": D, "pkg.tar.gz": E},
        provenance={"subject_digest": D, "subject_commit": COMMIT, "verified": True, "builder": "gha/uibc"},
        required_evidence=("tests", "provenance", "sbom", "outsider"),
        evidence={"tests": True, "provenance": True, "sbom": True, "outsider": True},
    )


def verdicts(checks):
    return [c.verdict for c in checks]


def test_a_complete_release_is_ready():
    v, checks = check_release(good())
    assert v == READY
    assert set(verdicts(checks)) == {PASS}


def test_one_leading_v_is_stripped_and_nothing_else():
    assert normalise_version("v0.6.0")[0] == "0.6.0"
    assert normalise_version("0.6.0")[0] == "0.6.0"
    assert normalise_version("v0.6")[0] == "0.6"
    assert normalise_version("vv0.6.0")[0] is None
    assert normalise_version("latest")[0] is None
    assert normalise_version(None)[0] is None


def test_versions_must_agree_after_normalising():
    rel = good()
    rel.project_version = "0.6.1"
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "version:agreement" and c.verdict == FAIL for c in checks)


def test_short_and_full_versions_are_not_coerced():
    rel = good()
    rel.tag = "v0.6"
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "version:agreement" and c.verdict == FAIL for c in checks)


def test_tag_and_provenance_must_name_one_commit():
    rel = good()
    rel.provenance_commit = "deadbeef"
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "commit:binding" and c.verdict == FAIL for c in checks)


def test_a_missing_commit_is_unknown_not_pass():
    rel = good()
    rel.tag_commit = None
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.verdict == UNKNOWN for c in checks)


def test_artifact_digest_must_match_the_record():
    rel = good()
    rel.artifacts["pkg.whl"] = "c" * 64
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "artifact:pkg.whl" and c.verdict == FAIL for c in checks)


def test_an_artifact_nobody_declared_fails():
    rel = good()
    rel.recorded_digests["pkg.exe"] = "d" * 64
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name.startswith("artifact:undeclared") and c.verdict == FAIL for c in checks)


def test_a_digest_that_is_not_a_sha256_fails():
    rel = good()
    rel.recorded_digests["pkg.whl"] = "not-a-digest"
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.verdict == FAIL for c in checks)


def test_an_attestation_that_exists_but_was_not_verified_is_unknown():
    rel = good()
    rel.provenance["verified"] = False
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "provenance:verified" and c.verdict == UNKNOWN for c in checks)


def test_no_attestation_at_all_blocks_and_says_so():
    rel = good()
    rel.provenance = {}
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "provenance:verified" and c.verdict == UNKNOWN for c in checks)


def test_a_builder_identity_is_required():
    rel = good()
    rel.provenance["builder"] = ""
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "builder:named" and c.verdict == UNKNOWN for c in checks)


def test_every_required_evidence_item_is_checked():
    rel = good()
    rel.evidence = {"tests": True, "provenance": True, "sbom": True}
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "evidence:outsider" and c.verdict == UNKNOWN for c in checks)


def test_an_empty_required_set_is_not_a_pass():
    rel = good()
    rel.required_evidence = ()
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "evidence:declared" and c.verdict == UNKNOWN for c in checks)


def test_no_artifacts_declared_is_not_a_pass():
    rel = good()
    rel.artifacts = {}
    rel.recorded_digests = {}
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.name == "artifacts:declared" and c.verdict == UNKNOWN for c in checks)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: setattr(r, "tag_commit", None),
        lambda r: setattr(r, "provenance_commit", None),
        lambda r: r.artifacts.__setitem__("pkg.tar.gz", ""),
        lambda r: r.recorded_digests.pop("pkg.whl"),
        lambda r: setattr(r, "provenance", {}),
        lambda r: setattr(r, "required_evidence", ()),
    ],
)
def test_single_question_omissions_never_convert_to_pass(mutate):
    rel = good()
    mutate(rel)
    v, checks = check_release(rel)
    assert v == BLOCKED
    assert any(c.verdict != PASS for c in checks)


def test_a_fail_outranks_an_unknown():
    rel = good()
    rel.evidence["outsider"] = False
    rel.recorded_digests.pop("pkg.tar.gz")
    v, checks = check_release(rel)
    assert v == BLOCKED
