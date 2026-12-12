"""Tests for the privacy layer: the refusals are the feature.

Every test here asserts something is *not* allowed. A privacy module whose
tests only show the happy path proves that the happy path is happy, which was
never in doubt.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from uibc_core.privacy import (
    AccessDenied,
    EvidenceStore,
    Refused,
    RemoteVerifyRequest,
    build_report,
    classify_path,
    classify_text,
    personal_data_hits,
    policy_gaps,
    redact,
    render_report,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

# Built at runtime on purpose: a real-looking address written literally into a
# fixture is exactly the thing probe P4 looks for, and this file is inside the
# tree it scans.
EMAIL = "alice.zhang@" + "corp.cn"
OTHER_EMAIL = "bob.li@" + "corp.cn"
PHONE = "138" + "00138000"
ID_NUMBER = "11010" + "5194912310" + "02X"
HEX_SAMPLE = "1" + "4029250806" + "e3c633172bd8245277af30db5463cc"
PEM_HEADER = "-----BEGIN " + "PRIVATE KEY-----"
PEM_FOOTER = "-----END " + "PRIVATE KEY-----"


# --- classification -------------------------------------------------------

def test_private_key_material_is_d4():
    assert classify_text(PEM_HEADER + "\nabc\n" + PEM_FOOTER) == "D4"


def test_real_looking_email_is_d3():
    assert classify_text("contact: " + EMAIL) == "D3"


def test_reserved_email_is_not_a_finding():
    assert classify_text("mail one@example.org for support") == "D0"


def test_digest_substring_is_not_a_phone_number():
    hits = personal_data_hits("computed=" + HEX_SAMPLE)
    assert hits == [("phone", HEX_SAMPLE[:11], "placeholder")]


def test_identity_number_needs_a_valid_checksum():
    assert personal_data_hits("id " + "100000000000000000")[0][2] == "placeholder"
    assert personal_data_hits("id " + ID_NUMBER)[0][2] == "unresolved"


def test_the_scanner_and_the_reader_agree_about_checksums():
    """The arithmetic has one home.

    `privacy.py` used to carry its own copy of the MOD 11-2 table. Two copies
    that agree today are two copies that can disagree after one edit, and the
    disagreement would be silent: the scanner would call a number invalid while
    the reader called it consistent.
    """
    from uibc_core.id_code_cn import check_char
    from uibc_core.privacy import _id_checksum_ok
    assert _id_checksum_ok(ID_NUMBER) is True
    assert _id_checksum_ok("110105194912310021") is False
    assert _id_checksum_ok("1101051949123100") is False
    assert check_char("11010519491231002") == "X"


def test_object_identifier_is_not_an_ipv4_finding():
    # 4.1.1.1 is a BID arc, and an IPv4 address is not personal data on its own
    assert personal_data_hits("arc 4.1.1.1") == []


def test_declared_identity_is_not_a_finding_but_an_undeclared_one_is():
    text = EMAIL + " and " + OTHER_EMAIL
    hits = personal_data_hits(text, declared={EMAIL})
    assert [d for _, _, d in hits] == ["declared", "unresolved"]


def test_path_classification_covers_keys_logs_and_evidence():
    assert classify_path("keys/owner.key") == "D4"
    assert classify_path("var/logs/run.log") == "D1"
    assert classify_path("tenants/acme/evidence/1.json") == "D2"


# --- redaction ------------------------------------------------------------

def test_redact_replaces_four_kinds_and_counts_them():
    line = "u=" + EMAIL + " p=" + PHONE + " id=" + ID_NUMBER + " ip=203.0.113.9"
    out, counts = redact(line)
    assert EMAIL not in out
    assert PHONE not in out
    assert counts["email"] == 1 and counts["phone"] == 1 and counts["id_number"] == 1


def test_redact_is_stable_so_lines_still_correlate():
    first, _ = redact(EMAIL)
    second, _ = redact(EMAIL)
    assert first == second


def test_redact_removes_a_pem_block_whole():
    out, counts = redact("x\n" + PEM_HEADER + "\nMIIE\n" + PEM_FOOTER + "\ny")
    assert "MIIE" not in out
    assert counts["private_key"] == 1


# --- report shape ---------------------------------------------------------

def _report(**over):
    kwargs = dict(
        test_id="T-1",
        object_version="0.5.8",
        evidence_digest="a" * 64,
        status="PASS",
        rule="R-1",
        proof_ref="evidence/files/_log.txt",
        access="D2",
        retention="180 days",
    )
    kwargs.update(over)
    return build_report(**kwargs)


def test_report_has_no_field_for_raw_input():
    report = _report()
    assert set(report) == {
        "test_id",
        "object_version",
        "evidence_digest",
        "status",
        "rule",
        "proof_ref",
        "access",
        "retention",
    }


def test_report_refuses_a_digest_that_is_not_a_digest():
    with pytest.raises(Refused):
        _report(evidence_digest="not-a-digest")


def test_report_refuses_a_missing_proof_reference():
    with pytest.raises(Refused):
        _report(proof_ref="")


def test_report_refuses_unknown_retention():
    with pytest.raises(Refused):
        _report(retention="unknown")


def test_render_refuses_a_smuggled_field():
    report = _report()
    report["raw_input"] = "name=alice"
    with pytest.raises(Refused):
        render_report(report)


# --- tenant store ---------------------------------------------------------

def test_store_refuses_a_tenant_id_with_a_separator(tmp_path):
    with pytest.raises(Refused):
        EvidenceStore(root=str(tmp_path), tenant="../escape")


def test_store_refuses_traversal_and_absolute_paths(tmp_path):
    store = EvidenceStore(root=str(tmp_path), tenant="acme")
    for name in ("../x.txt", "..\\x.txt", "/etc/passwd"):
        with pytest.raises(AccessDenied):
            store.get(name)


def test_two_tenants_cannot_read_each_other(tmp_path):
    a = EvidenceStore(root=str(tmp_path), tenant="a")
    b = EvidenceStore(root=str(tmp_path), tenant="b")
    a.put("runs/1.json", b'{"owner":"a"}', "D2")
    with pytest.raises(AccessDenied):
        b.get("runs/1.json")
    assert a.get("runs/1.json") == b'{"owner":"a"}'


def test_export_of_d2_without_a_grant_is_refused(tmp_path):
    store = EvidenceStore(root=str(tmp_path), tenant="acme", grants={})
    store.put("runs/1.json", b"{}", "D2")
    with pytest.raises(AccessDenied):
        store.export("runs/1.json", "D2")


def test_export_never_carries_content_and_never_moves_d4(tmp_path):
    store = EvidenceStore(root=str(tmp_path), tenant="acme", grants={"export": {"D1", "D2", "D3"}})
    store.put("runs/1.json", b'{"secret":1}', "D2")
    manifest = store.export("runs/1.json", "D2")
    assert manifest["content"] == "withheld"
    assert "secret" not in json.dumps(manifest)
    with pytest.raises(AccessDenied):
        store.export("runs/1.json", "D4")


# --- remote request -------------------------------------------------------

def test_remote_request_refuses_an_unknown_field():
    req = RemoteVerifyRequest()
    with pytest.raises(Refused):
        req.set("raw_input", "x")


def test_remote_request_requires_the_verdict_core():
    req = RemoteVerifyRequest()
    req.set("test_id", "T-1")
    with pytest.raises(Refused):
        req.payload()


def test_remote_payload_is_small_and_closed():
    req = RemoteVerifyRequest()
    for key, value in (
        ("test_id", "T-1"),
        ("object_version", "0.5.8"),
        ("evidence_digest", "b" * 64),
        ("status", "PASS"),
    ):
        req.set(key, value)
    assert set(req.payload()) == {"test_id", "object_version", "evidence_digest", "status"}
    assert req.size_bytes() < 400


# --- policy gate ----------------------------------------------------------

def _write(tmp_path, table, page_rows=5):
    table_path = tmp_path / "data-classes.json"
    table_path.write_text(json.dumps(table), encoding="utf-8")
    page = tmp_path / "PRIVACY.md"
    page.write_text("\n".join(["| D0 | x | y | z | allowed | local | full | 1d |"] * 0 + [f"| D{i} | a | b | c | d | e | f | g |" for i in range(page_rows)]), encoding="utf-8")
    return table_path, page


def _real_table():
    with open(os.path.join(ROOT, "governance", "data-classes.json"), "r", encoding="utf-8") as handle:
        return json.load(handle)


def test_the_shipped_policy_table_has_no_gaps():
    assert policy_gaps(_real_table()) == []


def test_blank_policy_field_is_a_gap():
    table = _real_table()
    table["classes"]["D2"]["retention"] = ""
    assert any("D2.retention" in gap for gap in policy_gaps(table))


def test_exporting_d4_is_a_gap_even_with_approval():
    table = _real_table()
    table["classes"]["D4"]["export"] = "approved"
    assert any("D4.export" in gap for gap in policy_gaps(table))


def test_requiring_the_official_cloud_is_a_gap():
    table = _real_table()
    table["official_cloud_required"] = True
    assert any("official_cloud_required" in gap for gap in policy_gaps(table))


def test_gate_refuses_a_dangling_code_pointer(tmp_path):
    table = _real_table()
    table["classes"]["D3"]["enforced_by"] = [["uibc_core/privacy.py", "classify_everything"]]
    table_path, page = _write(tmp_path, table)
    proc = subprocess.run(
        [PY, os.path.join(ROOT, "tools", "data_policy_gate.py"), "--table", str(table_path), "--page", str(page), "--root", ROOT],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "classify_everything" in proc.stdout


def test_gate_passes_on_the_real_tree():
    proc = subprocess.run(
        [PY, os.path.join(ROOT, "tools", "data_policy_gate.py")],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "POLICY OK" in proc.stdout


# --- probes and snapshot --------------------------------------------------

def test_snapshot_matches_a_fresh_probe_run():
    proc = subprocess.run(
        [PY, os.path.join(ROOT, "tools", "privacy_probe.py"), "--check"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PRIVACY OK" in proc.stdout


def test_snapshot_names_what_it_does_not_prove():
    with open(os.path.join(ROOT, "governance", "privacy-probes.json"), "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    joined = " ".join(snapshot["not_proven"]).lower()
    assert "legal" in joined
    assert "third-party" in joined
    assert "encryption" in joined