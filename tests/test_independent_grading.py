"""Independence is a gate, not a sentence in a docstring.

`independent_verifier/iverify.py` and `tools/conformance_check.py` both said in prose that they
never import `uibc_core`. Round 74 turned that into `tools/independent_grading.py`: a static
import audit, a blocked child process (`python -I`, cwd outside the repo, uibc_core unimportable),
and a grading of all published cases against the corpus's own manifest.

These tests hold the gate still: the audit must bite on an injected import, the blocker must
actually block, the check map must come from the document, and the recorded grade must be what
the rows say.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "independent_verifier"))
import independent_grading as ig          # noqa: E402
import iverify                            # noqa: E402

GRADE = ROOT / "docs" / "independent-grade.json"
MD = ROOT / "docs" / "INDEPENDENT-GRADE.md"


def test_the_two_independent_files_pass_their_own_audit():
    audits = [ig.audit_file(ig.IVERIFY), ig.audit_file(ig.VCHECK)]
    assert all(a["clean"] for a in audits), audits
    kinds = {r["kind"] for a in audits for r in a["imports"]}
    assert "project" not in kinds, "an independent file imports this repository"


def test_the_audit_bites_when_a_project_import_is_injected(tmp_path):
    """A gate that cannot fail is decoration. Prepend the exact import it exists to catch."""
    copy = tmp_path / "iverify.py"
    copy.write_text("import uibc_core\n" + Path(ig.IVERIFY).read_text(encoding="utf-8"),
                    encoding="utf-8")
    a = ig.audit_file(str(copy))
    assert not a["clean"]
    assert [r["module"] for r in a["imports"] if r["kind"] == "project"] == ["uibc_core"]


def test_the_blocked_process_really_cannot_import_the_package():
    """Run the same blocker the proof uses, then try to import it."""
    code = (
        "import sys\n"
        "FORBIDDEN = %r\n"
        "class _B:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in FORBIDDEN:\n"
        "            raise ImportError('blocked: ' + name)\n"
        "        return None\n"
        "sys.meta_path.insert(0, _B())\n"
        "for n in FORBIDDEN:\n"
        "    sys.modules[n] = None\n"
        "import uibc_core\n" % (ig.FORBIDDEN,)
    )
    tmp = tempfile.mkdtemp(prefix="blocktest-")
    r = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode != 0, r.stdout
    # Either the finder's ImportError or CPython's "None in sys.modules" halt counts; both
    # mean the import did not happen, which is the whole point.
    assert "blocked" in r.stderr or "halted" in r.stderr or "ImportError" in r.stderr, r.stderr


def test_the_check_map_is_read_from_the_document_that_auditors_read():
    mapping = ig.parse_check_map()
    assert mapping["S4"] == ["V4"] and mapping["S5"] == ["V5"] and mapping["S8"] == ["V9"]
    assert mapping["S1"] == ["V1", "V7"], mapping["S1"]
    assert mapping["S13"] == ["V12"] and mapping["S11"] == ["V13"]
    assert mapping["S17"] == ["V14"] and mapping["S10"] == ["V17"]
    assert mapping["S15"] == ["V15"] and mapping["S18"] == ["V16"], "mapped vs missing must both be read"
    assert mapping["S9"] == [], "missing coverage must stay empty"
    assert mapping["S20"] == [], "the second implementation has no key-chain rule yet"
    assert len(mapping) == 21, sorted(mapping)


def test_a_refusal_for_an_unmapped_check_is_not_a_pass():
    rows = [{"id": "x", "expect": "reject", "expected_result": "FAIL",
             "expected_checks": ["S13"], "result": "FAIL", "checks": {"V1": "PASS"}}]
    g = ig.grade(rows, {"S13": []})[0]
    assert not g["ok"] and g["unmapped"] == ["S13"]


def test_a_refusal_that_names_the_expected_check_is_a_pass():
    rows = [{"id": "x", "expect": "reject", "expected_result": "FAIL",
             "expected_checks": ["S4"], "result": "FAIL", "checks": {"V4": "FAIL"}}]
    g = ig.grade(rows, {"S4": ["V4"]})[0]
    assert g["ok"] and g["named"] == ["S4->V4"]


def test_an_accepted_case_fails_only_when_refused():
    rows = [{"id": "x", "expect": "accept", "expected_result": "INCONCLUSIVE",
             "expected_checks": [], "result": "FAIL", "checks": {}}]
    assert not ig.grade(rows, {})[0]["ok"]


def test_a_malformed_seal_is_refused_rather_than_raised(tmp_path):
    """Found by the gate on its first run (case 17): JSONDecodeError escaped the verifier."""
    (tmp_path / "signatures").mkdir()
    (tmp_path / "signatures" / "seal.json").write_text("{\n  bad\n", encoding="utf-8")
    assert iverify.check_seal(None, str(tmp_path), None) == "FAIL"


def test_the_recorded_grade_agrees_with_its_own_rows():
    doc = json.loads(GRADE.read_text(encoding="utf-8"))
    s = doc["summary"]
    assert s["passed"] == sum(1 for c in doc["cases"] if c["ok"])
    assert s["passed_in_scope"] == sum(1 for c in doc["cases"] if c["ok"] and not c["unmapped"])
    assert s["in_scope"] == sum(1 for c in doc["cases"] if not c["unmapped"])
    assert s["refused_under_another_check"] == sum(1 for c in doc["cases"]
                                                   if c["why"].startswith("refused under"))
    assert s["failed"] == sum(1 for c in doc["cases"] if not c["ok"] and not c["unmapped"]
                              and not c["why"].startswith("refused under"))
    assert s["cases"] == 58 and len(doc["cases"]) == 58


def test_every_in_scope_case_passes():
    """The claim the gate makes: on the ground this implementation covers, it agrees."""
    doc = json.loads(GRADE.read_text(encoding="utf-8"))
    assert doc["audit"]["clean"]
    assert doc["vectors"]["exit"] == 0
    assert doc["summary"]["passed_in_scope"] == doc["summary"]["in_scope"] == 58, doc["summary"]


ENTRY = {"evidence_id": "9e0b42ae-444d-4fde-b693-2ee8d7420b79", "type": "ACTION",
         "path": "files/a.txt", "content_hash": "00", "created_at": "2026-11-06T06:20:53Z",
         "media_type": "text/plain", "note": "a"}


def _index(**over):
    return [dict(ENTRY, **over)]


def test_v11_passes_a_clean_index():
    assert iverify.index_value_violations(_index(), 1) == []


def test_v11_refuses_an_impossible_calendar_date():
    assert iverify.index_value_violations(_index(created_at="2026-11-31T00:00:00Z"), 1)


def test_v11_refuses_a_timestamp_without_the_z_form():
    assert iverify.index_value_violations(_index(created_at="2026-11-06T06:20:53"), 1)


def test_v11_refuses_a_duplicate_identifier_and_a_duplicate_path():
    dup_id = _index() + [dict(ENTRY, path="files/b.txt")]
    assert any("duplicate-evidence_id" in p for p in iverify.index_value_violations(dup_id, 2))
    dup_path = _index() + [dict(ENTRY, evidence_id="cb638151-910d-46f9-a0a4-d2e34ebbd3fa")]
    assert any("duplicate-path" in p for p in iverify.index_value_violations(dup_path, 2))


def _merkle_pkg(tmp_path, proof=None, size=2, root_hex=None, indices=(0, 1)):
    """A two-leaf tree built here, not copied from a shipped fixture."""
    d = tmp_path / "pkg"
    (d / "evidence" / "files").mkdir(parents=True)
    for name in ("a.txt", "b.txt"):
        (d / "evidence" / "files" / name).write_bytes(name.encode())
    leaves = [hashlib.sha256(b"\x00" + ("a.txt".encode() if n == "a.txt" else b"b.txt")).digest()
              for n in ("a.txt", "b.txt")]
    root = hashlib.sha256(b"\x01" + leaves[0] + leaves[1]).hexdigest()
    entries = [{"path": "files/a.txt"}, {"path": "files/b.txt"}]
    (d / "evidence" / "index.json").write_text(json.dumps({"entries": entries}))
    proofs = []
    sibs = [leaves[1].hex(), leaves[0].hex()]
    for k, name in enumerate(("files/a.txt", "files/b.txt")):
        proofs.append({"index": indices[k], "path": name,
                       "proof": [sibs[k]] if proof is None else proof})
    (d / "evidence" / "merkle.json").write_text(json.dumps(
        {"algorithm": "rfc6962-sha256", "size": size, "root": root_hex or root, "proofs": proofs}))
    return str(d), entries, {"evidence_count": 2}


def test_v12_passes_a_tree_it_built_itself(tmp_path):
    pkg, entries, man = _merkle_pkg(tmp_path)
    assert iverify.merkle_violations(pkg, entries, man) == []


def test_v12_refuses_a_replaced_root(tmp_path):
    pkg, entries, man = _merkle_pkg(tmp_path, root_hex="00" * 32)
    assert iverify.merkle_violations(pkg, entries, man)


def test_v12_refuses_a_truncated_proof(tmp_path):
    pkg, entries, man = _merkle_pkg(tmp_path, proof=[])
    assert iverify.merkle_violations(pkg, entries, man)


def test_v12_refuses_a_size_that_contradicts_the_index(tmp_path):
    pkg, entries, man = _merkle_pkg(tmp_path, size=3)
    assert iverify.merkle_violations(pkg, entries, man)


def test_v12_refuses_an_index_outside_the_tree(tmp_path):
    pkg, entries, man = _merkle_pkg(tmp_path, indices=(1, 2))
    assert iverify.merkle_violations(pkg, entries, man)


def test_v13_refuses_an_unpadded_note(tmp_path):
    d = tmp_path
    (d / "identity.json").write_text(json.dumps({"agent_id": "a", "note_b64": "aGVsbG8"}))
    assert iverify.strict_serialization_violations(str(d))


def test_v13_refuses_a_repeated_member(tmp_path):
    (tmp_path / "identity.json").write_text('{"agent_id": "a", "agent_id": "b"}')
    assert iverify.strict_serialization_violations(str(tmp_path))


def test_v13_accepts_a_canonical_note(tmp_path):
    (tmp_path / "identity.json").write_text(json.dumps({"agent_id": "a", "note_b64": "aGVsbG8="}))
    assert iverify.strict_serialization_violations(str(tmp_path)) == []


def _chain(tmp_path, back_link=None, first_link="0" * 64, order=(0, 1)):
    envs = [{"receipt": "r1", "at": "2026-11-18T00:01:00Z"},
            {"receipt": "r2", "at": "2026-11-18T00:02:00Z"}]
    link2 = hashlib.sha256(json.dumps(envs[0], sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    receipts = [{"envelope": envs[0], "previous_receipt_hash": first_link},
                {"envelope": envs[1], "previous_receipt_hash": back_link or link2}]
    receipts = [receipts[i] for i in order]
    (tmp_path / "evidence").mkdir(parents=True, exist_ok=True)
    (tmp_path / "evidence" / "chain.json").write_text(json.dumps(
        {"schema": "uibc-core/receipt-chain/0", "receipts": receipts}))
    return str(tmp_path)


def test_v14_passes_a_chain_it_built_itself(tmp_path):
    assert iverify.receipt_chain_violations(_chain(tmp_path)) == []


def test_v14_refuses_a_zeroed_back_link(tmp_path):
    assert iverify.receipt_chain_violations(_chain(tmp_path, back_link="0" * 64))


def test_v14_refuses_a_genesis_claim(tmp_path):
    assert iverify.receipt_chain_violations(_chain(tmp_path, first_link="ab" * 32))


def test_v14_refuses_an_order_the_timestamps_contradict(tmp_path):
    assert iverify.receipt_chain_violations(_chain(tmp_path, order=(1, 0)))


def test_v15_refuses_a_proof_that_does_not_fold_to_the_root(tmp_path):
    (tmp_path / "evidence").mkdir(parents=True, exist_ok=True)
    leaf = hashlib.sha256(b"leaf").digest()
    sib = hashlib.sha256(b"sib").digest()
    real = hashlib.sha256(b"\x01" + leaf + sib).hexdigest()
    doc = {"anchors": [{"id": "a", "leaf_hash": leaf.hex(), "root": "00" * 32,
                        "anchored_at": "2026-11-17T08:00:00Z", "size": 2, "index": 0,
                        "proof": [sib.hex()]}]}
    (tmp_path / "evidence" / "anchors.json").write_text(json.dumps(doc))
    assert iverify.anchor_violations(str(tmp_path))
    doc["anchors"][0]["root"] = real
    (tmp_path / "evidence" / "anchors.json").write_text(json.dumps(doc))
    assert iverify.anchor_violations(str(tmp_path)) == []


def test_v15_refuses_an_impossible_anchor_date(tmp_path):
    (tmp_path / "evidence").mkdir(parents=True, exist_ok=True)
    leaf = hashlib.sha256(b"leaf").digest()
    doc = {"anchors": [{"id": "a", "leaf_hash": leaf.hex(), "root": leaf.hex(),
                        "anchored_at": "2026-02-30T00:00:00Z", "size": 1, "index": 0,
                        "proof": []}]}
    (tmp_path / "evidence" / "anchors.json").write_text(json.dumps(doc))
    assert iverify.anchor_violations(str(tmp_path))


def test_v16_refuses_a_policy_digest_that_does_not_match(tmp_path):
    (tmp_path / "evidence" / "policies").mkdir(parents=True)
    (tmp_path / "evidence" / "policies" / "p.json").write_text("{}")
    (tmp_path / "evidence" / "policies.json").write_text(json.dumps(
        {"policies": [{"path": "evidence/policies/p.json", "digest": "sha256:" + "f" * 64}]}))
    assert iverify.policy_violations(str(tmp_path))


def test_v17_refuses_a_closure_missing_a_part_or_holding_a_non_digest():
    base = {k: "b" * 64 for k in ("model_weights", "tokenizer", "chat_template",
                                  "engine_build", "decoding", "numeric_env")}
    assert iverify.closure_violations({"closure": base}) == []
    missing = dict(base)
    missing.pop("engine_build")
    assert iverify.closure_violations({"closure": missing})
    assert iverify.closure_violations({"closure": dict(base, model_weights="not-a-digest")})


def test_v11_refuses_a_declared_count_that_disagrees_with_the_index():
    """Case 44. The reference files this under S12 too, measured on the case itself."""
    assert iverify.index_value_violations(_index() + [dict(ENTRY, path="files/b.txt")], 1)


def test_the_markdown_is_generated_from_the_json():
    doc = json.loads(GRADE.read_text(encoding="utf-8"))
    text = MD.read_text(encoding="utf-8")
    assert ig.render_md(doc).replace("\r\n", "\n") == text.replace("\r\n", "\n")
