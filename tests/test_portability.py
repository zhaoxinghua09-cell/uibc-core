"""Order 22: leaving cleanly, and the honest count of who else could run this."""

import json
import os
import subprocess
import sys


from uibc_core import portability as port

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fixture(tmp_path):
    """A small tree with the eight sources, so a test cannot depend on how large
    the real repository happens to be today."""
    root = tmp_path / "repo"
    for d in ("governance", "docs", "vectors"):
        (root / d).mkdir(parents=True)
    (root / "governance" / "releases.json").write_text(json.dumps({"releases": [
        {"tag": "v0.1", "date": "2026-01-02"}]}), encoding="utf-8")
    (root / "governance" / "protocol-versions.json").write_text(
        json.dumps({"releases": [{"version": "0.1", "date": "2026-01-02"}]}),
        encoding="utf-8")
    (root / "governance" / "published-identities.json").write_text(
        json.dumps({"declared": [{"value": "a@example"}]}), encoding="utf-8")
    (root / "governance" / "crossgen.json").write_text(
        json.dumps({"ran_at": "2026-01-02T10:00:00"}), encoding="utf-8")
    (root / "governance" / "event-log.json").write_text(
        json.dumps({"events": []}), encoding="utf-8")
    (root / "governance" / "transparency-log.json").write_text(
        json.dumps({"entries": 0}), encoding="utf-8")
    (root / "governance" / "verifier-network-report.json").write_text(
        json.dumps({"nodes": 2}), encoding="utf-8")
    (root / "governance" / "reproductions.json").write_text(
        json.dumps({"reproductions": [
            {"organisation": "UIBC", "result": "success"},
            {"organisation": "UIBC", "result": "success"}]}), encoding="utf-8")
    (root / "docs" / "EVIDENCE-INDEX.md").write_text("# index\n", encoding="utf-8")
    case = root / "conformance" / "decisions" / "cases" / "01"
    case.mkdir(parents=True)
    (case / "revocation.json").write_text(json.dumps({"revoked": "id-1"}), encoding="utf-8")
    (root / "vectors" / "cases.json").write_text(json.dumps([{"in": 1}]), encoding="utf-8")
    return root


