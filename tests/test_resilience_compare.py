"""The comparison may not print a check mark it cannot point at.

Every test here is about refusing: a signal with no evidence, a score typed
instead of counted, a sample that drifted from the pinned 41, a tarball whose
bytes are not the ones the parity audit scored.
"""

import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import resilience_compare as rc  # noqa: E402


def _sig(present, evidence=None):
    return {"present": present, "evidence": evidence}


def _row(repo="a/b", score=1, **over):
    sig = {"R1": _sig(True, "SECURITY.md"), "R2": _sig(False), "R3": _sig(False),
           "R4": _sig(False), "R5": _sig(False), "R6": _sig(False)}
    sig.update(over)
    return {"repo": repo, "sha": "a" * 40, "tarball_sha256": "b" * 64,
            "tarball_sha256_pinned": "b" * 64, "verified_by": "bytes",
            "score": score, "signals": sig}


def _doc(rows, totals=None):
    if totals is None:
        totals = {k: sum(1 for r in rows if r["signals"][k]["present"])
                  for k in ("R1", "R2", "R3", "R4", "R5", "R6")}
    return {"rows": rows, "totals": totals,
            "ours": {"repo": "us", "score": 1, "signals": rows[0]["signals"]}}


def _snap(repos):
    return {"repos": [{"repo": r, "sha": "a" * 40} for r in repos], "ours": {}}


