"""The bundle is only worth shipping if it is reproducible and independent."""

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import outsider_bundle as bundle  # noqa: E402

DOC = ROOT / "docs" / "outsider-bundle.json"
MD = ROOT / "docs" / "OUTSIDER-BUNDLE.md"
ZIP = ROOT / "docs" / "outsider-bundle.zip"


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def test_the_zip_entries_are_in_byte_sorted_order():
    """Windows sorts paths case-insensitively; an archive built there otherwise lists
    `cases/...` before `CHALLENGE.json` and hashes differently from an LF build."""
    with zipfile.ZipFile(ZIP) as archive:
        names = archive.namelist()
    assert names == sorted(names)
    assert all(info.create_system == 3 for info in zipfile.ZipFile(ZIP).infolist())
    assert all(info.compress_type == zipfile.ZIP_STORED for info in zipfile.ZipFile(ZIP).infolist())


def test_the_bundle_carries_no_crlf_bytes():
    """Windows and Linux have to build the same archive, or the digest means nothing.

    `Path.write_text` translates newlines in text mode, so a Windows build once baked
    CRLF into every generated file while CI built from an LF checkout and called the
    committed digest stale. Everything the manifest hashes is written through
    `tools/lfwrite.py`; this test fails on the machine that would otherwise get away
    with it.
    """
    for path in sorted((ROOT / "docs" / "outsider-bundle").rglob("*")):
        if path.is_file():
            assert b"\r\n" not in path.read_bytes(), path.as_posix()
    for reading in (DOC, MD, ROOT / "docs" / "outsider-loop.json",
                    ROOT / "docs" / "independent-run-slot.json"):
        assert b"\r\n" not in reading.read_bytes(), reading.name


def test_bundle_reproduces_byte_for_byte():
    assert bundle.build() == _doc()
    assert bundle.render_md(_doc()) == MD.read_text(encoding="utf-8")


def test_the_checker_imports_nothing_from_this_repository():
    source = (bundle.BUNDLE_DIR / "verify.py").read_text(encoding="utf-8")
    imports = re.findall(r"^\s*(?:from|import)\s+([\w.]+)", source, re.MULTILINE)
    external = {name.split(".")[0] for name in imports}
    forbidden = {"uibc_core", "tools", "ccs_v140_receipts_crossrun"}
    assert not (external & forbidden), external & forbidden
    assert external <= {"argparse", "base64", "datetime", "hashlib", "json", "platform", "sys", "pathlib",
                        "cryptography", "os", "typing"}, external


def test_two_cases_one_passes_and_one_fails():
    doc = _doc()
    verdicts = {name: run["verdict"] for name, run in doc["selfcheck"]["cases"].items()}
    assert verdicts == {"01-allow": "valid", "04-tampered": "invalid"}
    assert all(run["agrees"] is True for run in doc["selfcheck"]["cases"].values())


def test_a_machine_without_the_library_gets_a_message_not_a_verdict():
    run = _doc()["selfcheck"]["missing_dependency_run"]
    assert run["exit_code"] == 3
    assert run["verdict"] == "blocked_missing_dependency"
    assert "not installed" in run["message"]


def test_a_blocked_case_refuses_to_write_a_reading(monkeypatch):
    # Reproduce the machine this round actually met: no cryptography, so every case
    # comes back blocked. The guard must name the cases and refuse, not write.
    blocked = {"verdict": "blocked_missing_dependency", "checks": {}}
    doc = {"selfcheck": {"cases": {"01-allow": dict(blocked), "04-tampered": dict(blocked)}}}
    assert bundle.blocked_cases(doc) == ["01-allow", "04-tampered"]
    monkeypatch.setattr(bundle, "build", lambda: doc)
    monkeypatch.setattr(bundle.sys, "argv", ["outsider_bundle.py", "--write"])
    assert bundle.main() == 3


def test_a_clean_run_reports_no_blocked_cases():
    assert bundle.blocked_cases(_doc()) == []


def test_the_receipt_names_its_runner():
    fields = _doc()["runner_fields"]
    assert {"name", "org", "machine", "run_at_utc", "attestation"} <= set(fields)
    source = (bundle.BUNDLE_DIR / "verify.py").read_text(encoding="utf-8")
    assert '"unidentified"' in source
    assert '"self-declared"' in source


def test_independent_runs_stay_zero_until_someone_runs_it():
    doc = _doc()
    assert doc["independent_runs"] == 0
    assert "does not produce one" in doc["limit"]


def test_the_zip_carries_every_file_and_nothing_stale():
    doc = _doc()
    with zipfile.ZipFile(ZIP) as archive:
        names = archive.namelist()
    assert len(names) == doc["file_count"]
    assert "verify.py" in names and "README.md" in names
    assert doc["zip_sha256"] == __import__("hashlib").sha256(ZIP.read_bytes()).hexdigest()


def test_expected_verdicts_ship_beside_each_case():
    for name in ("01-allow", "04-tampered"):
        expected = json.loads((bundle.BUNDLE_DIR / "cases" / name / "expected.json").read_text(encoding="utf-8"))
        assert expected["verdict"] in {"valid", "invalid"}