def test_the_bundle_covers_eight_kinds_and_verifies(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    assert set(b["kinds"]) == set(port.EXPORT_KINDS)
    assert all(v["count"] >= 1 for v in b["kinds"].values())
    assert port.verify_bundle(b) == []


def test_export_is_deterministic_so_two_people_get_the_same_bytes(tmp_path):
    root = _fixture(tmp_path)
    a = port.export_bundle(str(root))
    b = port.export_bundle(str(root))
    assert a == b
    assert a["generated_at"] == "2026-01-02"


def test_embedded_content_is_verbatim_bytes(tmp_path):
    root = _fixture(tmp_path)
    b = port.export_bundle(str(root))
    ent = b["kinds"]["IDENTITY"]["entries"][0]
    raw = (root / ent["path"]).read_bytes()
    assert ent["content"].encode("utf-8") == raw


def test_an_edited_file_is_caught_by_its_digest(tmp_path):
    root = _fixture(tmp_path)
    b = port.export_bundle(str(root))
    b["kinds"]["IDENTITY"]["entries"][0]["content"] = '{"declared": []}'
    assert any(e.startswith("P3") for e in port.verify_bundle(b))


def test_rewriting_the_first_verified_stamp_breaks_the_seal(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    b["kinds"]["IDENTITY"]["entries"][0]["first_verified"] = "2030-01-01"
    assert any(e.startswith("P5") for e in port.verify_bundle(b))


def test_revalidation_does_not_touch_the_original(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    ent = b["kinds"]["IDENTITY"]["entries"][0]
    sealed = ent["seal_sha"]
    new = port.revalidate(ent, "2026-03-01", "uibc_core.verify", "v0.2")
    assert new["seal_sha"] == sealed
    assert new["first_verified"] == ent["first_verified"]
    b["kinds"]["IDENTITY"]["entries"][0] = new
    # The bundle digest covers the body, so re-seal it the way the tool would.
    b["bundle_digest"] = port.hash_obj({k: v for k, v in b.items() if k != "bundle_digest"})
    assert port.verify_bundle(b) == []


def test_a_revalidation_cannot_be_dated_before_the_run_it_confirms(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    ent = port.revalidate(b["kinds"]["IDENTITY"]["entries"][0], "1999-01-01",
                          "uibc_core.verify", "v0.1")
    b["kinds"]["IDENTITY"]["entries"][0] = ent
    b["bundle_digest"] = port.hash_obj({k: v for k, v in b.items() if k != "bundle_digest"})
    assert any(e.startswith("P6") for e in port.verify_bundle(b))


def test_a_revalidation_must_name_its_verifier_and_rule_version(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    ent = dict(b["kinds"]["IDENTITY"]["entries"][0])
    ent["revalidations"] = [{"revalidated_at": "2026-04-01", "result": "agrees"}]
    b["kinds"]["IDENTITY"]["entries"][0] = ent
    b["bundle_digest"] = port.hash_obj({k: v for k, v in b.items() if k != "bundle_digest"})
    assert any(e.startswith("P6") for e in port.verify_bundle(b))


def test_the_bundle_digest_is_checked(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    b["kinds"]["IDENTITY"]["count"] = 99
    assert any(e.startswith("P4") for e in port.verify_bundle(b))


def test_an_unknown_kind_is_refused(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    b["kinds"]["PIGEON"] = {"label": "x", "count": 0, "entries": []}
    b["bundle_digest"] = port.hash_obj({k: v for k, v in b.items() if k != "bundle_digest"})
    assert any(e.startswith("P1") for e in port.verify_bundle(b))


def test_an_entry_must_carry_its_seal_fields(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    del b["kinds"]["IDENTITY"]["entries"][0]["rule_version"]
    b["bundle_digest"] = port.hash_obj({k: v for k, v in b.items() if k != "bundle_digest"})
    assert any(e.startswith("P2") for e in port.verify_bundle(b))


def test_reference_only_entries_say_so_and_carry_nothing(tmp_path):
    b = port.export_bundle(str(_fixture(tmp_path)))
    ent = dict(b["kinds"]["IDENTITY"]["entries"][0])
    ent["embedded"] = False
    ent["content"] = "still here"
    b["kinds"]["IDENTITY"]["entries"][0] = ent
    b["bundle_digest"] = port.hash_obj({k: v for k, v in b.items() if k != "bundle_digest"})
    assert any(e.startswith("P7") for e in port.verify_bundle(b))


def test_a_missing_source_is_reported_not_skipped(tmp_path):
    root = _fixture(tmp_path)
    (root / "governance" / "crossgen.json").unlink()
    b = port.export_bundle(str(root))
    assert b["kinds"]["INTEROP"]["count"] == 0
    assert b["kinds"]["INTEROP"]["absent"] == ["governance/crossgen.json"]


def test_our_own_reproduction_is_not_an_independent_implementation(tmp_path):
    got = port.independent_implementations(str(_fixture(tmp_path)))
    assert got["count"] == 0


def test_another_organisation_does_count(tmp_path):
    root = _fixture(tmp_path)
    (root / "governance" / "reproductions.json").write_text(json.dumps({
        "reproductions": [{"organisation": "UIBC", "result": "success"},
                          {"organisation": "Example Ltd", "result": "pass"}]}),
        encoding="utf-8")
    got = port.independent_implementations(str(root))
    assert got["count"] == 1 and got["organisations"] == ["Example Ltd"]


def test_a_component_with_no_code_is_absent_not_missing(tmp_path):
    s = port.substitution_matrix(str(_fixture(tmp_path)))
    assert s["ORB"]["state"] == "NOT_MET"
    # Every requirement except the independent-implementation count, which is a
    # statement about other people rather than about this component's existence.
    assert all(v["state"] == "ABSENT"
               for k, v in s["ORB"]["requirements"].items()
               if k != "alternative_implementation")


def test_an_interface_that_is_only_source_code_is_partial(tmp_path):
    root = _fixture(tmp_path)
    (root / "registry_server").mkdir()
    (root / "registry_server" / "server.py").write_text("print('x')\n", encoding="utf-8")
    s = port.substitution_matrix(str(root))
    assert s["Registry-Server"]["requirements"]["io_spec"]["state"] == "PARTIAL"


def test_six_exit_scenarios_are_declared(tmp_path):
    got = port.exit_scenarios(str(_fixture(tmp_path)))
    assert len(got) == 6
    # The fixture has none of the artifacts, so every one of them is incomplete.
    assert all(v["state"] == "INCOMPLETE" for v in got.values())


def test_revocation_without_a_tenant_is_unknown_not_met(tmp_path):
    got = port.exit_security(str(_fixture(tmp_path)))
    assert got["PERMISSION_REVOCATION"]["state"] == "UNKNOWN"
    assert "no live tenants" in got["PERMISSION_REVOCATION"]["note"]


def test_takeover_is_not_met_while_the_count_is_zero(tmp_path):
    root = _fixture(tmp_path)
    b = port.export_bundle(str(root))
    subs = port.substitution_matrix(str(root))
    acc = port.acceptance(str(root), b, subs, port.exit_scenarios(str(root)),
                          port.exit_security(str(root)), port.rehearse_export(str(root)))
    assert acc["TAKEOVER"]["state"] == "NOT_MET"
    assert "second organisation" in acc["TAKEOVER"]["gap"]


def test_the_verdict_has_no_score(tmp_path):
    root = _fixture(tmp_path)
    b = port.export_bundle(str(root))
    v = port.verdict(port.acceptance(str(root), b, port.substitution_matrix(str(root))),
                     b, port.substitution_matrix(str(root)))
    assert "score" not in json.dumps(v).lower().replace("no aggregate score", "")
    assert v["state"] in ("NOT_MET", "PARTIAL", "MET")


def test_the_rehearsal_reads_the_bundle_back_without_the_repository(tmp_path):
    rec = port.rehearse_export(str(_fixture(tmp_path)))
    assert rec["errors"] == []
    assert rec["reparsed_without_the_repository"] is True
    assert "same operator" in rec["operator"]


def test_the_gate_writes_and_then_checks_clean(tmp_path):
    root = _fixture(tmp_path)
    subprocess.run([sys.executable, os.path.join("tools", "portability_gate.py"),
                    "--root", str(root)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert (root / "governance" / "export-bundle.json").exists()
    chk = subprocess.run([sys.executable, os.path.join("tools", "portability_gate.py"),
                          "--root", str(root), "--check"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert chk.returncode == 0, chk.stdout + chk.stderr
    assert "STALE" not in chk.stdout


def test_the_gate_refuses_ok_while_a_criterion_is_open(tmp_path):
    root = _fixture(tmp_path)
    out = subprocess.run([sys.executable, os.path.join("tools", "portability_gate.py"),
                          "--root", str(root), "--require-ok"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 2
    assert "NOT OK" in out.stdout


def test_the_real_tree_exports_every_kind():
    b = port.export_bundle(ROOT)
    empty = {k: v["absent"] for k, v in b["kinds"].items() if not v["count"]}
    assert empty == {}, empty
    assert port.verify_bundle(b) == []

# ---------------------------------------------------------------------------
# v32: the bundle has to be readable and importable by someone who is not us.

def test_the_standalone_python_reader_accepts_the_real_bundle(tmp_path):
    bundle = port.export_bundle(ROOT)
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    out = subprocess.run([sys.executable, os.path.join("tools", "read_bundle.py"),
                          str(path), "--json"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stdout + out.stderr
    verdict = json.loads(out.stdout[out.stdout.index("{"):])
    assert verdict["ok"] is True and verdict["problems"] == []


def test_the_standalone_python_reader_does_not_import_our_package():
    src = open(os.path.join(ROOT, "tools", "read_bundle.py"), encoding="utf-8").read()
    # Prose may mention the package; an import would make the reader depend on it.
    assert "import uibc_core" not in src
    assert "from uibc_core" not in src


def test_the_standalone_python_reader_catches_a_rewritten_stamp(tmp_path):
    bundle = port.export_bundle(ROOT)
    kind = next(iter(bundle["kinds"]))
    bundle["kinds"][kind]["entries"][0]["first_verified"] = "2099-01-01"
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    out = subprocess.run([sys.executable, os.path.join("tools", "read_bundle.py"),
                          str(path)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 1
    assert "stamp was rewritten" in out.stdout


def test_the_two_readers_agree_on_the_real_bundle():
    import shutil
    if not shutil.which("node"):
        import pytest
        pytest.skip("node is not installed here")
    bundle = port.export_bundle(ROOT)
    path = os.path.join("governance", "export-bundle.json")
    assert port.verify_bundle(bundle) == []
    rec = port.independent_readers(path, ROOT)
    assert rec["readers"]["python"]["ok"] is True, rec
    assert rec["readers"]["node"]["ok"] is True, rec
    assert rec["agreement"] == "AGREE"
    assert "same operator" in rec["operator"]


def test_readers_report_unknown_when_one_never_ran(tmp_path, monkeypatch):
    bundle = port.export_bundle(ROOT)
    path = tmp_path / "b.json"
    path.write_text(json.dumps(bundle), encoding="utf-8")
    monkeypatch.setattr("shutil.which", lambda name: None)
    rec = port.independent_readers(str(path), ROOT)
    assert rec["agreement"] == "UNKNOWN"
    assert rec["readers"]["node"]["ran"] is False


def test_import_creates_into_an_empty_tree():
    bundle = port.export_bundle(ROOT)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        plan = port.import_bundle(bundle, tmp, apply=True)
        assert plan["ok"] is True
        assert plan["counts"]["create"] == sum(
            v["count"] for v in bundle["kinds"].values())
        assert plan["counts"]["conflict"] == 0


def test_import_is_idempotent_on_the_second_run():
    bundle = port.export_bundle(ROOT)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        port.import_bundle(bundle, tmp, apply=True)
        again = port.import_bundle(bundle, tmp)
        assert again["counts"]["identical"] == sum(
            v["count"] for v in bundle["kinds"].values())
        assert again["counts"]["create"] == 0


def test_import_refuses_to_overwrite_a_newer_file(tmp_path):
    bundle = port.export_bundle(ROOT)
    first = next(e for s in bundle["kinds"].values() for e in s["entries"]
                 if e.get("embedded"))
    dest = tmp_path / first["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("newer work that must survive\n", encoding="utf-8")
    plan = port.import_bundle(bundle, str(tmp_path), apply=True)
    assert plan["ok"] is False
    assert plan["counts"]["conflict"] == 1
    assert dest.read_text(encoding="utf-8") == "newer work that must survive\n"


def test_import_refuses_a_broken_bundle(tmp_path):
    bundle = port.export_bundle(ROOT)
    bundle["kinds"][next(iter(bundle["kinds"]))]["entries"][0]["content"] += " "
    plan = port.import_bundle(bundle, str(tmp_path))
    assert plan["ok"] is False and plan["errors"]


def test_import_lists_reference_only_entries_as_unavailable(tmp_path):
    bundle = port.export_bundle(ROOT)
    ent = next(e for s in bundle["kinds"].values() for e in s["entries"]
               if e.get("embedded"))
    ent["embedded"] = False
    ent.pop("content", None)
    plan = port.import_bundle(bundle, str(tmp_path))
    assert plan["counts"]["unavailable"] == 1
    assert any(r["action"] == "unavailable" for r in plan["plan"])


def test_the_gate_cli_imports_and_reports():
    out = subprocess.run([sys.executable, os.path.join("tools", "portability_gate.py"),
                          "--import", os.path.join("governance", "export-bundle.json"),
                          "--into", os.path.join(os.environ.get("TEMP", "/tmp"),
                                                 "uibc-import-cli-test")],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "IMPORT OK" in out.stdout and "dry run" in out.stdout


def test_the_report_names_what_the_receiving_side_did(tmp_path):
    root = _fixture(tmp_path)
    subprocess.run([sys.executable, os.path.join("tools", "portability_gate.py"),
                    "--root", str(root)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = json.loads((root / "governance" / "portability-report.json")
                        .read_text(encoding="utf-8"))
    assert report["import_rehearsal"]["files_restored"] > 0
    assert "not a takeover" in report["import_rehearsal"]["operator"]
    assert "two languages" in report["independent_readers"]["operator"]



# ---------------------------------------------------------------------------
# v33: the receiving side without Python, and the tamper corpus.

def _node():
    import shutil
    if not shutil.which("node"):
        import pytest
        pytest.skip("node is not installed here")


def test_the_node_importer_restores_every_file(tmp_path):
    _node()
    out = subprocess.run(["node", os.path.join("tools", "import_bundle.mjs"),
                          os.path.join("governance", "export-bundle.json"),
                          "--into", str(tmp_path), "--apply", "--json"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stdout + out.stderr
    payload = json.loads(out.stdout[out.stdout.index("{"):])
    assert payload["counts"]["create"] > 0
    assert payload["counts"]["conflict"] == 0
    assert payload["counts"]["unavailable"] == 0
    # Every created path must exist on disk afterwards.
    created = [r["path"] for r in payload["plan"] if r["action"] == "create"]
    assert created and all((tmp_path / p).exists() for p in created)


def test_the_node_importer_is_idempotent(tmp_path):
    _node()
    args = ["node", os.path.join("tools", "import_bundle.mjs"),
            os.path.join("governance", "export-bundle.json"), "--into", str(tmp_path)]
    subprocess.run(args + ["--apply"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    again = subprocess.run(args + ["--json"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    payload = json.loads(again.stdout[again.stdout.index("{"):])
    assert payload["counts"]["create"] == 0
    assert payload["counts"]["identical"] > 0


def test_the_node_importer_refuses_a_conflict(tmp_path):
    _node()
    bundle = port.export_bundle(ROOT)
    first = next(e for s in bundle["kinds"].values() for e in s["entries"]
                 if e.get("embedded"))
    dest = tmp_path / first["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("newer work\n", encoding="utf-8")
    path = tmp_path / "bundle.json"
    path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
    out = subprocess.run(["node", os.path.join("tools", "import_bundle.mjs"), str(path),
                          "--into", str(tmp_path), "--apply", "--json"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 1
    payload = json.loads(out.stdout[out.stdout.index("{"):])
    assert payload["counts"]["conflict"] == 1
    assert dest.read_text(encoding="utf-8") == "newer work\n"


def test_a_duplicate_path_is_refused():
    bundle = port.export_bundle(ROOT)
    kind, ent = next((k, e) for k, s in bundle["kinds"].items()
                     for e in s["entries"] if e.get("embedded"))
    twin = json.loads(json.dumps(ent))
    twin["content"] = twin["content"] + "\n# second claim\n"
    twin["sha256"] = port._sha(twin["content"].encode("utf-8"))
    bundle["kinds"][kind]["entries"].append(twin)
    errors = port.verify_bundle(bundle)
    assert any(e.startswith("P8") for e in errors), errors


def test_both_standalone_readers_reject_an_unknown_kind():
    _node()
    import tempfile
    bundle = port.export_bundle(ROOT)
    bundle["kinds"]["INVENTED"] = {"label": "x", "format": "json", "declared": [],
                                   "absent": [], "count": 0, "entries": []}
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "b.json")
        open(path, "w", encoding="utf-8").write(json.dumps(bundle))
        py = subprocess.run([sys.executable, os.path.join("tools", "read_bundle.py"), path],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        js = subprocess.run(["node", os.path.join("tools", "verify_bundle.mjs"), path],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert py.returncode == 1 and js.returncode == 1
    assert "eight kinds" in py.stdout and "eight kinds" in js.stdout


def test_the_tamper_corpus_passes():
    out = subprocess.run([sys.executable, os.path.join("tools", "bundle_tamper_check.py"),
                          "--check"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "BUNDLE TAMPER OK" in out.stdout