def test_a_check_mark_without_a_file_behind_it_is_refused():
    doc = _doc([_row(R1=_sig(True, None))], {"R1": 0, "R2": 0, "R3": 0,
                                             "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("no evidence pointer" in p for p in problems)


def test_a_dash_that_still_carries_evidence_is_refused():
    """Absent-with-a-pointer means the scan contradicted itself."""
    doc = _doc([_row(R2=_sig(False, "docs/incident.md"))], {"R1": 1, "R2": 0,
                "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("absent but carries evidence" in p for p in problems)


def test_the_score_is_counted_from_the_signals_not_typed():
    doc = _doc([_row(score=4)], {"R1": 1, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("the score is typed" in p for p in problems)


def test_totals_must_equal_the_rows():
    doc = _doc([_row()], {"R1": 7, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("R1: total 7" in p for p in problems)


def test_the_sample_may_not_drift_from_the_pinned_41():
    doc = _doc([_row("a/b")], {"R1": 1, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b", "c/d"]))
    assert any("same set of repositories" in p for p in problems)


def test_an_unpinned_reading_is_refused():
    row = _row()
    row["tarball_sha256"] = ""
    doc = _doc([row], {"R1": 1, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("not pinned" in p for p in problems)


def test_bytes_verification_must_actually_match_the_bytes():
    row = _row()
    row["tarball_sha256_pinned"] = "c" * 64
    doc = _doc([row], {"R1": 1, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("says bytes, but the digest is not the pinned one" in p for p in problems)


def test_tree_verification_cannot_claim_bytes_identity():
    row = _row()
    row["verified_by"] = "tree"
    doc = _doc([row], {"R1": 1, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("says tree, but the bytes match exactly" in p for p in problems)


def test_an_unknown_identity_kind_is_refused():
    row = _row()
    row["verified_by"] = "trust me"
    doc = _doc([row], {"R1": 1, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "R6": 0})
    problems = rc.check(doc, _snap(["a/b"]))
    assert any("it must be bytes or tree" in p for p in problems)


def test_verify_tree_reports_the_fields_that_disagree():
    """The four counts are what decides "same tree" when the gzip changed."""
    diff = rc.verify_tree(os.path.join(HERE, "tools"),
                          {"code_files": 999999, "test_files": 0,
                           "code_lines": 0, "test_lines": 0})
    assert "code_files" in diff
    assert diff["code_files"][0] == 999999


def test_verify_tree_is_silent_on_a_tree_that_matches():
    sys.path.insert(0, os.path.join(HERE, "tools"))
    import competitor_gate_parity as parity
    root = os.path.join(HERE, "tools")
    exact = parity.survey_tree(root)
    assert rc.verify_tree(root, exact) == {}


def test_a_security_policy_is_found_and_pointed_at(tmp_path):
    (tmp_path / "SECURITY.md").write_text("report to security@example.org\n", encoding="utf-8")
    got = rc.score_repo(str(tmp_path), {"assertion_lines": 0})
    assert got["signals"]["R1"]["present"] is True
    assert got["signals"]["R1"]["evidence"] == "SECURITY.md"


def test_an_empty_tree_scores_zero(tmp_path):
    (tmp_path / "README.md").write_text("# nothing in here\n", encoding="utf-8")
    got = rc.score_repo(str(tmp_path), {"assertion_lines": 0})
    assert got["score"] == 0


def test_a_fail_closed_sentence_records_the_line_it_came_from(tmp_path):
    (tmp_path / "verify.py").write_text(
        "def check(x):\n    # the verifier fails closed on a missing field\n    raise\n",
        encoding="utf-8")
    got = rc.score_repo(str(tmp_path), {"assertion_lines": 0})
    ev = got["signals"]["R3"]
    assert ev["present"] is True
    assert ev["evidence"] == "verify.py" and ev["line"] == 2


def test_ci_counts_only_when_more_than_one_runtime_is_declared(tmp_path):
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text("    python-version: ['3.11']\n", encoding="utf-8")
    one = rc.score_repo(str(tmp_path), {"assertion_lines": 0})
    assert one["signals"]["R6"]["present"] is False
    (wf / "ci.yml").write_text("    python-version: ['3.10', '3.11', '3.12']\n",
                               encoding="utf-8")
    many = rc.score_repo(str(tmp_path), {"assertion_lines": 0})
    assert many["signals"]["R6"]["present"] is True
    assert many["signals"]["R6"]["evidence"] == ".github/workflows/ci.yml"


def test_chaos_tooling_is_a_signal(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "chaos_test.py").write_text(
        "# toxiproxy drops the link mid-handshake\n", encoding="utf-8")
    got = rc.score_repo(str(tmp_path), {"assertion_lines": 0})
    assert got["signals"]["R5"]["present"] is True


def test_rejection_assertions_are_read_from_the_parity_counter():
    low = rc.score_repo(os.path.dirname(os.path.abspath(__file__)),
                        {"assertion_lines": 4})
    high = rc.score_repo(os.path.dirname(os.path.abspath(__file__)),
                         {"assertion_lines": 5})
    assert low["signals"]["R4"]["present"] is False
    assert high["signals"]["R4"]["present"] is True


def test_a_tarball_that_is_neither_the_pinned_bytes_nor_the_pinned_tree_stops_the_scan(tmp_path):
    """GitHub may re-gzip, so bytes can differ. The tree may not."""
    import tarfile
    cache = tmp_path / "cache"
    cache.mkdir()
    payload = tmp_path / "src"
    payload.mkdir()
    (payload / "README.md").write_text("hello\n", encoding="utf-8")
    slug = "a-b-" + "a" * 12
    with tarfile.open(cache / (slug + ".tar.gz"), "w:gz") as t:
        t.add(str(payload / "README.md"), arcname="README.md")
    snap = {"repos": [{"repo": "a/b", "sha": "a" * 40, "tarball_sha256": "c" * 64,
                       "code_files": 999999, "test_files": 0,
                       "code_lines": 0, "test_lines": 0}], "ours": {}}
    with pytest.raises(RuntimeError) as err:
        rc.scan(snap, str(cache))
    assert "not the repository the parity audit scored" in str(err.value)


def test_the_page_does_not_claim_leadership():
    doc = {"rows": [_row()], "totals": {"R1": 1, "R2": 0, "R3": 0,
                                        "R4": 0, "R5": 0, "R6": 0},
           "ours": {"repo": "us", "score": 1,
                    "signals": _row()["signals"]}}
    page = rc.render(doc, {"ours": {"repo": "us"}})
    for word in ("领先", "最强", "全面超越", "better than"):
        assert word not in page
    assert "这张表不能说明什么" in page
    assert "不能说明我们更强" in page


def test_the_committed_page_is_the_render_of_the_committed_snapshot():
    """No network needed: the page must equal a fresh render of the JSON.

    The page cannot live in GENERATORS because regenerating it needs the 76 MB
    archives, so this equality test is what keeps it from drifting instead.
    """
    if not os.path.isfile(rc.OUT) or not os.path.isfile(rc.PAGE):
        pytest.skip("no snapshot/page yet - --refresh has not run in this tree")
    with open(rc.OUT, encoding="utf-8") as fh:
        doc = json.load(fh)
    with open(rc.SNAPSHOT, encoding="utf-8") as fh:
        snap = json.load(fh)
    with open(rc.PAGE, encoding="utf-8") as fh:
        page = fh.read()
    assert page == rc.render(doc, snap)


def test_the_committed_snapshot_passes_its_own_check():
    if not os.path.isfile(rc.OUT):
        pytest.skip("no snapshot yet - --refresh has not run in this tree")
    with open(rc.OUT, encoding="utf-8") as fh:
        doc = json.load(fh)
    with open(rc.SNAPSHOT, encoding="utf-8") as fh:
        snap = json.load(fh)
    assert rc.check(doc, snap) == []
    assert len(doc["rows"]) >= 41