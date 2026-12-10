"""The log has to refuse, not just record: these assert the refusals."""
import hashlib

import pytest

from uibc_core import transparency as T


def leaves_of(*items):
    return [bytes.fromhex(hashlib.sha256(i.encode()).hexdigest()) for i in items]


def head_for(*items):
    return T.sth(leaves_of(*items), "2026-12-10T00:00:00+00:00")


def test_a_single_leaf_tree_is_its_own_leaf_hash():
    leaf = leaves_of("a")[0]
    assert T.merkle_root([leaf]) == T.leaf_hash(leaf)


def test_empty_tree_is_the_empty_hash_not_a_zero_root():
    assert T.merkle_root([]) == hashlib.sha256(b"").digest()


@pytest.mark.parametrize("n", list(range(1, 10)))
def test_every_entry_proves_into_its_own_tree(n):
    leaves = [bytes([i]) for i in range(n)]
    root = T.merkle_root(leaves)
    for i in range(n):
        assert T.verify_inclusion(leaves[i], i, n, T.audit_path(leaves, i), root)


def test_a_tampered_leaf_does_not_prove():
    leaves = [bytes([i]) for i in range(5)]
    root = T.merkle_root(leaves)
    path = T.audit_path(leaves, 2)
    assert not T.verify_inclusion(b"\xff", 2, 5, path, root)


def test_a_swapped_index_does_not_prove():
    leaves = [bytes([i]) for i in range(5)]
    root = T.merkle_root(leaves)
    assert not T.verify_inclusion(leaves[1], 2, 5, T.audit_path(leaves, 2), root)


def test_an_out_of_range_index_is_refused_rather_than_wrapped():
    with pytest.raises(IndexError):
        T.audit_path([b"a"], 3)


def test_inclusion_with_a_size_that_does_not_cover_the_index_is_false():
    leaves = [bytes([i]) for i in range(4)]
    assert not T.verify_inclusion(leaves[3], 3, 2, T.audit_path(leaves, 3), T.merkle_root(leaves))


def test_a_short_path_does_not_prove():
    leaves = [bytes([i]) for i in range(4)]
    assert not T.verify_inclusion(leaves[0], 0, 4, [], T.merkle_root(leaves))


def test_append_only_holds_when_the_old_head_is_a_prefix():
    assert T.verify_append_only(leaves_of("a", "b", "c"), head_for("a", "b"))


def test_appending_nothing_still_holds():
    assert T.verify_append_only(leaves_of("a", "b"), head_for("a", "b"))


def test_rewriting_history_is_caught_against_the_kept_head():
    old = head_for("a", "b")
    assert not T.verify_append_only(leaves_of("a", "x", "c"), old)


def test_dropping_the_tail_of_history_is_caught():
    old = head_for("a", "b", "c")
    assert not T.verify_append_only(leaves_of("a", "b"), old)


def test_a_head_larger_than_the_tree_is_caught():
    assert not T.verify_append_only(leaves_of("a"), head_for("a", "b"))


def test_a_garbage_head_is_caught_rather_than_crashing():
    assert not T.verify_append_only(leaves_of("a"), {"size": "x", "root": "zz"})


def test_the_head_id_changes_when_the_previous_head_changes():
    a = head_for("a")
    b = dict(a, prev="deadbeef")
    assert T.sth_id(a) != T.sth_id(b)


def test_the_head_id_is_not_a_signature():
    # 64 hex characters, same shape as any digest: nothing here says who signed it.
    ident = T.sth_id(head_for("a"))
    assert len(ident) == 64 and all(c in "0123456789abcdef" for c in ident)


def test_an_entry_without_a_path_is_a_gap():
    gaps = T.entry_gaps([{"id": "x", "sha256": "a" * 64, "added": "2026-12-10"}])
    assert any("missing path" in g for g in gaps)


def test_an_entry_digest_that_is_not_a_digest_is_a_gap():
    gaps = T.entry_gaps([{"id": "x", "path": "docs/x", "sha256": "snappy", "added": "d"}])
    assert any("64 lowercase hex" in g for g in gaps)


def test_duplicate_ids_are_a_gap():
    e = {"id": "x", "path": "docs/x", "sha256": "a" * 64, "added": "d"}
    assert any("duplicate id" in g for g in T.entry_gaps([e, dict(e)]))


def test_absolute_paths_are_refused():
    gaps = T.entry_gaps([{"id": "x", "path": "/etc/passwd", "sha256": "a" * 64, "added": "d"}])
    assert any("relative to the repository" in g for g in gaps)


def test_no_witness_at_all_is_the_first_finding():
    assert T.witness_gaps([], ["audit"], head_for("a"))[0].startswith("WITNESS_NONE")


def test_one_witness_is_not_a_quorum():
    w = {"operator": "someone", "affiliation": "elsewhere", "sth_digest": T.sth_id(head_for("a")),
         "observed_at": "2026-12-10"}
    gaps = T.witness_gaps([w], ["audit"], head_for("a"))
    assert any(g.startswith("WITNESS_TOO_FEW") for g in gaps)


def test_a_maintainer_cannot_witness_their_own_log():
    head = head_for("a")
    w = {"operator": "audit", "affiliation": "elsewhere", "sth_digest": T.sth_id(head),
         "observed_at": "d"}
    assert any("cannot witness it" in g for g in T.witness_gaps([w], ["audit"], head))


