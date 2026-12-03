"""The chair has to stay empty until a person fills it - and the validator has to prove it."""

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import independent_run_slot as slot  # noqa: E402

DOC = ROOT / "docs" / "independent-run-slot.json"
MD = ROOT / "docs" / "INDEPENDENT-RUN-SLOT.md"


def _doc():
    return json.loads(DOC.read_text(encoding="utf-8"))


def _write(dir_path: Path, name: str, runner: dict, case="01-allow", verdict="valid", agrees=True,
           digest=None, challenge="open"):
    doc = {
        "schema": slot.SCHEMA, "case": case, "runner": runner,
        "expected": "valid", "agrees_with_expected": agrees,
        "bundle": {"manifest_sha256": slot._manifest_sha256() if digest is None else digest},
        "result": {"verdict": verdict},
    }
    if challenge == "open":
        doc["challenge"] = {"sha256": slot.challenge_sha256(), "nonce": slot.expected_nonce(case)}
    elif isinstance(challenge, dict):
        doc["challenge"] = challenge
    (dir_path / name).write_text(json.dumps(doc), encoding="utf-8")


def test_the_slot_reproduces_byte_for_byte():
    assert slot.build() == _doc()
    assert slot.render_md(_doc()) == MD.read_text(encoding="utf-8")


def test_the_chair_is_empty_and_says_so():
    doc = _doc()
    assert doc["receipts_accepted"] == 0
    assert doc["occupied"] is False
    assert "Chair empty" in MD.read_text(encoding="utf-8")


def test_our_own_dry_run_is_refused_not_counted():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "ours.json", {"name": "same operator (dry run)", "attestation": "same_operator_dry_run"})
        _write(tmp, "anon.json", {"name": "unidentified", "attestation": "unidentified"})
        built = slot.build(tmp)
        assert built["receipts_accepted"] == 0
        assert len(built["receipts_refused"]) == 2
        assert all("does not name who ran it" in r["why"] for r in built["receipts_refused"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_named_receipt_is_accepted_as_self_declared_only():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "stranger.json", {"name": "A Stranger", "attestation": "self-declared"})
        built = slot.build(tmp)
        assert built["receipts_accepted"] == 1
        assert built["accepted"][0]["status"] == "accepted_self_declared"
        assert built["accepted"][0]["verified_by_us"] is False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_receipt_pinned_to_an_older_bundle_is_refused():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "old.json", {"name": "A", "attestation": "self-declared"}, digest="0" * 64)
        _write(tmp, "bare.json", {"name": "B", "attestation": "self-declared"})
        bare = json.loads((tmp / "bare.json").read_text(encoding="utf-8"))
        bare.pop("bundle")
        (tmp / "bare.json").write_text(json.dumps(bare), encoding="utf-8")
        built = slot.build(tmp)
        assert built["receipts_accepted"] == 0
        assert {r["file"] for r in built["receipts_refused"]} == {"old.json", "bare.json"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_wrong_verdict_or_unknown_case_is_refused():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "wrong.json", {"name": "A", "attestation": "self-declared"}, verdict="invalid")
        _write(tmp, "unknown.json", {"name": "B", "attestation": "self-declared"}, case="99-made-up")
        built = slot.build(tmp)
        assert built["receipts_accepted"] == 0
        assert {r["file"] for r in built["receipts_refused"]} == {"wrong.json", "unknown.json"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_template_is_never_counted():
    assert (slot.SLOT / "TEMPLATE.json").is_file()
    assert all(p.name != "TEMPLATE.json" for p in slot._receipts(slot.SLOT))
    assert all(p.name != "CHALLENGE.json" for p in slot._receipts(slot.SLOT))


def test_a_receipt_that_never_opened_the_bundle_is_refused():
    # the 121 hole: a receipt typed out of TEMPLATE.json carried no challenge
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "copied.json", {"name": "A", "attestation": "self-declared"}, challenge=None)
        _write(tmp, "wrong-nonce.json", {"name": "B", "attestation": "self-declared"},
               challenge={"sha256": slot.challenge_sha256(), "nonce": "0" * 32})
        built = slot.build(tmp)
        assert built["receipts_accepted"] == 0
        assert {r["file"] for r in built["receipts_refused"]} == {"copied.json", "wrong-nonce.json"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_one_challenge_counts_one_run_per_case():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "a-first.json", {"name": "A", "attestation": "self-declared"})
        _write(tmp, "b-copy.json", {"name": "A", "attestation": "self-declared"})
        _write(tmp, "c-other-case.json", {"name": "C", "attestation": "self-declared"},
               case="04-tampered", verdict="invalid")
        built = slot.build(tmp)
        assert built["receipts_accepted"] == 2
        assert [r["file"] for r in built["receipts_refused"]] == ["b-copy.json"]
        assert "was already spent" in built["receipts_refused"][0]["why"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_upkeep_schema_and_cases_are_declared():
    assert slot.SCHEMA == "uibc-outsider-receipt/1"
    assert slot.KNOWN_CASES == {"01-allow": "valid", "04-tampered": "invalid"}
    # the bundle ships exactly those two, so a receipt naming anything else is refused
    import outsider_bundle  # noqa: PLC0415

    assert {name for name, *_ in outsider_bundle.CASES} == set(slot.KNOWN_CASES)
