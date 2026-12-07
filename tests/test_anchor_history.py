"""Every archived anchor proof must parse, and must still cover what it says it covers.

A proof that is filed but unreadable is worse than no proof at all: it looks like evidence
and can never be checked. This test reads each `.ots` in `docs/anchor-history/` offline -
no calendar, no network - and compares three things against the JSON record beside it:

  * the sha256 of the proof file itself,
  * the file digest the proof commits to,
  * the bitcoin block height in the proof's attestation.

It also refuses the two ways this directory could quietly fill with noise: an `.ots` with no
record, and a record with no proof.
"""

import hashlib
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HISTORY = ROOT / "docs" / "anchor-history"

pytest.importorskip("opentimestamps", reason="the proof cannot be parsed without the library")


def _records():
    return sorted(HISTORY.glob("*.json"))


def _proofs():
    return sorted(HISTORY.glob("*.ots"))


def _attestations(proof):
    from opentimestamps.core.serialize import BytesDeserializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    blob = proof.read_bytes()
    detached = DetachedTimestampFile.deserialize(BytesDeserializationContext(blob))
    return detached.file_digest, list(detached.timestamp.all_attestations())


def test_the_directory_is_not_empty():
    assert HISTORY.is_dir(), "docs/anchor-history/ is where superseded proofs are filed"
    assert _records(), "at least the mainline proof at block 979115 is filed here"


def test_every_proof_has_a_record_and_every_record_has_a_proof():
    proofs = {p.stem for p in _proofs()}
    records = {r.stem for r in _records()}
    assert proofs == records, (
        "an .ots without a .json is an unreadable claim; a .json without an .ots is a "
        f"citation of something that is not here. only in proofs: {sorted(proofs - records)}; "
        f"only in records: {sorted(records - proofs)}"
    )


@pytest.mark.parametrize("record_path", _records(), ids=lambda p: p.name)
def test_the_record_matches_the_proof_it_names(record_path):
    record = json.loads(record_path.read_text(encoding="utf-8"))
    proof = HISTORY / record["proof_file"]

    assert proof.is_file(), f"{record_path.name} names {record['proof_file']}, which is not here"
    assert hashlib.sha256(proof.read_bytes()).hexdigest() == record["proof_file_sha256"], (
        "the proof file changed after it was filed; the record now describes a different file"
    )

    file_digest, attestations = _attestations(proof)
    assert file_digest.hex() == record["attested_file_sha256"], (
        "the proof commits to different bytes than the record says it does"
    )

    heights = [
        att.height
        for _, att in attestations
        if type(att).__name__ == "BitcoinBlockHeaderAttestation"
    ]
    assert heights, "a filed proof with no bitcoin attestation is a pending stamp, not an anchor"
    assert record["block_height"] in heights, (
        f"the record says block {record['block_height']}; the proof names {heights}"
    )


@pytest.mark.parametrize("record_path", _records(), ids=lambda p: p.name)
def test_every_record_says_why_it_is_not_the_current_proof(record_path):
    record = json.loads(record_path.read_text(encoding="utf-8"))
    for key in ("attested_what", "why_not_the_current_receipt", "kept_because"):
        assert record.get(key), f"{record_path.name} has no {key}"

    why = record["why_not_the_current_receipt"]
    assert len(why) >= 80, (
        "the reason has to name what actually differs, not that the proof is old: " + why
    )
    assert record["attested_receipt"]["content_sha256"] not in (
        json.loads((ROOT / "docs" / "outsider-rerun-receipt.json").read_text(encoding="utf-8"))[
            "content_sha256"
        ],
    ), (
        "this record's receipt is the current receipt - then the proof belongs on the receipt, "
        "not in the history directory"
    )