def test_two_witnesses_from_one_affiliation_are_one_witness():
    head = head_for("a")
    wit = [{"operator": n, "affiliation": "Org", "sth_digest": T.sth_id(head), "observed_at": "d"}
           for n in ("a", "b")]
    assert any(g.startswith("WITNESS_SAME_AFFILIATION") for g in T.witness_gaps(wit, ["audit"], head))


def test_a_witness_that_saw_a_different_head_does_not_count():
    w = {"operator": "x", "affiliation": "elsewhere", "sth_digest": "0" * 64, "observed_at": "d"}
    assert any(g.startswith("WITNESS_UNKNOWN_STH") for g in T.witness_gaps([w], ["audit"], head_for("a")))


def test_a_witness_without_a_time_is_a_gap():
    head = head_for("a")
    w = {"operator": "x", "affiliation": "elsewhere", "sth_digest": T.sth_id(head), "observed_at": ""}
    assert any("missing observed_at" in g for g in T.witness_gaps([w], ["audit"], head))


def test_two_distinct_affiliations_at_the_current_head_establish_witnessing():
    head = head_for("a")
    wit = [{"operator": n, "affiliation": aff, "sth_digest": T.sth_id(head), "observed_at": "d"}
           for n, aff in (("x", "OrgA"), ("y", "OrgB"))]
    assert T.witness_gaps(wit, ["audit"], head) == []


def test_the_summary_says_false_when_nobody_witnessed():
    assert T.entry_gaps([]) == []  # an empty log is empty, not an error
    s = T.summarise([{"id": "x", "path": "docs/x", "sha256": "a" * 64, "added": "d"}],
                    head_for("a"), [], ["audit"], head_for("a", "b"))
    assert s["witness_established"] is False
    assert s["append_only"] is False
    assert s["gaps"]


def test_the_summary_cannot_be_green_with_zero_witnesses_but_a_perfect_log():
    head = head_for("a")
    s = T.summarise([{"id": "x", "path": "docs/x", "sha256": "a" * 64, "added": "d"}],
                    None, [], ["audit"], head)
    assert s["witness_established"] is False
    assert s["witnesses"] == 0


def test_an_entry_that_is_not_an_object_is_a_gap_not_a_crash():
    assert any("not an object" in g for g in T.entry_gaps([b"raw-bytes"]))

# --- the gate's own safety: a rebuild that breaks the chain says so ----------
import importlib.util  # noqa: E402
import os  # noqa: E402

_GATE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "tools", "transparency_gate.py")
_spec = importlib.util.spec_from_file_location("transparency_gate_for_tests", _GATE_PATH)
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


def _gate(tmp_path, monkeypatch, content="one"):
    ev = tmp_path / "evidence.json"
    ev.write_text(content, encoding="utf-8")
    monkeypatch.setattr(G, "LOG", str(tmp_path / "log.json"))
    monkeypatch.setattr(G, "WIT", str(tmp_path / "witnesses.json"))
    monkeypatch.setattr(G, "REPORT", str(tmp_path / "report.json"))
    monkeypatch.setattr(G, "PAGE", str(tmp_path / "page.md"))
    monkeypatch.setattr(G, "EVIDENCE", (("evidence", "evidence.json"),))
    monkeypatch.setattr(G, "HERE", str(tmp_path))
    (tmp_path / "witnesses.json").write_text('{"witnesses": [], "maintainers": ["audit"]}',
                                             encoding="utf-8")
    return ev


def test_a_rebuild_that_breaks_the_chain_is_refused(tmp_path, monkeypatch, capsys):
    ev = _gate(tmp_path, monkeypatch, "one")
    assert G.build() == 0
    ev.write_text("two", encoding="utf-8")
    assert G.build() == 1
    assert "REFUSING TO BUILD" in capsys.readouterr().out
    assert G.check(verbose=False) == 1


def test_a_declared_rewrite_is_recorded_and_append_only_stops_being_claimed(tmp_path, monkeypatch):
    ev = _gate(tmp_path, monkeypatch, "one")
    assert G.build() == 0
    ev.write_text("two", encoding="utf-8")
    assert G.build("evidence regenerated") == 0
    assert G.check(verbose=False) == 0
    import json
    doc = json.load(open(G.LOG, encoding="utf-8"))
    assert doc["rewrites"][0]["why"] == "evidence regenerated"
    assert len(doc["history"]) == 1
    rep = json.load(open(G.REPORT, encoding="utf-8"))
    assert rep["append_only"] is False and rep["resets"] == 1
    assert rep["witness_established"] is False


def test_an_evidence_file_that_changed_after_the_build_is_drift(tmp_path, monkeypatch):
    ev = _gate(tmp_path, monkeypatch, "one")
    assert G.build() == 0
    ev.write_text("one and a half", encoding="utf-8")
    assert G.check(verbose=False) == 1
    import json
    assert any("DRIFT_CONTENT" in g for g in json.load(open(G.REPORT, encoding="utf-8"))["gaps"])


def test_the_leaf_does_not_depend_on_how_git_checked_the_file_out(tmp_path):
    lf = tmp_path / "lf.json"
    crlf = tmp_path / "crlf.json"
    lf.write_bytes(b'{"a": 1}\n')
    crlf.write_bytes(b'{"a": 1}\r\n')
    assert G.sha256_file(lf) == G.sha256_file(crlf)


def test_a_binary_file_is_still_hashed_byte_for_byte(tmp_path):
    a = tmp_path / "a.bin"
    b = tmp_path / "b.bin"
    a.write_bytes(b"\x00\x0d\x0a")
    b.write_bytes(b"\x00\x0a")
    assert G.sha256_file(a) != G.sha256_file(b)
