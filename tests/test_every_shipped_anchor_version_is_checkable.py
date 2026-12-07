"""Every shipped anchor version must still cover the bytes it sits beside.

`tests/test_newest_release_is_the_one_checked.py` checks the newest version. That is the
right thing to check before a release and the wrong thing to leave as the only check: the
older directories under `anchors/attestations/` stay in the tree forever, are cited in
`docs/`, and are the answer when someone asks "what did 0.4.1 commit to?" - yet after this
many rounds nothing re-read their proof bytes.

This test names each version by path (not by a basename that every version shares) and
verifies, offline, that the `.ots` beside a `CORPUS-DIGESTS.txt` commits to the sha256 of
that file. It does not ask whether the bitcoin attestation exists yet - a pending proof is
a fact about the clock, not a defect in the tree - only that the bytes the proof commits to
are the bytes that are here.

The generalisation matters more than the four assertions: a version directory added later
is picked up by path automatically, so "we checked the anchors" stops meaning "we checked
the last one".
"""
import hashlib
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
ATTESTATIONS = ROOT / "anchors" / "attestations"

pytest.importorskip("opentimestamps", reason="the proof cannot be parsed without the library")


def versions():
    return sorted(p for p in ATTESTATIONS.glob("v*") if p.is_dir())


def test_there_is_more_than_one_version_to_check():
    assert len(versions()) >= 4, (
        "this test exists because several versions ship; finding one means the layout moved")


@pytest.mark.parametrize("version", versions(), ids=lambda p: p.name)
def test_this_version_ships_a_proof_over_its_own_digests_file(version):
    digests = version / "CORPUS-DIGESTS.txt"
    proof = version / "CORPUS-DIGESTS.txt.ots"
    assert digests.is_file(), "%s ships no CORPUS-DIGESTS.txt to commit to" % version.name
    assert proof.is_file(), (
        "%s ships no timestamp proof for its digests file; a digest file that nobody "
        "timestamped is a list, not evidence" % version.name)


@pytest.mark.parametrize("version", versions(), ids=lambda p: p.name)
def test_the_proof_commits_to_the_file_that_is_here(version):
    from opentimestamps.core.serialize import BytesDeserializationContext
    from opentimestamps.core.timestamp import DetachedTimestampFile

    digests = (version / "CORPUS-DIGESTS.txt").read_bytes()
    expected = hashlib.sha256(digests).digest()
    blob = (version / "CORPUS-DIGESTS.txt.ots").read_bytes()
    detached = DetachedTimestampFile.deserialize(BytesDeserializationContext(blob))
    actual = detached.file_digest
    got = getattr(actual, "digest", actual)
    assert got == expected, (
        "%s: the proof commits to a digest that is not the sha256 of the file beside it "
        "(%s != %s); the directory has been edited since it was stamped, or the proof "
        "belongs to another version" % (version.name, got.hex()[:16], expected.hex()[:16]))


@pytest.mark.parametrize("version", versions(), ids=lambda p: p.name)
def test_the_attestation_record_names_the_same_digest(version):
    record = version / "ATTESTATION.json"
    if not record.is_file():
        pytest.skip("%s ships no ATTESTATION.json; nothing to cross-check" % version.name)
    data = json.loads(record.read_text(encoding="utf-8"))
    here = hashlib.sha256((version / "CORPUS-DIGESTS.txt").read_bytes()).hexdigest()
    # The record may quote the digest of the digests file, or of the receipt it belongs to.
    # What it must not do is quote a digest that is in neither place.
    claimed = set()
    for value in _walk_strings(data):
        v = value.strip()
        if len(v) == 64 and all(c in "0123456789abcdef" for c in v.lower()):
            claimed.add(v.lower())
    if not claimed:
        pytest.skip("%s records no sha256 at all; the shape of this file changed" % version.name)
    others = {hashlib.sha256(p.read_bytes()).hexdigest() for p in version.iterdir() if p.is_file()}
    assert claimed & (others | {here}), (
        "%s: ATTESTATION.json quotes sha256 values (%s) that match no file in the directory; "
        "the record and the bytes have drifted apart"
        % (version.name, ", ".join(sorted(claimed))[:120]))


def _walk_strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _walk_strings(k)
            yield from _walk_strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_strings(v)
