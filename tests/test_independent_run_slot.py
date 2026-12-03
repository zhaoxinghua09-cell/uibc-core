"""The chair has to stay empty until a person fills it - and the validator has to prove it."""

import json
import hashlib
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
        "schema": slot.SCHEMA, "case": case,
        "runner": {"run_at_utc": "2026-12-03T02:00:00Z", **runner},
        "expected": "valid", "agrees_with_expected": agrees,
        "bundle": {"manifest_sha256": slot._manifest_sha256() if digest is None else digest},
        "result": {"verdict": verdict},
    }
    if challenge == "open":
        doc["challenge"] = {"sha256": slot.challenge_sha256(), "nonce": slot.expected_nonce(case)}
    elif isinstance(challenge, dict):
        doc["challenge"] = challenge
    (dir_path / name).write_text(json.dumps(doc), encoding="utf-8")


def _arrivals(dir_path: Path) -> dict:
    """What a merge would have written: each fixture landed when it says it ran."""
    out = {}
    for path in sorted(dir_path.glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        ran = (doc.get("runner") or {}).get("run_at_utc")
        if ran:
            out[path.name] = {"arrived_utc": ran, "run_at_utc": ran, "commit": "test"}
    return out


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
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 0
        assert len(built["receipts_refused"]) == 2
        assert all("does not name who ran it" in r["why"] for r in built["receipts_refused"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_named_receipt_is_accepted_as_self_declared_only():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "stranger.json", {"name": "A Stranger", "attestation": "self-declared"})
        built = slot.build(tmp, _arrivals(tmp))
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
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 0
        assert {r["file"] for r in built["receipts_refused"]} == {"old.json", "bare.json"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_wrong_verdict_or_unknown_case_is_refused():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "wrong.json", {"name": "A", "attestation": "self-declared"}, verdict="invalid")
        _write(tmp, "unknown.json", {"name": "B", "attestation": "self-declared"}, case="99-made-up")
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 0
        assert {r["file"] for r in built["receipts_refused"]} == {"wrong.json", "unknown.json"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_template_is_never_counted():
    assert (slot.SLOT / "TEMPLATE.json").is_file()
    assert all(p.name != "TEMPLATE.json" for p in slot._receipts(slot.SLOT))
    assert all(p.name != "CHALLENGE.json" for p in slot._receipts(slot.SLOT))
    # and an issued invitation challenge is a shape handed out, not a run
    assert all(not p.name.startswith("CHALLENGE") for p in slot._receipts(slot.SLOT))
    assert (slot.SLOT / "CHALLENGE-invite-1.json").is_file()


def _issued(path: Path, case: str) -> dict:
    data = path.read_bytes()
    return {"file": path.name, "sha256": hashlib.sha256(data).hexdigest(),
            "nonce": hashlib.sha256(data + b"|" + case.encode("utf-8")).hexdigest()[:32]}


def test_a_receipt_that_never_opened_the_bundle_is_refused():
    # the 121 hole: a receipt typed out of TEMPLATE.json carried no challenge
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "copied.json", {"name": "A", "attestation": "self-declared"}, challenge=None)
        _write(tmp, "wrong-nonce.json", {"name": "B", "attestation": "self-declared"},
               challenge={"sha256": slot.challenge_sha256(), "nonce": "0" * 32})
        built = slot.build(tmp, _arrivals(tmp))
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
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 2
        assert [r["file"] for r in built["receipts_refused"]] == ["b-copy.json"]
        assert "was already spent" in built["receipts_refused"][0]["why"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_challenge_that_was_never_issued_is_refused():
    # the ledger, not a shape: a well-formed value with a digest nobody issued has nothing to match
    tmp = Path(tempfile.mkdtemp())
    try:
        made_up = b"a challenge that was never issued"
        doc = {"file": "made-up.json",
               "sha256": hashlib.sha256(made_up).hexdigest(),
               "nonce": hashlib.sha256(made_up + b"|01-allow").hexdigest()[:32]}
        _write(tmp, "made-up.json", {"name": "A", "attestation": "self-declared"}, challenge=doc)
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 0
        assert "was never issued" in built["receipts_refused"][0]["why"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_an_issued_invitation_challenge_buys_its_own_run():
    # two invitations, two values: spending one does not spend the other
    tmp = Path(tempfile.mkdtemp())
    try:
        invite = _issued(slot.SLOT / "CHALLENGE-invite-1.json", "01-allow")
        _write(tmp, "a-bundle.json", {"name": "A", "attestation": "self-declared"})
        _write(tmp, "b-invited.json", {"name": "B", "attestation": "self-declared"}, challenge=invite)
        _write(tmp, "c-invited-again.json", {"name": "C", "attestation": "self-declared"}, challenge=invite)
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 2
        assert built["challenge"]["consumed"] == ["bundle", "invite-1"]
        refused = {r["file"]: r["why"] for r in built["receipts_refused"]}
        assert "invite-1" in refused["c-invited-again.json"]
        assert "already spent" in refused["c-invited-again.json"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_ledger_is_rebuilt_from_the_challenge_files():
    import issue_challenge  # noqa: PLC0415

    assert issue_challenge.build() == json.loads(
        (ROOT / "docs" / "independent-run-challenges.json").read_text(encoding="utf-8"))
    assert issue_challenge.render_md(issue_challenge.build()) == (
        ROOT / "docs" / "CHALLENGE-LEDGER.md").read_text(encoding="utf-8")
    # every challenge file in the directory is in it, and no invented entry is
    ids = {e["id"] for e in issue_challenge.build()["challenges"]}
    assert ids == {issue_challenge.challenge_id(p) for p in issue_challenge.challenge_files()}
    assert "bundle" in ids and "invite-1" in ids


def test_the_bundle_ships_the_bundle_challenge_and_no_invitation():
    # an invitation challenge is handed to a person, not shipped to everybody
    bundle = ROOT / "docs" / "outsider-bundle"
    assert (bundle / "CHALLENGE.json").is_file()
    assert not list(bundle.glob("CHALLENGE-*.json"))


def test_a_receipt_backdated_before_the_challenge_is_refused():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "backdated.json", {"name": "A", "attestation": "self-declared",
                                       "run_at_utc": "2020-01-01T00:00:00Z"})
        _write(tmp, "no-time.json", {"name": "B", "attestation": "self-declared", "run_at_utc": ""})
        built = slot.build(tmp, _arrivals(tmp))
        assert built["receipts_accepted"] == 0
        refused = {r["file"]: r["why"] for r in built["receipts_refused"]}
        assert "before challenge" in refused["backdated.json"]
        assert "does not say when it ran" in refused["no-time.json"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_slot_records_how_long_after_the_issue_a_run_came():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "later.json", {"name": "A", "attestation": "self-declared",
                                   "run_at_utc": "2026-12-04T00:00:00Z"})
        built = slot.build(tmp, _arrivals(tmp))
        row = built["accepted"][0]
        assert row["challenge_id"] == "bundle"
        assert row["challenge_issued_utc"] == "2026-12-03T00:00:00Z"
        assert row["spent_at_utc"] == "2026-12-04T00:00:00Z"
        assert row["lag_seconds"] == 86400
        assert built["challenge"]["spent"][0]["lag_seconds"] == 86400
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_receipt_without_an_arrival_is_not_counted():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "unlogged.json", {"name": "A", "attestation": "self-declared"})
        built = slot.build(tmp, {})
        assert built["receipts_accepted"] == 0
        assert "no arrival is recorded" in built["receipts_refused"][0]["why"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_receipt_that_claims_a_run_after_it_landed_is_refused():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "late.json", {"name": "A", "attestation": "self-declared"})
        arrivals = {"late.json": {"arrived_utc": "2026-12-03T01:00:00Z",
                                  "run_at_utc": "2026-12-03T02:00:00Z", "commit": "test"}}
        built = slot.build(tmp, arrivals)
        assert built["receipts_accepted"] == 0
        assert "after it landed" in built["receipts_refused"][0]["why"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_slot_keeps_both_waits():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "landed.json", {"name": "A", "attestation": "self-declared",
                                    "run_at_utc": "2026-12-03T02:00:00Z"})
        arrivals = {"landed.json": {"arrived_utc": "2026-12-05T02:00:00Z",
                                    "run_at_utc": "2026-12-03T02:00:00Z", "commit": "test"}}
        row = slot.build(tmp, arrivals)["accepted"][0]
        assert row["lag_seconds"] == 2 * 3600                 # issue -> run
        assert row["arrived_after_run_seconds"] == 2 * 86400  # run -> landed
        assert row["arrived_utc"] == "2026-12-05T02:00:00Z"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_arrival_log_rebuilds_and_refuses_a_backwards_entry():
    import record_arrival  # noqa: PLC0415

    doc = record_arrival.build()
    assert doc["count"] == 0
    assert doc["receipts_without_an_arrival"] == []
    assert doc["arrivals_without_a_receipt"] == []
    assert record_arrival.render_md(doc) == (ROOT / "docs" / "ARRIVALS.md").read_text(encoding="utf-8")
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "r.json", {"name": "A", "attestation": "self-declared"})
        # the merge cannot record an arrival earlier than the run the file claims
        try:
            record_arrival.record(tmp / "r.json", "2026-12-03T01:00:00Z", "test")
        except SystemExit as exc:
            assert "later than the arrival" in str(exc)
        else:
            raise AssertionError("an arrival earlier than the run must be refused")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_a_run_counts_only_when_a_pull_request_brackets_it():
    tmp = Path(tempfile.mkdtemp())
    try:
        _write(tmp, "r.json", {"name": "A", "attestation": "self-declared",
                               "run_at_utc": "2026-12-05T00:00:00Z"})
        events = {"pull_requests": {"9101": {"created_at": "2026-12-04T00:00:00Z",
                                             "updated_at": "2027-01-01T00:00:00Z",
                                             "merged_at": None}}}
        inside = {"r.json": {"arrived_utc": "2026-12-05T01:00:00Z",
                             "run_at_utc": "2026-12-05T00:00:00Z", "commit": "t", "pr": 9101}}
        mail = {"r.json": {"arrived_utc": "2026-12-05T01:00:00Z",
                           "run_at_utc": "2026-12-05T00:00:00Z", "commit": "t"}}
        bracketed = slot.build(tmp, inside, events)["accepted"][0]
        unbracketed = slot.build(tmp, mail, events)["accepted"][0]
        assert bracketed["bracketed"] is True and bracketed["counted_as_independent"] is True
        # accepted as a claim, and named as one: mail has no window
        assert unbracketed["bracketed"] is False and unbracketed["counted_as_independent"] is False
        assert "no pull request" in unbracketed["bracket_why"]
        counts = slot.build(tmp, inside, events)
        assert counts["receipts_bracketed"] == 1 and counts["receipts_unbracketed"] == 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_the_slot_says_nine_rules_on_its_page():
    page = (ROOT / "docs" / "INDEPENDENT-RUN-SLOT.md").read_text(encoding="utf-8")
    assert "\n9. A pull request window" in page


def test_upkeep_schema_and_cases_are_declared():
    assert slot.SCHEMA == "uibc-outsider-receipt/1"
    assert slot.KNOWN_CASES == {"01-allow": "valid", "04-tampered": "invalid"}
    # the bundle ships exactly those two, so a receipt naming anything else is refused
    import outsider_bundle  # noqa: PLC0415

    assert {name for name, *_ in outsider_bundle.CASES} == set(slot.KNOWN_CASES)
